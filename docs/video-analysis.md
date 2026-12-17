# Video analysis: "How to build a software factory — full walkthrough"

Source: Warp (Ben Holmes), https://www.youtube.com/watch?v=xOApfT-zMQ0 — 57:50.
Spec repo: https://github.com/warpdotdev/open-factory-spec (MIT).

## How this was analyzed (honest coverage)

- The video was downloaded at 360p (the highest format YouTube would serve to
  this environment; 720p was bot-blocked) plus the English caption track.
- The full caption transcript (874 caption lines, ~11,500 words) was read end
  to end.
- Frames were inspected across the whole video: 351 storyboard frames
  (~every 10s) reviewed as 6 contact-sheet montages, then 38 full frames
  extracted at chosen timestamps into `docs/screenshots/`.
- So: every chapter was covered by transcript + frames, but this is not the
  same as watching motion/audio in real time, and small dashboard text in some
  frames is only partly legible at 360p. Where a screen's details come from the
  transcript rather than a legible frame, that is noted below.
- Screenshots are reference documentation with credit to Warp; the build is an
  original local implementation inspired by the video, not Warp code or assets.

## The core idea (00:00–04:41)

A software factory = everyone's local agent setups (Claude Code, Codex, …)
moved into **one shared configuration** (skills, secrets, MCP servers,
permissions) and **one shared runtime** (cloud sandboxes) that the whole team
drives work through. The **Open Factory Spec** writes that down as code:
YAML + Markdown files (`factory.yaml`, `stages/`, `workers/`, `automations/`,
`runners/`, `webhooks/`, `skills/`, `scorers/`, `benchmarks/`).
Screenshots: `02-open-factory-spec-02m57s.svg`, `03-spec-file-tree-03m57s.svg`.

**Our build:** `factory/` follows that exact layout (schemaVersion 0.2.0),
and the app loads, validates, and displays it.

## Screens and features seen, and how this build implements them

