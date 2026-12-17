#!/usr/bin/env python3
"""Anita's Software Factory — a local-first factory dashboard + run engine.

Loads an Open Factory Spec definition from ./factory/, validates it, and runs
tasks through its blueprint with simulated workers/sandboxes, human gates,
automations, webhooks, scorers, benchmarks, and metrics.

Stdlib only. Run:  python3 app.py   then open http://127.0.0.1:8765
"""
import hashlib
import hmac
import json
import os
import random
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from yamlmini import load_yaml

ROOT = Path(__file__).resolve().parent
FACTORY_DIR = Path(os.environ.get("FACTORY_DIR", ROOT / "factory"))
DB_PATH = Path(os.environ.get("FACTORY_DB", ROOT / "data" / "factory.db"))
PORT = int(os.environ.get("PORT", "8765"))
STAGE_SECONDS = float(os.environ.get("FACTORY_STAGE_SECONDS", "1.2"))

# ---------------------------------------------------------------- definition

def read_md(path):
    """Markdown file with optional YAML frontmatter -> (frontmatter, body)."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            fm = load_yaml(text[4:end]) or {}
            body = text[end + 4:].lstrip("\n")
            return fm, body
    return {}, text


def flatten_stages(blueprint):
    """All stages incl. nested scopes: {name: stage} + scope info."""
    flat, scopes = {}, []

    def walk(scope, scope_name):
        scopes.append({"name": scope_name, "worker": scope.get("worker"),
                       "start": (scope.get("start") or {}).get("to"),
                       "stages": list((scope.get("stages") or {}).keys())})
        for name, stage in (scope.get("stages") or {}).items():
            entry = dict(stage)
            entry["name"] = name
            entry["scope"] = scope_name
            flat[name] = entry
            if stage.get("stages"):
                walk(stage, name)

    if blueprint:
        walk(blueprint, "root")
    return flat, scopes


def load_definition(factory_dir=FACTORY_DIR):
    factory_dir = Path(factory_dir)
    factory = load_yaml((factory_dir / "factory.yaml").read_text()) or {}

    workers = {}
    for p in sorted((factory_dir / "workers").glob("*/worker.md")):
        fm, body = read_md(p)
        skills = []
        for s in sorted(p.parent.glob("skills/*/SKILL.md")):
            sfm, _ = read_md(s)
            skills.append({"name": sfm.get("name", s.parent.name),
                           "description": sfm.get("description", ""), "scope": p.parent.name})
        workers[p.parent.name] = {"name": p.parent.name, **fm, "prompt": body.strip(),
                                  "skills": skills}

    automations = {}
    for p in sorted((factory_dir / "automations").glob("*/automation.md")):
        fm, body = read_md(p)
        automations[p.parent.name] = {"name": p.parent.name, **fm, "prompt": body.strip()}

    runners = {}
    for p in sorted((factory_dir / "runners").glob("*.yaml")):
        runners[p.stem] = {"name": p.stem, **(load_yaml(p.read_text()) or {})}

    webhooks = {}
    for p in sorted((factory_dir / "webhooks").glob("*.yaml")):
        webhooks[p.stem] = {"name": p.stem, **(load_yaml(p.read_text()) or {})}

    skills = []
    for p in sorted((factory_dir / "skills").glob("*/SKILL.md")):
        fm, body = read_md(p)
        skills.append({"name": fm.get("name", p.parent.name),
                       "description": fm.get("description", ""), "scope": "factory",
                       "body": body.strip()})

    scorers = {}
    for p in sorted((factory_dir / "scorers").glob("*/scorer.md")):
        fm, body = read_md(p)
        scorers[p.parent.name] = {"slug": p.parent.name, **fm, "rubric": body.strip()}

    benchmarks = {}
    for p in sorted((factory_dir / "benchmarks").glob("*/suite.yaml")):
        suite = load_yaml(p.read_text()) or {}
        tasks = {}
        for t in sorted((p.parent / "tasks").glob("*.yaml")):
            tasks[t.stem] = {"slug": t.stem, **(load_yaml(t.read_text()) or {})}
        benchmarks[p.parent.name] = {"slug": p.parent.name, **suite, "taskDefs": tasks}

    blueprint = factory.get("blueprint") or {}
    stages, scopes = flatten_stages(blueprint)
    for name, stage in stages.items():
        prompt = stage.get("prompt")
        if isinstance(prompt, dict) and prompt.get("file"):
            f = factory_dir / prompt["file"]
            stage["promptText"] = f.read_text().strip() if f.exists() else ""
            stage["promptFile"] = prompt["file"]

    return {"factory": factory, "workers": workers, "automations": automations,
            "runners": runners, "webhooks": webhooks, "skills": skills,
            "scorers": scorers, "benchmarks": benchmarks,
            "stages": stages, "scopes": scopes, "dir": str(factory_dir)}


def transitions_of(stage):
    to = stage.get("to")
    if to is None:
        return []
    if isinstance(to, str):
        return [{"stage": to}]
    out = []
    for item in to:
        if isinstance(item, str):
            out.append({"stage": item})
        elif isinstance(item, dict):
            out.append({"stage": item.get("stage") or item.get("to"),
                        "when": item.get("when")})
    return out


def validate(defn):
    """Cross-file invariants from Open Factory Spec §5 (the checkable subset)."""
    errors, warnings = [], []
    f, workers, stages = defn["factory"], defn["workers"], defn["stages"]

    if f.get("schemaVersion") != "0.2.0":
        errors.append('factory.yaml: schemaVersion must be "0.2.0"')
    for key in ("name", "repositories", "workerDefaults"):
        if not f.get(key):
            errors.append(f"factory.yaml: missing required {key}")
    defaults = f.get("workerDefaults") or {}
    if bool(defaults.get("model")) == bool(defaults.get("harness")):
        errors.append("workerDefaults must declare exactly one of model or harness")

    foremen = [n for n, w in workers.items() if w.get("workerRole") == "foreman"]
    if len(foremen) != 1:
        errors.append(f"exactly one worker must be foreman, found {foremen or 'none'}")
    repos = {(r.get("owner"), r.get("name")) for r in f.get("repositories") or []}
    for name, w in workers.items():
        if w.get("model") and w.get("harness"):
            errors.append(f"worker {name}: model and harness are mutually exclusive")
        if w.get("runner") and w["runner"] not in defn["runners"]:
            errors.append(f"worker {name}: runner {w['runner']!r} has no runners/{w['runner']}.yaml")
        for r in w.get("requiredRepos") or []:
            if (r.get("owner"), r.get("name")) not in repos:
                errors.append(f"worker {name}: requiredRepo {r} not declared in factory.yaml")

    blueprint = f.get("blueprint") or {}
    if blueprint.get("worker") and foremen and blueprint["worker"] != foremen[0]:
        errors.append("blueprint root worker must be the foreman")
    for scope in defn["scopes"]:
        if scope["start"] and scope["start"] not in scope["stages"]:
            errors.append(f"scope {scope['name']}: start.to {scope['start']!r} is not a sibling stage")
    for name, stage in stages.items():
        if name in ("start", "end", "foreman") or "/" in name:
            errors.append(f"stage name {name!r} is reserved or invalid")
        worker = stage.get("worker")
        if worker and worker not in workers:
            errors.append(f"stage {name}: unknown worker {worker!r}")
        if stage.get("scope") != "root" and worker == (foremen[0] if foremen else None):
            errors.append(f"stage {name}: foreman must not be staffed inside a nested scope")
        siblings = set(next(s["stages"] for s in defn["scopes"] if s["name"] == stage["scope"]))
        for t in transitions_of(stage):
            if t["stage"] != "end" and t["stage"] not in siblings:
                errors.append(f"stage {name}: transition to {t['stage']!r} is not a sibling stage or end")
        for gate_name, gate in (stage.get("gates") or {}).items():
            if not gate.get("prompt") or not gate.get("outputs"):
                errors.append(f"stage {name} gate {gate_name}: prompt and outputs are required")
        prompt = stage.get("prompt")
        if isinstance(prompt, dict) and prompt.get("file"):
            if not (Path(defn["dir"]) / prompt["file"]).exists():
                errors.append(f"stage {name}: prompt file {prompt['file']} does not exist")

    for name, a in defn["automations"].items():
        if not a.get("triggers"):
            errors.append(f"automation {name}: at least one trigger is required")
        if a.get("stage") and a["stage"] not in stages:
            errors.append(f"automation {name}: unknown target stage {a['stage']!r}")
        if a.get("stage") and any(a.get(k) for k in
                                  ("model", "harness", "runner", "secrets", "mcpServers", "requiredRepos")):
            errors.append(f"automation {name}: stage-targeted automations must not declare per-run overrides")
        for t in a.get("triggers") or []:
            if t.get("provider") == "schedule" and not (t.get("schedule") or {}).get("cron"):
                errors.append(f"automation {name}: schedule trigger needs schedule.cron (UTC)")

    for name, r in defn["runners"].items():
        platform = r.get("platform") or {}
        os_name = platform.get("os", "linux")
        if os_name == "linux" and not (platform.get("linux") or {}).get("dockerImage"):
            errors.append(f"runner {name}: linux runners must declare platform.linux.dockerImage")
        if os_name == "macos" and platform.get("linux"):
            errors.append(f"runner {name}: macos runners must not declare platform.linux")

    for name, w in defn["webhooks"].items():
        if not w.get("secretName"):
            errors.append(f"webhook {name}: secretName is required")
        if w.get("authMode") == "signature" and not w.get("signatureScheme"):
            errors.append(f"webhook {name}: signatureScheme required for signature auth")

    scorer_names = set()
    for slug, s in defn["scorers"].items():
        if s.get("name") in scorer_names:
            errors.append(f"scorer {slug}: duplicate name {s.get('name')!r}")
        scorer_names.add(s.get("name"))
        targets = [bool(s.get("workers")), bool(s.get("stages")), s.get("scopeMode") == "task"]
        if sum(targets) != 1:
            errors.append(f"scorer {slug}: target exactly one of workers, stages, or scopeMode task")
        for st in s.get("stages") or []:
            if st not in stages:
                errors.append(f"scorer {slug}: unknown stage {st!r}")
        labels = s.get("labels") or []
        passing = s.get("passingScore", 0)
        if len(labels) < 2 or not any(l.get("score", 0) >= passing for l in labels) \
                or not any(l.get("score", 0) < passing for l in labels):
            errors.append(f"scorer {slug}: labels need entries above and below passingScore")
        if not s.get("rubric"):
            errors.append(f"scorer {slug}: rubric body must be non-empty")

    for slug, suite in defn["benchmarks"].items():
        listed = suite.get("tasks") or []
        if sorted(listed) != sorted(suite["taskDefs"].keys()):
            errors.append(f"benchmark {slug}: suite tasks list must match tasks/ files exactly")
        for task_slug, task in suite["taskDefs"].items():
            for ref in task.get("startingRepoRefs") or []:
                sha = ref.rsplit("@", 1)[-1]
                if not re.fullmatch(r"[0-9a-f]{40}", sha):
                    errors.append(f"benchmark {slug}/{task_slug}: startingRepoRef must pin a 40-char SHA")
                elif set(sha) == {"0"}:
                    warnings.append(f"benchmark {slug}/{task_slug}: placeholder all-zero SHA — pin a real commit before real runs")
        for cfg in suite.get("configurations") or []:
            for override in cfg.get("workers") or []:
                if override.get("worker") not in workers:
                    errors.append(f"benchmark {slug}: configuration references unknown worker")

    return {"valid": not errors, "errors": errors, "warnings": warnings}

# ---------------------------------------------------------------- storage

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS runs(
        id TEXT PRIMARY KEY, title TEXT, prompt TEXT, status TEXT, stage TEXT,
        source TEXT, parent_id TEXT, created REAL, updated REAL, cost REAL,
        tokens INTEGER, data TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, ts REAL, kind TEXT, text TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS scores(
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, scorer TEXT, label TEXT,
        score REAL, ts REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS bench_results(
        id INTEGER PRIMARY KEY AUTOINCREMENT, suite TEXT, configuration TEXT,
        task TEXT, score REAL, cost REAL, seconds REAL, ts REAL)""")
    return conn


