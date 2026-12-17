let DEFN = null, RUNS = [], METRICS = null, SCREEN = "overview", SELECTED_RUN = null;
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const chip = (t, cls="") => `<span class="chip ${cls}">${esc(t)}</span>`;
const statusChip = (s) => chip(s, {complete:"ok",blocked:"warn",failed:"bad",running:"run",queued:"run",cancelled:"bad"}[s] || "");

const SCREENS = [
  ["overview","⌂ Overview"],["new","＋ New run"],["metrics","◔ Metrics"],["runs","≣ Runs"],
  ["board","▦ Task board"],["gates","⏸ Human gates"],["blueprint","⬡ Blueprint"],
  ["workers","⚒ Workers"],["automations","⚡ Automations"],["webhooks","⇄ Webhooks"],
  ["runners","▣ Runners"],["scorers","★ Scorers"],["benchmarks","⚖ Benchmarks"],
  ["components","🧩 Components"],["definition","☰ Factory definition"],["settings","⚙ Settings"],
];

async function api(path, opts) {
  const r = await fetch(path, opts);
  return r.json();
}
async function refresh() {
  [DEFN, METRICS] = await Promise.all([api("/api/definition"), api("/api/metrics")]);
  RUNS = (await api("/api/runs")).runs;
  $("#factory-name").textContent = DEFN.factory.name || "Software Factory";
  const v = DEFN.validation;
  $("#validation-badge").innerHTML = v.valid
    ? `<span class="chip ok">definition valid</span>` + (v.warnings.length ? `<div>${v.warnings.length} warning(s)</div>` : "")
    : `<span class="chip bad">${v.errors.length} definition error(s)</span>`;
  renderNav(); render();
}
function renderNav() {
  const blocked = RUNS.filter(r => r.status === "blocked").length;
  $("#nav").innerHTML = SCREENS.map(([id, label]) =>
    `<button class="${SCREEN===id?"active":""}" onclick="go('${id}')"><span class="lbl">${label}</span>${
      id==="gates" && blocked ? `<span class="count">${blocked}</span>` : ""}</button>`).join("");
}
function go(screen) { SCREEN = screen; SELECTED_RUN = null; renderNav(); render(); }
function toast(msg) { const t=$("#toast"); t.textContent=msg; t.style.opacity=1; setTimeout(()=>t.style.opacity=0,2600); }
async function reloadDefn() { await api("/api/reload",{method:"POST"}); toast("Definition reloaded"); refresh(); }

function render() {
  if (SELECTED_RUN) return renderRunDetail();
  ({overview, new:newRun, metrics, runs, board, gates, blueprint, workers,
    automations, webhooks, runners, scorers, benchmarks, components,
    definition, settings}[SCREEN] || overview)();
}

/* ---------------- screens ---------------- */
function overview() {
  const m = METRICS, f = DEFN.factory;
  $("#main").innerHTML = `
    <h1>${esc(f.name)}</h1><p class="muted">${esc(f.description||"")}</p>
    <div class="cards">
      <div class="card"><div class="num">${m.totalRuns}</div><div class="lbl">total runs</div></div>
      <div class="card"><div class="num">${m.running}</div><div class="lbl">running now</div></div>
      <div class="card"><div class="num">${m.blocked}</div><div class="lbl">blocked on human gates</div></div>
      <div class="card"><div class="num">${m.complete}</div><div class="lbl">completed</div></div>
      <div class="card"><div class="num">$${m.costPerMerged ?? "—"}</div><div class="lbl">cost per merged run</div></div>
      <div class="card"><div class="num">${m.avgScore ?? "—"}</div><div class="lbl">avg scorer grade (${m.scoreCount})</div></div>
    </div>
    <h2>How work flows</h2>
    <p>${Object.values(DEFN.stages).filter(s=>s.scope==="root"&&!s.stages)
        .map(s=>chip(s.displayName||s.name,"run")).join(" → ")}</p>
    <p class="muted">Workers: ${Object.keys(DEFN.workers).map(w=>chip(w)).join(" ")}
       · Automations: ${Object.keys(DEFN.automations).length}
       · Runners: ${Object.keys(DEFN.runners).length}
       · Scorers: ${Object.keys(DEFN.scorers).length}</p>
    <h2>Recent runs</h2>${runsTable(RUNS.slice(0,6))}
    <p><button class="primary" onclick="go('new')">＋ New run</button></p>`;
}