| # | Screen / feature in the video | Timestamp | Screenshot | In this build |
|---|---|---|---|---|
| 1 | Blueprint overview graph (stages + transitions) | ~00:30 | `01-blueprint-overview-00m30s.svg` | Blueprint screen: stage flow per scope, click a stage for prompt/transitions/gates |
| 2 | Open Factory Spec page / file tree | 02:57, 03:57 | `02-…`, `03-…` | `factory/` definition + Factory definition screen with validation |
| 3 | Create a factory (from scratch / existing definition) | 04:56 | `04-create-a-factory-04m56s.svg` | Definition is a folder you copy/edit; no hosted signup (local-first) |
| 4 | Connect your code hosts (GitHub/GitLab/Azure DevOps) | 05:26 | `05-connect-code-hosts-05m26s.svg` | `codeForges` + `repositories` in `factory.yaml`; Settings screen lists them |
| 5 | Set up your factory — pick repos, name the factory after its product surface | 06:55 | `06-setup-repos-06m55s.svg` | `name`, `repositories` (incl. `deferred: true`) in `factory.yaml` |
| 6 | Demo app (Markdown editor) the factory works on | ~09:00 | `07-launch-checklist-09m23s.svg` | Seeded demo runs reference a demo app; `demo-app` repo is declared deferred |
| 7 | "Meet your Factory's blueprint" — visualizer + YAML side by side | 10:52 | `08-blueprint-yaml-visualizer-10m52s.svg` | Blueprint screen + raw definition JSON view |
| 8 | Stages graph: intake/research/triage/spec/implement/security-check/review/handoff, transitions control the flow | 12:51 | `09-blueprint-stages-graph-12m51s.svg` | Same stage set (plus merge-gate) in our blueprint; transitions are natural-language `when` rules |
| 9 | Add your Factory to your team (Slack / Microsoft Teams) | 15:49 | `10-team-integrations-15m49s.svg` | `integrations:` in `factory.yaml`, shown in Settings (not actually connected locally) |
| 10 | Connect your issue trackers (Linear / Jira / GitHub Issues) | 16:18 | `11-issue-trackers-16m18s.svg` | Task board screen + `github-issue-intake` automation (label trigger) |
| 11 | "Factory running!" — model quality / cost + self-improvement toggles | 16:48 | `12-factory-running-16m48s.svg` | `workerDefaults` model/runner; weekly self-improvement automation |
| 12 | Blueprint definition file (extends a shared component) | 17:47 | `13-blueprint-definition-file-17m47s.svg` | Components screen explains `extends: warp/core@^1`; our definition is self-contained |
| 13 | Stage config panel: transitions, outputs, human gates ("pause if goal unclear") | 18:47 | `14-stage-config-gates-18m47s.svg` | Stage detail panel; gates pause runs and wait for approve/revise in the dashboard |
| 14 | Nested stages (engineering + QA scopes in Warp's live factory) | 20:15 | `15-nested-stages-20m15s.svg` | Nested `qa` scope (qa-explore → qa-report), disconnected from the main graph, entered by automation |
| 15 | `factory.yaml` on GitHub: extends, overrides, parameters | 22:14 | `16-factory-yaml-github-22m14s.svg` | Our `factory.yaml` is the same kind of file; overrides/params documented, not resolved locally |
| 16 | Automations list | ~24:13 | `17-automations-list-24m13s.svg` | Automations screen with fire-now test buttons |
| 17 | Automation definition (GitHub trigger, filters, prompt) | 24:42 | `18-automation-definition-24m42s.svg` | `automations/*/automation.md` frontmatter triggers + prompt body |
| 18 | Custom webhook lesson (error monitoring: secret + webhook) | 25:42 | `19-webhook-lesson-25m42s.svg` | `webhooks/error-alerts.yaml` + live `POST /api/webhooks/error-alerts` with token check |
| 19 | New task prompt into the factory | 26:41 | `20-new-task-prompt-26m41s.svg` | New run screen |
| 20 | Run executing through the blueprint in its own sandbox | 27:40 | `21-runs-blueprint-27m40s.svg` | Run engine: per-worker simulated sandboxes, stage timeline, outputs |
| 21 | Multiple factories (engineering vs growth/marketing) + disconnected QA graph | ~31:06 | `22-marketing-factory-blueprint-31m06s.svg` | One factory here, with a disconnected QA scope; run a second copy with `FACTORY_DIR` for a second factory |
| 22 | Automation raw file: cron schedule targeting the QA stage | 32:07 | `23-automation-cron-raw-32m07s.svg` | `nightly-qa` automation: cron trigger + `stage: qa` |
| 23 | Workers: "orchestrated by" foreman / researcher / task worker, each own model + sandbox | 35:35 | `24-workers-orchestrated-35m35s.svg` | Workers screen; foreman + researcher + task-worker + reviewer + security |
| 24 | Stage → worker assignment config | 36:34 | `25-worker-stage-config-36m34s.svg` | `worker:` per stage in the blueprint; same worker = inline, different = child-run handoff (simulated) |
| 25 | Cost research: agent-per-stage vs foreman+worker vs one context | 39:32 | `26-cost-benchmark-chart-39m32s.svg` | Benchmarks screen compares configurations on cost/score |
| 26 | Merge gate stage (agent merges low-risk, human gate otherwise) | 41:31 | `27-merge-gate-41m31s.svg` | `merge-gate` stage with `human_merge` gate; approve/revise in dashboard |
| 27 | Runners example (Linux/macOS/Windows sandboxes, Docker image, setup commands) | 43:59 | `28-runners-example-43m59s.svg` | `runners/*.yaml` (linux-standard, linux-large, macos) + Runners screen |
| 28 | Runs page: My runs / Running / Complete / Failed / Blocked tabs; tasks = runs | 45:28 | `29-runs-page-45m28s.svg` | Runs screen + Task board (kanban by status) |
| 29 | Automation example file (from the spec docs, shown during Q&A) | 47:27 | `30-automation-example-47m27s.svg` | Same automation file format |
| 30 | Metrics: PR quality / scoring views | 48:56 | `31-metrics-pr-quality-48m56s.svg` | Metrics screen + Scorers screen (PR Quality, Security Review Quality) |
| 31 | Metrics: cost chart, cost per PR merged | 49:25 | `32-metrics-cost-49m25s.svg` | Metrics: total spend, cost per merged run, spend by day |
| 32 | Handoff gate detail (human handoff rules in stage prompt) | 52:23 | `33-handoff-gate-detail-52m23s.svg` | `handoff` stage + gate prompts shown in stage detail |
| 33 | Metrics graphs (throughput / cost trends) | 53:23 | `34-metrics-graphs-53m23s.svg`, `38-metrics-overview-53m00s.svg` | Spend-by-day bars, status counts |
| 34 | Benchmark results by model (opus-4.5 etc.) | 54:52 | `35-benchmark-results-54m52s.svg` | Benchmark suite with opus vs sonnet configurations, simulated replay results table |
| 35 | Metrics table | 56:21 | `36-metrics-table-56m21s.svg` | Runs/metrics tables |
| 36 | Factory Components repo (shared marketplace) | 56:50 | `37-factory-components-56m50s.svg` | Components screen |

The dashboard sidebar visible in several frames (New run, Metrics, Runs,
Blueprint, Workers, Automations, Scorers, Self-improvement, Benchmarks,
Factory definition, Factory settings) is mirrored in this build's sidebar,
plus Task board, Human gates, Webhooks, Runners, and Components.

## Concepts from the transcript that shaped the build

- **Stages / transitions / gates** (10:16–15:41): stages are deterministic
  stations; transitions are natural-language prompts the agent judges;
  gates are the agent's "pause button" to loop a human in.
- **Blueprints as YAML state diagrams** beat giant skill files for
  determinism and eval-ability (12:18–13:19).
- **Factory Components / `extends`** with overrides and parameters
  (17:32–18:20, 22:30–22:53, 56:55): reuse a core engineering workflow
  like a dependency.
- **Automations = signal → work**; webhooks for anything custom, e.g.
  Sentry error alerts (23:32–24:17). Automation can target a blueprint
  stage directly (32:33–32:54).
- **Parallel sandboxes**: every run/worker gets its own sandbox; split one
  ticket into a spec run + N parallel implementation runs (25:54–26:12,
  28:45–29:38). → our Split button + per-worker sandbox ids.
- **One factory vs many**: split by team/secrets/MCP scope, not by repo;
  disconnected graphs (engineering + QA) can live in one blueprint
  (29:48–34:55).
- **Workers**: foreman (talks to you) + researcher (light model) + task
  worker (heavy model); same worker across stages = same context/sandbox;
  hyper-splitting stages across models cost more than it saved
  (35:08–40:58).
- **Merge queues/gates**: bottleneck moves to review, then to merge
  conflicts; merge gate decides agent-merge vs human handoff
  (41:08–42:56, 49:54–52:05).
- **Runners** are the per-project variable: Docker image, macOS/Linux/
  Windows, setup commands, computer use (43:50–44:24).
- **Runs = tasks**, with status incl. blocked-on-gate (44:49–45:37).
- **Introspection / scoring / self-improvement**: no built-in memory;
  agents read past runs over API, scorers grade runs (LLM-as-judge), and
  improvements persist as skill/code/config changes (46:58–49:54).
- **Metrics + benchmarks**: token spend, cost per PR merged, replay past
  tasks as an eval set to compare model/stage changes (52:05–56:55).

## What is simulated here vs real in the video

Warp Factories is a hosted platform: real cloud sandboxes, real agent
models/harnesses, real Slack/Linear/GitHub integrations. This build is
local-first: the definition format, dashboard, blueprint execution order,
gate pausing, automations/webhooks entry points, scoring, benchmarks, and
metrics are real; the worker execution inside each stage is simulated
(`simulate_stage()` in `app.py` is the seam where a real harness plugs in).