def now():
    return time.time()


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def run_row(conn, run_id):
    row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        return None
    run = dict(row)
    run["data"] = json.loads(run["data"] or "{}")
    run["createdIso"] = iso(run["created"])
    run["events"] = [dict(e) for e in conn.execute(
        "SELECT ts,kind,text FROM events WHERE run_id=? ORDER BY id", (run_id,))]
    for e in run["events"]:
        e["tsIso"] = iso(e["ts"])
    run["scores"] = [dict(s) for s in conn.execute(
        "SELECT scorer,label,score FROM scores WHERE run_id=?", (run_id,))]
    return run


def add_event(conn, run_id, kind, text):
    conn.execute("INSERT INTO events(run_id,ts,kind,text) VALUES(?,?,?,?)",
                 (run_id, now(), kind, text))
    conn.commit()


def update_run(conn, run_id, **fields):
    fields["updated"] = now()
    if "data" in fields:
        fields["data"] = json.dumps(fields["data"])
    cols = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE runs SET {cols} WHERE id=?", (*fields.values(), run_id))
    conn.commit()


# ---------------------------------------------------------------- run engine
# Local simulation: each stage "runs" in its worker's sandbox, produces an
# output, pauses at human gates, then follows a transition. Swap
# simulate_stage() for a real agent harness call to go live (see README).