function newRun() {
  $("#main").innerHTML = `<h1>New run</h1>
    <p class="muted">Send a task through the blueprint. It pauses at human gates for your decision.</p>
    <label>Title<input id="nr-title" placeholder="e.g. Fix duplicate webhook processing"></label>
    <label>Details<textarea id="nr-prompt" rows="5" placeholder="What should the factory do? Acceptance criteria?"></textarea></label>
    <label>Start at stage (optional)<select id="nr-stage"><option value="">Blueprint start (intake)</option>
      ${Object.keys(DEFN.stages).map(s=>`<option>${esc(s)}</option>`).join("")}</select></label>
    <button class="primary" onclick="submitRun()">Send to factory</button>`;
}
async function submitRun() {
  const title = $("#nr-title").value.trim();
  if (!title) return toast("Give the task a title first");
  const r = await api("/api/runs", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({title, prompt: $("#nr-prompt").value, stage: $("#nr-stage").value || null})});
  toast("Run started"); await refresh(); SELECTED_RUN = r.id; render();
}

function metrics() {
  const m = METRICS;
  const maxCost = Math.max(0.01, ...m.byDay.map(d=>d.cost));
  $("#main").innerHTML = `<h1>Metrics</h1>
    <p class="muted">Cost, throughput, and quality — the numbers that say whether the factory is working.</p>
    <div class="cards">
      <div class="card"><div class="num">$${m.totalCost}</div><div class="lbl">total spend (simulated)</div></div>
      <div class="card"><div class="num">$${m.costPerMerged ?? "—"}</div><div class="lbl">cost per merged run</div></div>
      <div class="card"><div class="num">${m.totalTokens.toLocaleString()}</div><div class="lbl">tokens</div></div>
      <div class="card"><div class="num">${m.avgScore ?? "—"}</div><div class="lbl">avg scorer grade</div></div>
      <div class="card"><div class="num">${m.failed}</div><div class="lbl">failed runs</div></div>
    </div>
    <h2>Spend by day</h2>
    ${m.byDay.map(d=>`<div class="bar-row"><span style="width:52px">${d.day}</span>
      <div class="bar" style="width:${Math.round(d.cost/maxCost*420)}px"></div>
      <span>$${d.cost} · ${d.runs} run(s)</span></div>`).join("") || '<p class="muted">No runs yet.</p>'}
    <h2>Runs by status</h2>
    <p>${Object.entries(m.byStatus).map(([s,n])=>chip(`${s}: ${n}`)).join(" ")}</p>`;
}

function runsTable(list) {
  if (!list.length) return '<p class="muted">No runs yet. Start one from New run.</p>';
  return `<table><tr><th>Task</th><th>Status</th><th>Stage</th><th>Source</th><th>Cost</th><th>Created</th></tr>
    ${list.map(r=>`<tr class="clickable" onclick="openRun('${r.id}')">
      <td>${esc(r.title)}</td><td>${statusChip(r.status)}</td><td>${esc(r.stage||"")}</td>
      <td>${esc(r.source)}</td><td>$${(r.cost||0).toFixed(2)}</td><td class="muted">${esc(r.createdIso)}</td></tr>`).join("")}
    </table>`;
}
function runs() {
  $("#main").innerHTML = `<h1>Runs</h1><p class="muted">A run is a task being executed. Tasks and runs are one-to-one.</p>
    ${runsTable(RUNS)}`;
}
function openRun(id) { SELECTED_RUN = id; render(); }

