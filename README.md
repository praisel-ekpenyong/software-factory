# Anita's Software Factory 🏭

A local-first software factory: one shared agent setup — blueprint, workers,
skills, automations, runners, gates, scorers, benchmarks — defined as code
and driven from a dashboard.

Built from Warp's walkthrough
["How to build a software factory"](https://www.youtube.com/watch?v=xOApfT-zMQ0)
and the [Open Factory Spec](https://github.com/warpdotdev/open-factory-spec)
(MIT). Full screen-by-screen analysis with screenshots:
[docs/video-analysis.md](docs/video-analysis.md).

![Blueprint stages graph from the video](docs/screenshots/09-blueprint-stages-graph-12m51s.svg)
*Reference frame from the video (Warp). More in `docs/screenshots/`.*

## Run it

```bash
python3 app.py
# open http://127.0.0.1:8765
```

That's it — Python 3 standard library only, no installs. First run seeds
demo data so the dashboard is alive immediately (including one run blocked
on a human gate for you to approve). State persists in `data/factory.db`
(SQLite, gitignored). Delete that file to reset to the seed.

Environment knobs: `PORT` (default 8765), `FACTORY_DIR` (default `./factory`),
`FACTORY_DB`, `FACTORY_STAGE_SECONDS` (simulated stage duration).

Tests: `python3 -m unittest discover -s tests -v`

## What you get

Sidebar screens, mirroring the video's dashboard:

- **Overview / Metrics** — runs, blocked gates, spend, **cost per merged
  run**, average scorer grade, spend by day.
- **New run** — send a task through the blueprint.
- **Runs + Task board** — every task/run with status (queued, running,
  blocked, complete, failed), stage timeline, outputs, scores; kanban view.
- **Human gates** — runs paused for your decision. Approve to continue,
  send back to loop into implementation, or cancel.
- **Blueprint** — stages, natural-language transitions, and gates per scope
  (main workflow + nested QA scope); click a stage for its prompt and rules.
- **Workers** — foreman (orchestrates) + researcher, task-worker, reviewer,
  security specialists, each with model/harness, runner, secrets, skills.
- **Automations** — GitHub label intake, cron QA sweep targeting the `qa`
  stage, error-alert intake, weekly self-improvement. Fire any of them now
  to test.
- **Webhooks** — `POST /api/webhooks/error-alerts` creates a run; token
  checked against the `ERROR_WEBHOOK_SECRET` env var when set.
- **Runners** — Linux/macOS sandbox definitions (image, shape, setup).
- **Scorers** — LLM-as-judge rubrics (PR Quality, Security Review Quality)
  applied to finished runs.
- **Benchmarks** — replay tasks across model configurations
  (opus-claude-code vs sonnet) and compare score/cost/time.
- **Components** — how `extends` reuses shared blueprints/workers.
- **Factory definition / Settings** — the loaded definition, spec
  validation result, repos, integrations, defaults, secret names.

Plus **split into parallel runs** on any run page: one ticket → N parallel
runs, each in its own sandbox.

## The factory definition (`factory/`)

Follows the Open Factory Spec v0.2.0 layout:

```text
factory/
├── factory.yaml                 # repos, defaults, governance, blueprint
├── stages/<name>.md             # stage prompts referenced by the blueprint
├── workers/
│   ├── foreman/worker.md        # primary orchestrator (exactly one)
│   ├── researcher/worker.md     # specialist workers…
│   ├── task-worker/worker.md    #   (+ worker-scoped skills/)
│   ├── reviewer/worker.md
│   └── security/worker.md
├── automations/<name>/automation.md
├── runners/<name>.yaml
├── webhooks/<name>.yaml
├── skills/<name>/SKILL.md       # shared skills
├── scorers/<slug>/scorer.md
└── benchmarks/<suite>/suite.yaml + tasks/<task>.yaml
```

The blueprint: `intake → (research) → triage → (spec) → implement →
security-check → review → merge-gate → handoff`, with human gates at
triage (unclear goal), spec (interface/security changes), and merge
(sensitive changes), plus a disconnected nested `qa` scope entered by the
nightly automation.

The app validates the definition on startup and at `GET /api/validate`:
schema version, exactly one foreman, model/harness exclusivity, runner and
repo references, stage/transition/gate rules, automation targets, scorer
labels vs passing score, benchmark task lists and pinned SHAs, and more.

**Before real use, edit `factory/factory.yaml`:** repository owner/name are
placeholders (`praisel-ekpenyong/demo-app` is deferred until that repo exists), and the
benchmark tasks pin an all-zero placeholder SHA — pin real commits.

### Defining your own blueprint

Edit `factory/factory.yaml` → `blueprint.stages`. Each stage has a
`worker`, `inputs`/`outputs`, a `prompt` (inline or `{file: stages/x.md}`),
optional `gates` (`when` / `prompt` / `outputs`), and `to` transitions —
either one stage, or a list of `{stage, when}` natural-language rules.
Nested scopes are stages with their own `start` + `stages`. Then hit
"Reload definition" in the dashboard (or `POST /api/reload`).

## Architecture

```text
app.py          definition loader + validator, run engine, HTTP API (stdlib)
yamlmini.py     tiny YAML subset parser (PyYAML used automatically if present)
static/         dashboard SPA (vanilla JS/CSS, no build step)
factory/        the Open Factory Spec definition (the actual factory)
docs/           video analysis + reference screenshots
tests/          unittest suite (definition validity + engine + gates)
data/           SQLite state (created on first run, gitignored)
```

Run engine: one thread per run; stages execute in blueprint order following
transitions, pause at human gates until the API/dashboard decides, record
events/outputs/cost/tokens, then get scored. Parallel runs are independent
threads with per-worker sandbox ids.

## Limitations (honest)

- **Worker execution is simulated.** `simulate_stage()` in `app.py` stands
  in for a real agent harness in a real sandbox. To go live, replace it
  with a call to your harness (Claude Code / Codex / Warp / your own) using
  the stage prompt + worker config, and run it in the runner's environment.
  Everything around it — routing, gates, scoring, metrics — stays.
- **Transition and gate `when` rules** are natural language; locally they
  are judged by simple heuristics (`choose_transition`, `gate_opens`). A
  real runtime lets the foreman model judge them.
- **Scorers/benchmarks** use heuristic/simulated judging locally; the
  rubrics and suite definitions are the real artifacts to hand to a judge
  model.
- **Integrations** (Slack, Linear, GitHub) are declared in the definition
  and shown in Settings, but not connected; automations fire via the
  dashboard/API/webhook endpoint. Cron automations don't self-fire locally
  (fire them from the Automations screen, or wire your own scheduler to
  `POST /api/automations/<name>/fire`).
- **Shared components** (`extends: warp/core@^1`) are documented in the
  Components screen but not resolved by this local runtime; the definition
  here is self-contained.
- Single-user, localhost only, no auth. Don't expose it to a network
  as-is.

## Credits

- Video: Warp, "How to build a software factory — full walkthrough",
  https://www.youtube.com/watch?v=xOApfT-zMQ0 (screenshots in
  `docs/screenshots/` are reference frames from it).
- Format: Open Factory Spec, https://github.com/warpdotdev/open-factory-spec
  (MIT). This is an independent local implementation inspired by both, not
  Warp code or assets.