GATE_WAITERS = {}          # run_id -> threading.Event
GATE_DECISIONS = {}        # run_id -> {"decision":..., "note":...}
DEFN = None                # loaded definition, set in main()


def worker_model(worker):
    if worker.get("harness"):
        return worker["harness"].get("model", "default")
    return worker.get("model") or (DEFN["factory"].get("workerDefaults") or {}).get("model", "default")


def simulate_stage(run, stage_name, stage):
    worker_name = stage.get("worker") or "foreman"
    worker = DEFN["workers"].get(worker_name, {})
    sandbox = run["data"].setdefault("sandboxes", {}).setdefault(
        worker_name, f"sbx-{uuid.uuid4().hex[:8]}")
    model = worker_model(worker)
    runner = worker.get("runner") or (DEFN["factory"].get("workerDefaults") or {}).get("runner", "linux-standard")
    time.sleep(STAGE_SECONDS * random.uniform(0.6, 1.4))
    tokens = random.randint(2_000, 18_000)
    cost = round(tokens / 1_000_000 * random.uniform(3, 15), 4)
    output = (f"{stage.get('displayName', stage_name)} done by {worker_name} "
              f"({model} on {runner}, sandbox {sandbox}). "
              f"Output: {stage.get('outputs') or 'stage result recorded.'}")
    return {"worker": worker_name, "model": model, "runner": runner,
            "sandbox": sandbox, "tokens": tokens, "cost": cost, "output": output}