function renderRunDetail() {
  const r = RUNS.find(x => x.id === SELECTED_RUN);
  if (!r) { SELECTED_RUN = null; return render(); }
  const gate = r.data.pendingGate;
  $("#main").innerHTML = `
    <p><button class="ghost" onclick="SELECTED_RUN=null;render()">← Runs</button></p>
    <h1>${esc(r.title)}</h1>
    <p>${statusChip(r.status)} ${chip("stage: "+(r.stage||"—"))} ${chip(r.source)}
       ${chip("$"+(r.cost||0).toFixed(2))} ${chip((r.tokens||0).toLocaleString()+" tokens")}</p>
    <p class="muted">${esc(r.prompt||"")}</p>
    ${gate ? `<div class="gate-box"><h3>⏸ Human gate: ${esc(gate.gate)} (at ${esc(gate.stage)})</h3>
      <p>${esc(gate.prompt||"")}</p><p class="muted small">When: ${esc(gate.when||"always")} · Expected: ${esc(gate.outputs||"")}</p>
      <input id="gate-note" placeholder="Note for the factory (optional)">
      <button class="approve" onclick="decideGate('${r.id}','approved')">Approve</button>
      <button class="reject" onclick="decideGate('${r.id}','revise')">Send back (revise)</button>
      <button class="ghost" onclick="decideGate('${r.id}','cancel')">Cancel run</button></div>` : ""}
    <h2>Stage results</h2>
    ${(r.data.stageResults||[]).map(s=>`<div class="event"><b>${esc(s.stage)}</b> — ${esc(s.worker)}
      (${esc(s.model)} · ${esc(s.runner)} · ${esc(s.sandbox)})<br><span class="muted">${esc(s.output)}</span></div>`).join("")
      || '<p class="muted">No stages finished yet.</p>'}
    ${r.scores.length ? `<h2>Scores</h2><p>${r.scores.map(s=>chip(`${s.scorer}: ${s.label} (${s.score})`,"ok")).join(" ")}</p>` : ""}
    <h2>Timeline</h2>
    ${r.events.map(e=>`<div class="event"><span class="muted small">${esc(e.tsIso)}</span> ${esc(e.text)}</div>`).join("")}
    <h2>Split into parallel runs</h2>
    <p class="muted">One ticket → many parallel runs, each in its own sandbox (like the video's spec-then-split flow).</p>
    <button class="ghost" onclick="splitRun('${r.id}')">Split into 3 parallel runs</button>`;
}
async function decideGate(id, decision) {
  await api(`/api/runs/${id}/gate`, {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({decision, note: ($("#gate-note")||{}).value || ""})});
  toast("Gate: " + decision); setTimeout(refresh, 600);
}
async function splitRun(id) {
  const r = await api(`/api/runs/${id}/split`, {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
  toast(`Split into ${r.ids.length} parallel runs`); setTimeout(refresh, 600);
}

function board() {
  const cols = ["queued","running","blocked","complete","failed"];
  $("#main").innerHTML = `<h1>Task board</h1><p class="muted">Kanban view of factory work, by run status.</p>
    <div class="board">${cols.map(c=>`<div class="col"><h3>${c}</h3>
      ${RUNS.filter(r=>r.status===c).map(r=>`<div class="task" onclick="openRun('${r.id}')">
        ${esc(r.title)}<div class="muted small">${esc(r.stage||"")} · $${(r.cost||0).toFixed(2)}</div></div>`).join("")
        || '<p class="muted small">Empty</p>'}</div>`).join("")}</div>`;
}

function gates() {
  const blocked = RUNS.filter(r => r.status === "blocked");
  $("#main").innerHTML = `<h1>Human gates</h1>
    <p class="muted">Runs paused for a human decision. Approving continues the blueprint; sending back loops to implementation.</p>
    ${blocked.length ? blocked.map(r=>{ const g=r.data.pendingGate||{}; return `
      <div class="gate-box"><b>${esc(r.title)}</b> ${chip(g.gate||"gate","warn")}
      <p>${esc(g.prompt||"")}</p>
      <button class="approve" onclick="decideGate('${r.id}','approved')">Approve</button>
      <button class="reject" onclick="decideGate('${r.id}','revise')">Send back</button>
      <button class="ghost" onclick="openRun('${r.id}')">Open run</button></div>`;}).join("")
      : '<p class="muted">Nothing is waiting on you. 🎉</p>'}`;
}

function blueprint() {
  const scopes = DEFN.scopes;
  $("#main").innerHTML = `<h1>Blueprint</h1>
    <p class="muted">Stages, natural-language transitions, and human gates — defined as code in
    <code>factory/factory.yaml</code>. Click a stage for its prompt and rules.</p>
    ${scopes.map(scope=>`<h2>${scope.name==="root"?"Main workflow":"Nested scope: "+esc(scope.name)}
      <span class="muted small">driven by ${esc(scope.worker||"")}, starts at ${esc(scope.start||"")}</span></h2>
      <div class="stage-flow">${scope.stages.map(name=>{ const s=DEFN.stages[name]; return `
        <div class="stage-node" onclick="stageDetail('${name}')">
          <b>${esc(s.displayName||name)}</b> ${chip(s.worker||"—")}
          ${s.stages?chip("nested scope","run"):""}
          ${Object.keys(s.gates||{}).map(g=>chip("⏸ "+g,"warn")).join(" ")}
          <div class="muted small">${esc(s.outputs||"")}</div></div>
        <div class="stage-arrow">↓ ${(s.to? (Array.isArray(s.to)? s.to.map(t=>esc(t.stage||t)).join(" · ") : esc(s.to)) : "")}</div>`;}).join("")}
      </div>`).join("")}
    <div id="stage-detail"></div>`;
}
function stageDetail(name) {
  const s = DEFN.stages[name];
  $("#stage-detail").innerHTML = `<h2>${esc(s.displayName||name)}</h2>
    <p>${chip("worker: "+(s.worker||"—"))} ${s.promptFile?chip(s.promptFile):""}</p>
    ${s.inputs?`<p><b>Inputs:</b> ${esc(s.inputs)}</p>`:""}
    ${s.outputs?`<p><b>Outputs:</b> ${esc(s.outputs)}</p>`:""}
    <h3>Transitions</h3>
    ${(Array.isArray(s.to)?s.to:[{stage:s.to}]).map(t=>`<div class="event">→ <b>${esc(t.stage||t)}</b>
      ${t.when?`<span class="muted">when ${esc(t.when)}</span>`:""}</div>`).join("")}
    ${Object.entries(s.gates||{}).map(([g,gate])=>`<div class="gate-box"><b>⏸ ${esc(g)}</b>
      <p>${esc(gate.prompt)}</p><p class="muted small">When: ${esc(gate.when||"always")} · Expected: ${esc(gate.outputs)}</p></div>`).join("")}
    ${s.promptText?`<h3>Stage prompt</h3><pre>${esc(s.promptText)}</pre>`:""}`;
  $("#stage-detail").scrollIntoView({behavior:"smooth"});
}

function workers() {
  $("#main").innerHTML = `<h1>Workers</h1>
    <p class="muted">The foreman orchestrates; specialists execute in their own sandboxes with their own models.
    Same-worker stages share one context; different workers hand off as child runs.</p>
    <div class="grid">${Object.values(DEFN.workers).map(w=>`<div class="card">
      <b>${esc(w.name)}</b> ${chip(w.workerRole||"custom", w.workerRole==="foreman"?"run":"")}
      <p class="muted small">${esc(w.description||"")}</p>
      <p class="small">Model: <b>${esc(w.harness? w.harness.model+" ("+w.harness.type+")" : (w.model||"inherited"))}</b><br>
      Runner: ${esc(w.runner||"inherited")}<br>
      Secrets: ${(w.secrets===undefined?["inherited"]:w.secrets).map(s=>chip(s)).join(" ")||"none"}</p>
      ${w.skills.length?`<p class="small">Own skills: ${w.skills.map(s=>chip(s.name)).join(" ")}</p>`:""}
      <details><summary class="small">System prompt</summary><pre>${esc(w.prompt)}</pre></details>
    </div>`).join("")}</div>
    <h2>Shared skills</h2>
    ${DEFN.skills.map(s=>`<div class="event"><b>${esc(s.name)}</b> — ${esc(s.description)}</div>`).join("")}`;
}

function automations() {
  $("#main").innerHTML = `<h1>Automations</h1>
    <p class="muted">Signals that bring work into the factory: GitHub events, cron schedules, webhooks.
    Fire one manually to test it.</p>
    <div class="grid">${Object.values(DEFN.automations).map(a=>`<div class="card">
      <b>${esc(a.displayName||a.name)}</b> ${chip(a.name)}
      ${(a.triggers||[]).map(t=>`<p class="small">${chip(t.provider)} ${chip(t.event)}
        ${t.schedule?chip("cron "+t.schedule.cron+" UTC","warn"):""}
        ${t.filter?`<span class="muted">${esc(JSON.stringify(t.filter))}</span>`:""}</p>`).join("")}
      <p class="small">Target: ${a.stage? "stage <b>"+esc(a.stage)+"</b>" : "worker <b>"+esc(a.worker||"foreman")+"</b>"}</p>
      <p class="muted small">${esc(a.prompt)}</p>
      <button class="ghost" onclick="fireAutomation('${a.name}')">▶ Fire now</button>
    </div>`).join("")}</div>`;
}
async function fireAutomation(name) {
  const r = await api(`/api/automations/${name}/fire`, {method:"POST",
    headers:{"Content-Type":"application/json"}, body:"{}"});
  toast("Automation fired"); await refresh(); SELECTED_RUN = r.id; render();
}

function webhooks() {
  $("#main").innerHTML = `<h1>Webhooks</h1>
    <p class="muted">Custom inbound sources (error monitors, CI, anything that can POST).
    Secret values live in the runtime environment — files hold names only.</p>
    <div class="grid">${Object.values(DEFN.webhooks).map(w=>`<div class="card">
      <b>${esc(w.name)}</b> ${chip(w.enabled?"enabled":"disabled", w.enabled?"ok":"bad")}
      <p class="small">Auth: ${esc(w.authMode||"token")} · Secret: <code>${esc(w.secretName)}</code><br>
      Delivery header: ${esc(w.deliveryIdHeader||"—")}</p>
      <p class="small muted">POST /api/webhooks/${esc(w.name)} with header X-Webhook-Token</p>
      <button class="ghost" onclick="testWebhook('${w.name}')">Send test delivery</button>
    </div>`).join("")}</div>`;
}
async function testWebhook(name) {
  const r = await api(`/api/webhooks/${name}`, {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({title:"Test alert: example error", severity:"high"})});
  toast(r.id ? "Webhook accepted — run created" : "Webhook rejected: "+(r.error||""));
  setTimeout(refresh, 600);
}

function runners() {
  $("#main").innerHTML = `<h1>Runners</h1>
    <p class="muted">Sandboxes workers execute in. Every run gets its own; parallel runs never share one.</p>
    <div class="grid">${Object.values(DEFN.runners).map(r=>`<div class="card">
      <b>${esc(r.name)}</b> ${chip((r.platform||{}).os||"linux")}
      <p class="muted small">${esc(r.description||"")}</p>
      <p class="small">${r.instanceShape?`${r.instanceShape.vcpus} vCPU · ${r.instanceShape.memoryGb} GB<br>`:""}
      ${((r.platform||{}).linux||{}).dockerImage?`Image: <code>${esc(r.platform.linux.dockerImage)}</code><br>`:""}
      ${(r.capabilities||{}).computerUse?"Computer use: on<br>":""}
      ${(r.setupCommands||[]).length?`Setup: <code>${esc(r.setupCommands.join(" && "))}</code>`:""}</p>
    </div>`).join("")}</div>`;
}

function scorers() {
  $("#main").innerHTML = `<h1>Scorers</h1>
    <p class="muted">LLM-as-judge rubrics that grade finished work, so quality is measured — not vibes.
    (Locally, a heuristic stand-in applies the labels; plug in a judge model to go live.)</p>
    <div class="grid">${Object.values(DEFN.scorers).map(s=>`<div class="card">
      <b>${esc(s.name)}</b><p class="muted small">${esc(s.description||"")}</p>
      <p class="small">Targets: ${(s.stages||s.workers||["task"]).map(t=>chip(t)).join(" ")}
      · passing ≥ ${s.passingScore} · sampling ${s.samplingRate ?? 100}%</p>
      <p>${(s.labels||[]).map(l=>chip(`${l.value} (${l.score})`, l.score>=s.passingScore?"ok":"bad")).join(" ")}</p>
      <details><summary class="small">Rubric</summary><pre>${esc(s.rubric)}</pre></details>
    </div>`).join("")}</div>`;
}

async function benchmarks() {
  const results = (await api("/api/benchmarks/results")).results;
  $("#main").innerHTML = `<h1>Benchmarks</h1>
    <p class="muted">Replay past tasks across model configurations before changing the factory.
    Tasks pin starting repos to exact commit SHAs so trials are reproducible.</p>
    ${Object.values(DEFN.benchmarks).map(suite=>`<div class="card" style="margin-bottom:12px">
      <b>${esc(suite.name)}</b> ${chip("stage: "+(suite.stage||"task"))}
      <p class="muted small">${esc(suite.description||"")}</p>
      <p class="small">Configurations: ${(suite.configurations||[]).map(c=>chip(c.name)).join(" ")}</p>
      ${Object.values(suite.taskDefs).map(t=>`<div class="event"><b>${esc(t.title)}</b>
        <div class="muted small">${esc(t.successCriteria)}</div>
        <div class="small">${(t.startingRepoRefs||[]).map(r=>chip(r)).join(" ")}</div></div>`).join("")}
      <p><button class="primary" onclick="runBenchmark('${suite.slug}')">Run benchmark (simulated)</button></p>
    </div>`).join("")}
    <h2>Results</h2>
    ${results.length?`<table><tr><th>Configuration</th><th>Task</th><th>Score</th><th>Cost</th><th>Time</th></tr>
      ${results.map(r=>`<tr><td>${esc(r.configuration)}</td><td>${esc(r.task)}</td>
      <td>${chip(r.score, r.score>=0.8?"ok":"warn")}</td><td>$${r.cost}</td><td>${Math.round(r.seconds/60)}m</td></tr>`).join("")}</table>`
      :'<p class="muted">No benchmark results yet.</p>'}`;
}
async function runBenchmark(slug) {
  await api(`/api/benchmarks/${slug}/run`, {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
  toast("Benchmark finished (simulated)"); render();
}

function components() {
  $("#main").innerHTML = `<h1>Factory Components</h1>
    <p class="muted">Reusable pieces a factory can extend instead of copying — blueprints, workers, and
    skills shared like dependencies. This factory defines its own; it can also extend shared ones
    (e.g. <code>warp/core@^1</code>) when run on a runtime that resolves them.</p>
    <h2>This factory's components</h2>
    <table><tr><th>Component</th><th>Type</th><th>Where</th></tr>
    <tr><td>Blueprint (${Object.keys(DEFN.stages).length} stages)</td><td>blueprint</td><td><code>factory/factory.yaml</code></td></tr>
    ${Object.keys(DEFN.workers).map(w=>`<tr><td>${esc(w)}</td><td>worker</td><td><code>factory/workers/${esc(w)}/worker.md</code></td></tr>`).join("")}
    ${DEFN.skills.map(s=>`<tr><td>${esc(s.name)}</td><td>skill</td><td><code>factory/skills/${esc(s.name)}/SKILL.md</code></td></tr>`).join("")}
    </table>
    <h2>Extending a shared component</h2>
    <pre>blueprint:
  extends: warp/core@^1   # shared blueprint, version-pinned

# workers/task-worker/worker.md
---
extends: warp/core/task-worker@^1
---</pre>
    <p class="muted small">Reference: github.com/warpdotdev/open-factory-spec §4.1 and the
    factory-components repo shown at the end of the video.</p>`;
}

function definition() {
  const v = DEFN.validation;
  $("#main").innerHTML = `<h1>Factory definition</h1>
    <p class="muted">The whole factory as code, loaded from <code>factory/</code> and validated
    against Open Factory Spec cross-file rules.</p>
    ${v.valid?'<p><span class="chip ok">valid</span></p>':
      v.errors.map(e=>`<p><span class="chip bad">error</span> ${esc(e)}</p>`).join("")}
    ${v.warnings.map(w=>`<p><span class="chip warn">warning</span> ${esc(w)}</p>`).join("")}
    <pre>${esc(JSON.stringify({factory:DEFN.factory, blueprint:DEFN.blueprint}, null, 2))}</pre>`;
}

function settings() {
  const f = DEFN.factory;
  $("#main").innerHTML = `<h1>Factory settings</h1>
    <h2>Repositories</h2>
    <table><tr><th>Repo</th><th>Forge</th><th>Checkout</th></tr>
    ${(f.repositories||[]).map(r=>`<tr><td>${esc(r.owner)}/${esc(r.name)}</td>
      <td>${esc(r.codeForge||(f.codeForges||[])[0]||"github")}</td>
      <td>${r.deferred?chip("deferred","warn"):chip("eager","ok")}</td></tr>`).join("")}</table>
    <h2>Integrations</h2><p>${(f.integrations||[]).map(i=>chip(i.type)).join(" ")}</p>
    <h2>Defaults</h2>
    <p class="small">Workers inherit: <code>${esc(JSON.stringify(f.workerDefaults))}</code><br>
    Scorers inherit: <code>${esc(JSON.stringify(f.scorerDefaults))}</code></p>
    <h2>Secrets (names only)</h2>
    <p>${(f.secrets||[]).map(s=>chip(s)).join(" ")}</p>
    <p class="muted small">Values are provided by the runtime environment, never stored in factory files.</p>`;
}

refresh();
setInterval(() => { if (SCREEN !== "new") refresh(); }, 5000);