def choose_transition(run, stage, gate_decision):
    """Pick the next stage. Natural-language `when` rules are evaluated by a
    simple local heuristic; a real runtime lets the foreman model decide."""
    options = transitions_of(stage)
    if not options:
        return "end"
    if len(options) == 1:
        return options[0]["stage"]
    if gate_decision == "revise":
        for o in options:
            if "revise" in (o.get("when") or ""):
                return o["stage"]
    if gate_decision == "approved":
        # An approved gate moves forward: never take a revise/self-loop option.
        options = [o for o in options
                   if o["stage"] != stage["name"]
                   and "revise" not in (o.get("when") or "").lower()] or options
        if len(options) == 1:
            return options[0]["stage"]
    title = (run["title"] + " " + run["prompt"]).lower()
    for o in options:
        when = (o.get("when") or "").lower()
        if o["stage"] == "spec" and stage["name"] != "spec" and any(k in title for k in ("large", "redesign", "migration", "spec")):
            return o["stage"]
        if o["stage"] == "research" and stage["name"] != "research" and any(k in title for k in ("investigate", "unknown", "research", "why")):
            return o["stage"]
        if "duplicate" in when and any(k in title for k in ("duplicate of", "already done", "already fixed")):
            return o["stage"]
    # default: the ordinary forward path (spec/research are opt-in via keywords)
    preferred = {"intake": "triage", "triage": "implement", "spec": "implement",
                 "security-check": "review", "review": "merge-gate",
                 "merge-gate": "handoff"}
    want = preferred.get(stage["name"])
    for o in options:
        if o["stage"] == want:
            return o["stage"]
    order = ["intake", "research", "triage", "spec", "implement",
             "security-check", "review", "merge-gate", "handoff", "end"]
    def rank(name):
        return order.index(name) if name in order else len(order)
    forward = [o for o in options if rank(o["stage"]) > rank(stage["name"])]
    if forward:
        return min(forward, key=lambda o: rank(o["stage"]))["stage"]
    return options[0]["stage"]


def execute_run(run_id, start_stage=None):
    conn = db()
    run = run_row(conn, run_id)
    blueprint = DEFN["factory"].get("blueprint") or {}
    stage_name = start_stage or (blueprint.get("start") or {}).get("to")
    visits = {}
    try:
        while stage_name and stage_name != "end":
            stage = DEFN["stages"].get(stage_name)
            if stage is None:
                raise ValueError(f"unknown stage {stage_name}")
            if stage.get("stages"):  # nested scope: enter its start stage
                stage_name = (stage.get("start") or {}).get("to")
                continue
            visits[stage_name] = visits.get(stage_name, 0) + 1
            if visits[stage_name] > 4:
                add_event(conn, run_id, "error", f"Stage {stage_name} looped too many times; stopping.")
                update_run(conn, run_id, status="failed", stage=stage_name)
                return
            update_run(conn, run_id, status="running", stage=stage_name)
            add_event(conn, run_id, "stage",
                      f"▶ {stage.get('displayName', stage_name)} — worker {stage.get('worker')}")
            result = simulate_stage(run, stage_name, stage)
            run["data"].setdefault("stageResults", []).append(
                {"stage": stage_name, **result})
            run["cost"] = round((run["cost"] or 0) + result["cost"], 4)
            run["tokens"] = (run["tokens"] or 0) + result["tokens"]
            update_run(conn, run_id, cost=run["cost"], tokens=run["tokens"], data=run["data"])
            add_event(conn, run_id, "output", result["output"])

            gate_decision = None
            for gate_name, gate in (stage.get("gates") or {}).items():
                if not gate_opens(run, stage_name, gate):
                    add_event(conn, run_id, "gate",
                              f"Gate '{gate_name}' checked — condition not met, continuing.")
                    continue
                gate_decision = wait_at_gate(conn, run, stage_name, gate_name, gate)
                if gate_decision is None:
                    return  # cancelled while blocked
            stage_name = choose_transition(run, stage, gate_decision)
            if stage_name != "end":
                add_event(conn, run_id, "transition", f"→ {stage_name}")

        update_run(conn, run_id, status="complete", stage="end", data=run["data"])
        add_event(conn, run_id, "done",
                  f"Run complete. Cost ${run['cost']:.2f}, {run['tokens']:,} tokens (simulated).")
        score_run(conn, run_id)
    except Exception as exc:  # keep the dashboard honest about failures
        update_run(conn, run_id, status="failed")
        add_event(conn, run_id, "error", f"Run failed: {exc}")


def gate_opens(run, stage_name, gate):
    """Evaluate a gate's natural-language `when` locally. A real runtime lets
    the worker judge it; here: merge gates always ask a human, spec gates ask
    for large/interface changes, triage gates ask when the goal looks vague."""
    if not gate.get("when"):
        return True
    text = (run["title"] + " " + run["prompt"]).lower()
    if stage_name == "merge-gate":
        return True
    if stage_name == "spec":
        return any(k in text for k in ("large", "redesign", "migration", "api", "schema", "security"))
    if stage_name == "triage":
        return len(run["prompt"].strip()) < 20 or "unclear" in text
    return True


def wait_at_gate(conn, run, stage_name, gate_name, gate):
    run_id = run["id"]
    run["data"]["pendingGate"] = {"stage": stage_name, "gate": gate_name,
                                  "prompt": gate.get("prompt"), "when": gate.get("when"),
                                  "outputs": gate.get("outputs")}
    update_run(conn, run_id, status="blocked", data=run["data"])
    add_event(conn, run_id, "gate",
              f"⏸ Human gate '{gate_name}' at {stage_name}: {gate.get('prompt')}")
    event = threading.Event()
    GATE_WAITERS[run_id] = event
    event.wait()  # a human approves/rejects via the API/dashboard
    decision = GATE_DECISIONS.pop(run_id, {})
    GATE_WAITERS.pop(run_id, None)
    run["data"].pop("pendingGate", None)
    if decision.get("decision") == "cancel":
        update_run(conn, run_id, status="cancelled", data=run["data"])
        add_event(conn, run_id, "gate", "Run cancelled at the gate.")
        return None
    verdict = decision.get("decision", "approved")
    note = decision.get("note") or ""
    run["data"].setdefault("gateDecisions", []).append(
        {"stage": stage_name, "gate": gate_name, "decision": verdict, "note": note})
    update_run(conn, run_id, status="running", data=run["data"])
    add_event(conn, run_id, "gate", f"Gate '{gate_name}' → {verdict}" + (f" ({note})" if note else ""))
    return verdict


def score_run(conn, run_id):
    """Heuristic stand-in for LLM-as-judge scorers (see scorers/*/scorer.md)."""
    run = run_row(conn, run_id)
    done_stages = {r["stage"] for r in run["data"].get("stageResults", [])}
    for slug, scorer in DEFN["scorers"].items():
        if scorer.get("stages") and not (set(scorer["stages"]) & done_stages):
            continue
        if random.random() * 100 > scorer.get("samplingRate", 100):
            continue
        labels = sorted(scorer.get("labels") or [], key=lambda l: -l.get("score", 0))
        # mostly passing, sometimes insufficient evidence — like real judging
        label = labels[0] if random.random() < 0.8 else labels[min(1, len(labels) - 1)]
        conn.execute("INSERT INTO scores(run_id,scorer,label,score,ts) VALUES(?,?,?,?,?)",
                     (run_id, scorer.get("name", slug), label["value"], label["score"], now()))
    conn.commit()


def create_run(title, prompt, source="dashboard", parent_id=None, start_stage=None):
    conn = db()
    run_id = uuid.uuid4().hex[:12]
    conn.execute(
        "INSERT INTO runs(id,title,prompt,status,stage,source,parent_id,created,updated,cost,tokens,data)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (run_id, title, prompt, "queued", start_stage or "intake", source, parent_id,
         now(), now(), 0, 0, "{}"))
    conn.commit()
    add_event(conn, run_id, "created", f"Task created via {source}: {title}")
    threading.Thread(target=execute_run, args=(run_id, start_stage), daemon=True).start()
    return run_id


def seed_demo():
    conn = db()
    if conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]:
        return
    demo = [
        ("Fix Cmd+N opening in the same tab", "New-file shortcut should open a new tab.", "complete", "end", 1.84, 142_000, 6),
        ("Triage: sidebar expand/collapse-all", "Check duplicates and scope the sidebar toggle.", "complete", "end", 0.62, 48_000, 5),
        ("Add rate limiting to the public API", "Large change: spec first, then implement with tests.", "blocked", "spec", 2.31, 187_000, 2),
        ("Investigate why webhook retries double-process", "Research the idempotency gap before scoping.", "complete", "end", 1.12, 96_000, 4),
        ("Triage: TOML language support", "Scope TOML highlighting in the editor.", "failed", "implement", 0.94, 71_000, 3),
        ("Nightly QA sweep findings", "Staging click-through from the QA automation.", "complete", "end", 0.88, 64_000, 1),
    ]
    for title, prompt, status, stage, cost, tokens, days_ago in demo:
        run_id = uuid.uuid4().hex[:12]
        ts = now() - days_ago * 86400
        data = {"stageResults": [], "sandboxes": {"task-worker": f"sbx-{uuid.uuid4().hex[:8]}"}}
        if status == "blocked":
            data["pendingGate"] = {"stage": "spec", "gate": "spec_signoff",
                                   "prompt": "Review the proposed spec and confirm whether it is safe to build.",
                                   "when": "The spec changes a public interface.",
                                   "outputs": "'approved' to proceed, or 'revise' with requested changes."}
        conn.execute(
            "INSERT INTO runs(id,title,prompt,status,stage,source,parent_id,created,updated,cost,tokens,data)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, title, prompt, status, stage, "seed", None, ts, ts + 1800, cost, tokens,
             json.dumps(data)))
        for kind, text in [("created", f"Task created via seed: {title}"),
                           ("stage", "▶ Intake — worker foreman"),
                           ("done" if status == "complete" else "gate",
                            "Run complete (seeded demo data)." if status == "complete"
                            else "⏸ Human gate 'spec_signoff' at spec (seeded demo data).")]:
            conn.execute("INSERT INTO events(run_id,ts,kind,text) VALUES(?,?,?,?)",
                         (run_id, ts, kind, text))
        if status == "complete":
            conn.execute("INSERT INTO scores(run_id,scorer,label,score,ts) VALUES(?,?,?,?,?)",
                         (run_id, "PR Quality", "approve", 1.0, ts + 1900))
    conn.commit()

# ---------------------------------------------------------------- HTTP API

def public_definition():
    f = DEFN["factory"]
    return {
        "factory": {k: f.get(k) for k in
                    ("schemaVersion", "name", "description", "codeForges", "repositories",
                     "secrets", "integrations", "workerDefaults", "scorerDefaults")},
        "blueprint": f.get("blueprint"),
        "stages": DEFN["stages"], "scopes": DEFN["scopes"],
        "workers": DEFN["workers"], "automations": DEFN["automations"],
        "runners": DEFN["runners"], "webhooks": DEFN["webhooks"],
        "skills": DEFN["skills"], "scorers": DEFN["scorers"],
        "benchmarks": DEFN["benchmarks"],
        "validation": validate(DEFN),
    }


def metrics(conn):
    runs = [dict(r) for r in conn.execute("SELECT * FROM runs ORDER BY created")]
    complete = [r for r in runs if r["status"] == "complete"]
    total_cost = round(sum(r["cost"] or 0 for r in runs), 2)
    scores = [dict(s) for s in conn.execute("SELECT * FROM scores")]
    by_day = {}
    for r in runs:
        day = datetime.fromtimestamp(r["created"], timezone.utc).strftime("%m-%d")
        by_day.setdefault(day, {"day": day, "runs": 0, "cost": 0})
        by_day[day]["runs"] += 1
        by_day[day]["cost"] = round(by_day[day]["cost"] + (r["cost"] or 0), 2)
    return {
        "totalRuns": len(runs),
        "complete": len(complete),
        "blocked": sum(1 for r in runs if r["status"] == "blocked"),
        "running": sum(1 for r in runs if r["status"] in ("running", "queued")),
        "failed": sum(1 for r in runs if r["status"] == "failed"),
        "totalCost": total_cost,
        "costPerMerged": round(total_cost / len(complete), 2) if complete else None,
        "totalTokens": sum(r["tokens"] or 0 for r in runs),
        "avgScore": round(sum(s["score"] for s in scores) / len(scores), 2) if scores else None,
        "scoreCount": len(scores),
        "byDay": list(by_day.values()),
        "byStatus": {s: sum(1 for r in runs if r["status"] == s)
                     for s in ("queued", "running", "blocked", "complete", "failed", "cancelled")},
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_GET(self):
        path = urlparse(self.path).path
        conn = db()
        if path in ("/", "/index.html"):
            return self.serve_file(ROOT / "static" / "index.html", "text/html")
        if path.startswith("/static/"):
            name = Path(path).name
            ctype = {".js": "text/javascript", ".css": "text/css"}.get(Path(name).suffix, "text/plain")
            return self.serve_file(ROOT / "static" / name, ctype)
        if path == "/api/definition":
            return self.send_json(public_definition())
        if path == "/api/validate":
            return self.send_json(validate(DEFN))
        if path == "/api/metrics":
            return self.send_json(metrics(conn))
        if path == "/api/runs":
            ids = [r[0] for r in conn.execute("SELECT id FROM runs ORDER BY created DESC")]
            return self.send_json({"runs": [run_row(conn, i) for i in ids]})
        m = re.fullmatch(r"/api/runs/([\w-]+)", path)
        if m:
            run = run_row(conn, m.group(1))
            return self.send_json(run or {"error": "run not found"}, 200 if run else 404)
        if path == "/api/benchmarks/results":
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM bench_results ORDER BY ts DESC LIMIT 100")]
            return self.send_json({"results": rows})
        return self.send_json({"error": "not found"}, 404)

    def serve_file(self, path, ctype):
        if not path.exists():
            return self.send_json({"error": "not found"}, 404)
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        global DEFN
        path = urlparse(self.path).path
        body = self.read_json()
        conn = db()

        if path == "/api/runs":
            title = (body.get("title") or "").strip()
            if not title:
                return self.send_json({"error": "title is required"}, 400)
            run_id = create_run(title, body.get("prompt", ""), source="dashboard",
                                start_stage=body.get("stage") or None)
            return self.send_json({"id": run_id}, 201)

        m = re.fullmatch(r"/api/runs/([\w-]+)/gate", path)
        if m:
            run_id = m.group(1)
            run = run_row(conn, run_id)
            if not run or run["status"] != "blocked":
                return self.send_json({"error": "run is not blocked at a gate"}, 409)
            decision = body.get("decision", "approved")
            if run_id in GATE_WAITERS:
                GATE_DECISIONS[run_id] = {"decision": decision, "note": body.get("note", "")}
                GATE_WAITERS[run_id].set()
            else:
                # seeded blocked run with no live thread: resume from next stage
                gate_stage = (run["data"].get("pendingGate") or {}).get("stage", run["stage"])
                stage = DEFN["stages"].get(gate_stage, {"name": gate_stage})
                run["data"].pop("pendingGate", None)
                update_run(conn, run_id, status="running", data=run["data"])
                add_event(conn, run_id, "gate", f"Gate → {decision} (resumed seeded run)")
                nxt = choose_transition(run, stage, decision)
                threading.Thread(target=execute_run, args=(run_id, nxt), daemon=True).start()
            return self.send_json({"ok": True})

        m = re.fullmatch(r"/api/runs/([\w-]+)/split", path)
        if m:
            parent = run_row(conn, m.group(1))
            if not parent:
                return self.send_json({"error": "run not found"}, 404)
            parts = body.get("parts") or [f"{parent['title']} — part {i+1}" for i in range(3)]
            ids = [create_run(p, f"Split from: {parent['title']}", source="split",
                              parent_id=parent["id"], start_stage="implement") for p in parts]
            add_event(conn, parent["id"], "split",
                      f"Split into {len(ids)} parallel runs: {', '.join(ids)}")
            return self.send_json({"ids": ids}, 201)

        m = re.fullmatch(r"/api/automations/([\w-]+)/fire", path)
        if m:
            automation = DEFN["automations"].get(m.group(1))
            if not automation:
                return self.send_json({"error": "automation not found"}, 404)
            run_id = create_run(body.get("title") or automation.get("displayName", m.group(1)),
                                automation.get("prompt", ""),
                                source=f"automation:{m.group(1)}",
                                start_stage=automation.get("stage"))
            return self.send_json({"id": run_id}, 201)

        m = re.fullmatch(r"/api/webhooks/([\w-]+)", path)
        if m:
            webhook = DEFN["webhooks"].get(m.group(1))
            if not webhook or not webhook.get("enabled", True):
                return self.send_json({"error": "webhook not found or disabled"}, 404)
            secret = os.environ.get(webhook.get("secretName", ""), "")
            if secret:  # verify token when the runtime secret is configured
                given = self.headers.get("X-Webhook-Token", "")
                if not hmac.compare_digest(given, secret):
                    return self.send_json({"error": "bad webhook token"}, 401)
            run_id = create_run(body.get("title") or f"Webhook: {m.group(1)}",
                                json.dumps(body)[:2000], source=f"webhook:{m.group(1)}")
            return self.send_json({"id": run_id}, 201)

        m = re.fullmatch(r"/api/benchmarks/([\w-]+)/run", path)
        if m:
            suite = DEFN["benchmarks"].get(m.group(1))
            if not suite:
                return self.send_json({"error": "benchmark suite not found"}, 404)
            results = []
            for cfg in suite.get("configurations") or [{"name": "default"}]:
                for task_slug in suite.get("tasks") or []:
                    # simulated replay: opus-tier configs score higher, cost more
                    strong = "opus" in cfg["name"]
                    score = round(random.uniform(0.75, 1.0) if strong else random.uniform(0.55, 0.95), 2)
                    cost = round(random.uniform(1.2, 2.4) if strong else random.uniform(0.5, 1.2), 2)
                    seconds = round(random.uniform(240, 600), 0)
                    conn.execute(
                        "INSERT INTO bench_results(suite,configuration,task,score,cost,seconds,ts)"
                        " VALUES(?,?,?,?,?,?,?)",
                        (m.group(1), cfg["name"], task_slug, score, cost, seconds, now()))
                    results.append({"configuration": cfg["name"], "task": task_slug,
                                    "score": score, "cost": cost, "seconds": seconds})
            conn.commit()
            return self.send_json({"results": results}, 201)

        if path == "/api/reload":
            DEFN = load_definition()
            return self.send_json({"ok": True, "validation": validate(DEFN)})

        return self.send_json({"error": "not found"}, 404)


def main():
    global DEFN
    DEFN = load_definition()
    result = validate(DEFN)
    print(f"Factory: {DEFN['factory'].get('name')}  valid={result['valid']}")
    for e in result["errors"]:
        print("  ERROR:", e)
    for w in result["warnings"]:
        print("  warning:", w)
    seed_demo()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Dashboard: http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
