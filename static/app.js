const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pct = (x) => (x == null ? "–" : (100 * x).toFixed(1));
const NAMES = { B0: "B0 · Standard RAG", P0: "P0 · Basic", P1: "P1 · Rubric", P2: "P2 · Structured" };
let INFO = null;
let QUESTIONS = [];
let RUNS = [];
let pollTimer = null;

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = body.detail;
    throw new Error(typeof d === "string" ? d : d ? JSON.stringify(d) : `${res.status} ${res.statusText}`);
  }
  return body;
}

// ---------- Tabs and segmented controls ----------

document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((s) => (s.hidden = s.id !== "tab-" + name));
  if (name === "results") loadResults();
}

function seg(id) {
  const el = $(id);
  el.onclick = (e) => {
    const b = e.target.closest("button");
    if (b) el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
  };
  return () => el.querySelector(".on").dataset.v;
}
const getCond = seg("#condSeg");
const getMethod = seg("#methodSeg");

// ---------- Trace rendering (shared by playground, run browser and failure cases) ----------

function titlesList(titles, gold) {
  return `<ul class="titles">${titles
    .map((t) => (gold.includes(t) ? `<li class="gold">★ ${esc(t)}</li>` : `<li>${esc(t)}</li>`))
    .join("")}</ul>`;
}

function routeTag(x) {
  return x === "invalid"
    ? `<span class="chip bad">invalid output → treated as ACCEPT</span>`
    : `<span class="chip">${esc(x.toUpperCase())}</span>`;
}

function renderTrace(r) {
  const gold = r.gold_titles || [];
  const path = r.route_path || [];
  const steps = [["", `Retrieve top-${r.first_retrieval.length} from local corpus${r.condition === "degraded" ? " (gold passages removed)" : ""}`, titlesList(r.first_retrieval, gold)]];
  if (r.method !== "B0") {
    steps.push([path[0] === "invalid" ? "bad" : "", `Grade → ${routeTag(path[0])}`, ""]);
    if (path[0] === "rewrite") {
      steps.push(["", "Rewrite query and retrieve again", `<div class="small">“${esc(r.rewrite_query)}”</div>`]);
      steps.push([path[1] === "invalid" ? "bad" : "", `Re-grade → ${routeTag(path[1])}${path[1] !== "accept" ? " (one retry only → fallback)" : ""}`,
        r.final_source === "local" ? titlesList(r.final_passages, gold) : ""]);
    }
    if (r.final_source === "web") steps.push(["", "Fallback: search the simulated web pool", titlesList(r.final_passages, gold)]);
  }
  const scored = r.f1 != null;
  steps.push([scored ? (r.f1 > 0 ? "ok" : "bad") : "", `Generate answer from ${r.final_source} evidence`, ""]);

  const routeChip = r.routing_correct == null ? "" : r.routing_correct ? `<span class="chip ok">routing ✓</span>` : `<span class="chip bad">routing ✗</span>`;
  const recall = r.gold_recall == null ? "" : `<span class="chip">gold in evidence ${Math.round(r.gold_recall * gold.length)}/${gold.length}</span>`;
  const calls = (r.calls || [])
    .map((c) => `<div class="call"><b>${esc(c.step)}</b> <span class="muted small">${c.in_tokens} in · ${c.out_tokens} out · ${esc(c.stop_reason)}</span>
      <div class="small muted">Prompt</div><pre>${esc(c.prompt)}</pre><div class="small muted">Output</div><pre>${esc(c.output)}</pre></div>`)
    .join("");
  return `<article class="trace" style="--m: var(--${r.method})">
    <div class="trace-head"><span class="mbadge">${NAMES[r.method]}</span><span class="chip">${esc(r.condition)}</span>${routeChip}${r.mock ? '<span class="chip warn">mock</span>' : ""}</div>
    <div class="answer"><div class="label">Answer</div><div class="v">${esc(r.answer) || "<span class='muted'>(empty)</span>"}</div>
      ${scored ? `<div class="small">Gold: <b>${esc(r.gold_answer)}</b> · EM ${r.em} · F1 ${r.f1.toFixed(2)}</div>` : `<div class="small muted">Custom question: not scored</div>`}</div>
    <ol class="flow">${steps.map(([cls, title, body]) => `<li class="${cls}"><div class="step">${title}</div>${body}</li>`).join("")}</ol>
    <div class="stats"><span class="chip">${r.n_calls} LLM calls</span><span class="chip">${r.in_tokens} in / ${r.out_tokens} out tokens</span><span class="chip">${r.latency_s.toFixed(2)} s</span>${recall}</div>
    ${calls ? `<details><summary>Show all ${r.calls.length} LLM calls (prompts and raw outputs)</summary>${calls}</details>` : ""}
  </article>`;
}

// ---------- Playground ----------

function questionMeta() {
  const v = $("#qsel").value;
  $("#qcustom").hidden = v !== "__custom";
  if (v === "__custom") {
    $("#qmeta").innerHTML = `<span class="muted">Custom questions run through the same pipeline but have no gold answer or gold passages, so they are not scored and the degraded condition removes nothing.</span>`;
    return;
  }
  const q = QUESTIONS.find((x) => x.id === v);
  if (q) $("#qmeta").innerHTML = `Gold answer: <b>${esc(q.answer)}</b> · Gold passages: ${q.gold_titles.map((t) => `<span class="chip ok">★ ${esc(t)}</span>`).join(" ")} · <span class="muted">${esc(q.type)}, ${esc(q.level)}</span>`;
}
$("#qsel").onchange = questionMeta;

function playgroundRequest(method) {
  const v = $("#qsel").value;
  const base = { method, condition: getCond() };
  return v === "__custom" ? { ...base, question: $("#qcustom").value } : { ...base, qid: v };
}

async function runMethods(methods) {
  $("#pgOut").innerHTML = `<div class="traces">${methods
    .map((m) => `<div class="trace" style="--m: var(--${m})" id="slot-${m}"><div class="loading">Running ${NAMES[m]}…</div></div>`)
    .join("")}</div>`;
  $("#runOne").disabled = $("#runAll").disabled = true;
  for (const m of methods) { // one at a time, so latency numbers are not inflated by parallel calls
    const slot = $("#slot-" + m);
    try {
      slot.outerHTML = renderTrace(await api("/api/run", { method: "POST", body: JSON.stringify(playgroundRequest(m)) }));
    } catch (e) {
      slot.innerHTML = `<div class="error">${esc(e.message)}</div>`;
    }
  }
  $("#runOne").disabled = $("#runAll").disabled = false;
}
$("#runOne").onclick = () => runMethods([getMethod()]);
$("#runAll").onclick = () => runMethods(INFO.methods);

// ---------- Experiment ----------

function checkedValues(id) {
  return [...document.querySelectorAll(`${id} input:checked`)].map((i) => i.value);
}

function updateCount() {
  const n = Math.max(1, Math.min(80, +$("#expN").value || 0));
  const m = checkedValues("#expMethods").length;
  const c = checkedValues("#expConds").length;
  $("#expCount").textContent = `${n} questions × ${m} methods × ${c} conditions = ${n * m * c} runs (runs already saved are skipped).`;
}

function showJob(j) {
  $("#expBar").style.width = j.total ? `${(100 * j.done) / j.total}%` : j.finished_at ? "100%" : "0%";
  $("#expMsg").textContent = j.running ? `Running: ${j.done} / ${j.total || "?"} · transient errors: ${j.errors}` : j.message;
  $("#expCur").textContent = j.current || "";
  $("#expStart").disabled = $("#expEval").disabled = j.running;
  $("#expStop").disabled = !j.running;
}

async function poll() {
  const j = await api("/api/experiment");
  showJob(j);
  if (!j.running && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
    RUNS = [];
  }
  if (j.running && !pollTimer) pollTimer = setInterval(poll, 1500);
}

$("#expStart").onclick = async () => {
  try {
    showJob(await api("/api/experiment", {
      method: "POST",
      body: JSON.stringify({ n: +$("#expN").value, methods: checkedValues("#expMethods"), conditions: checkedValues("#expConds") }),
    }));
    poll();
  } catch (e) {
    $("#expMsg").textContent = e.message;
  }
};
$("#expStop").onclick = async () => {
  await api("/api/experiment/stop", { method: "POST" });
  $("#expMsg").textContent = "Stopping after the current run…";
};
$("#expEval").onclick = async () => {
  try {
    const s = await api("/api/evaluate", { method: "POST" });
    $("#expMsg").textContent = `Evaluated ${s.n_runs} runs. See the Results tab.`;
    RUNS = [];
  } catch (e) {
    $("#expMsg").textContent = e.message;
  }
};

// ---------- Results ----------

function resultTable(rows, cond) {
  const rs = rows.filter((r) => r.condition === cond);
  if (!rs.length) return "";
  const best = Math.max(...rs.map((r) => r.f1));
  const body = rs.map((r) => `<tr>
      <td><b style="color: var(--${r.method})">${r.method}</b></td><td class="num">${r.n}</td>
      <td class="num">${pct(r.em)}</td><td class="num ${r.f1 === best ? "best" : ""}">${pct(r.f1)}</td>
      <td class="num">${pct(r.routing_acc)}</td><td class="num">${pct(r.invalid_rate)}</td><td class="num">${pct(r.gold_recall)}</td>
      <td class="num">${r.latency_median.toFixed(2)}</td><td class="num">${Math.round(r.tokens)}</td><td class="num">${r.calls.toFixed(2)}</td></tr>`).join("");
  const routes = rs.filter((r) => r.method !== "B0")
    .map((r) => `<div><b>${r.method}</b>: ${Object.entries(r.routes).map(([k, v]) => `${esc(k)} (${v})`).join(", ")}</div>`).join("");
  return `<div class="panel"><h2>${cond === "clean" ? "Clean" : "Degraded"} condition</h2><div class="scroll"><table>
    <tr><th>Method</th><th>n</th><th>EM %</th><th>F1 %</th><th>Routing %</th><th>Invalid %</th><th>Gold recall %</th><th>Median s</th><th>Tokens</th><th>Calls</th></tr>${body}</table></div>
    <h3>Grader decisions</h3><div class="small muted">${routes || "–"}</div></div>`;
}

function comparisonTable(comps) {
  const unit = (m) => (m === "tokens" ? 1 : 100);
  const rows = comps.map((x) => {
    const u = unit(x.metric);
    const sig = x.ci_low > 0 || x.ci_high < 0;
    return `<tr><td>${x.condition}</td><td>${x.a} − ${x.b}</td><td>${x.metric}${x.metric === "tokens" ? "" : " (pp)"}</td><td class="num">${x.n}</td>
      <td class="num ${sig ? "sig" : ""}">${(u * x.diff).toFixed(1)}</td><td class="num">[${(u * x.ci_low).toFixed(1)}, ${(u * x.ci_high).toFixed(1)}]</td>
      <td class="num ${sig ? "sig" : ""}">${x.p < 0.001 ? "&lt;0.001" : x.p.toFixed(3)}</td></tr>`;
  }).join("");
  return `<div class="panel"><h2>Paired differences (bootstrap, same questions)</h2>
    <p class="small muted">H1: routing P1−P0 and P2−P0 · H2: degraded F1 of P0/P1/P2 − B0 · H3: tokens and clean F1 of P1/P2 − P0. Bold = 95% CI excludes 0.</p>
    <div class="scroll"><table><tr><th>Condition</th><th>A − B</th><th>Metric</th><th>n</th><th>Mean diff</th><th>95% CI</th><th>p</th></tr>${rows}</table></div></div>`;
}

async function loadResults() {
  const out = $("#resOut");
  loadRuns();
  let s;
  try {
    s = await api("/api/results");
  } catch {
    out.innerHTML = `<div class="panel muted">No results yet. Start an experiment (try a 10-question pilot) in the Experiment tab.</div>`;
    return;
  }
  const failures = s.failures
    .map((f, i) => `<tr class="click" data-run="${esc(f.condition)}|${esc(f.method)}|${esc(f.qid)}"><td>${i + 1}</td><td>${esc(f.kind)}</td>
      <td><b style="color: var(--${f.method})">${f.method}</b> · ${f.condition}</td><td>${esc(f.question)}</td><td>${esc(f.answer)}</td><td>${esc(f.gold_answer)}</td><td>${esc(f.route)}</td></tr>`)
    .join("");
  out.innerHTML = `
    <div class="panel"><h2>Results</h2>
      <p class="small">${esc(s.model)} · ${s.n_runs} runs · generated ${esc(s.generated_at)} ${s.mock ? '<span class="chip warn">MOCK MODE: not real results</span>' : ""}</p>
      ${s.excluded ? `<p class="small muted">${s.excluded} saved runs left out: their question was not finished by every method. A condition is shown only with 10+ complete questions.</p>` : ""}
      <p class="downloads small"><a href="/results/tables.md" target="_blank">tables.md</a><a href="/results/failure_cases.md" target="_blank">failure_cases.md</a>
      <a href="/results/runs.jsonl" target="_blank">runs.jsonl</a><a href="/results/summary.json" target="_blank">summary.json</a><a href="/results/quality_vs_cost.png" target="_blank">chart.png</a></p></div>
    <div class="grid2">${INFO.conditions.map((c) => resultTable(s.rows, c)).join("")}</div>
    <div class="panel"><h2>Quality vs. cost</h2><img class="chart" alt="Mean token F1 against mean tokens per question for each method and condition" src="/results/quality_vs_cost.png?t=${encodeURIComponent(s.generated_at)}"></div>
    ${comparisonTable(s.comparisons)}
    <div class="panel"><h2>Failure cases for the discussion</h2><div class="scroll"><table>
      <tr><th>#</th><th>Type</th><th>Run</th><th>Question</th><th>Answer</th><th>Gold</th><th>Route</th></tr>${failures || "<tr><td colspan=7 class=muted>None found</td></tr>"}</table></div></div>`;
}

async function loadRuns() {
  if (!RUNS.length) RUNS = await api("/api/runs").catch(() => []);
  const cond = $("#rbCond").value, method = $("#rbMethod").value, f = $("#rbFilter").value;
  const keep = (r) => (!cond || r.condition === cond) && (!method || r.method === method) &&
    (!f || (f === "wrongroute" && r.grader_valid && r.routing_correct === false) || (f === "invalid" && r.grader_valid === false) || (f === "f1zero" && r.f1 === 0));
  const rows = RUNS.filter(keep);
  $("#rbTable").innerHTML = `<tr><th>Condition</th><th>Method</th><th>Question</th><th>Answer</th><th>Gold</th><th>F1</th><th>Route</th><th>Source</th><th>Tokens</th><th>s</th></tr>` +
    (rows.length ? rows.slice(0, 700).map((r) => `<tr class="click" data-run="${esc(r.condition)}|${esc(r.method)}|${esc(r.qid)}">
      <td>${r.condition}</td><td><b style="color: var(--${r.method})">${r.method}</b></td><td>${esc(r.question)}</td><td>${esc(r.answer)}</td>
      <td>${esc(r.gold_answer)}</td><td class="num">${r.f1 == null ? "–" : r.f1.toFixed(2)}</td><td>${esc(r.route_path.join(" → ") || "–")}</td>
      <td>${r.final_source}</td><td class="num">${r.in_tokens + r.out_tokens}</td><td class="num">${r.latency_s.toFixed(2)}</td></tr>`).join("")
      : `<tr><td colspan="10" class="muted">No runs match.</td></tr>`);
}
["#rbCond", "#rbMethod", "#rbFilter"].forEach((id) => ($(id).onchange = loadRuns));

// Any table row with data-run opens the full trace in a dialog.
document.addEventListener("click", async (e) => {
  const row = e.target.closest("tr[data-run]");
  if (!row) return;
  const [c, m, q] = row.dataset.run.split("|");
  $("#dlgBody").innerHTML = `<div class="loading">Loading…</div>`;
  $("#dlg").showModal();
  try {
    $("#dlgBody").innerHTML = renderTrace(await api(`/api/runs/${encodeURIComponent(c)}/${encodeURIComponent(m)}/${encodeURIComponent(q)}`));
  } catch (err) {
    $("#dlgBody").innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
});
$("#dlgClose").onclick = () => $("#dlg").close();

// ---------- Prompts ----------

function renderPrompts(p) {
  const cards = [
    ["P0", "P0 · Basic grader", "A bare relevance question mapped onto the three routes. Parsed by finding exactly one route word."],
    ["P1", "P1 · Rubric grader", "Explicit criteria (relevance, coverage, sufficiency) and a decision rule. Must end with a ROUTE: line."],
    ["P2", "P2 · Structured grader", "The same criteria forced into a fixed JSON object with an evidence snippet. Anything that is not valid JSON with the four keys counts as invalid."],
    ["REWRITE", "Query rewrite (shared)", "Used by P0 to P2 when the grader says REWRITE. One retry only."],
    ["GENERATE", "Answer generation (shared)", "Identical for every method, including B0."],
  ];
  $("#promptOut").innerHTML = `<p class="muted">Only the grader prompt changes between P0, P1 and P2; retrieval, top-k, rewrite and generation prompts are held fixed. Model: ${esc(INFO.model)}, temperature ${INFO.temperature}, top-k ${INFO.top_k}.</p>` +
    cards.map(([k, title, desc]) => `<div class="panel"><h2>${title}</h2><p class="small muted">${desc}</p><pre>${esc(p[k])}</pre></div>`).join("");
}

// ---------- Start-up ----------

async function init() {
  try {
    INFO = await api("/api/info");
  } catch (e) {
    $("#banner").hidden = false;
    $("#banner").textContent = "Cannot reach the backend. Start it with: python server.py";
    return;
  }
  $("#chips").innerHTML = `<span class="chip">${esc(INFO.model)}</span><span class="chip">top-k ${INFO.top_k}</span>` +
    (INFO.mock ? `<span class="chip warn">MOCK LLM</span>` : `<span class="chip ok">live API</span>`) +
    (INFO.data_ready ? `<span class="chip ok">data ready</span>` : `<span class="chip bad">data missing</span>`);
  const notes = [];
  if (INFO.mock) notes.push("Mock mode: the LLM is a deterministic stand-in so the app runs offline. Use it to demo the interface, never for reported results (they are saved to results_mock/).");
  if (!INFO.data_ready) notes.push("The dataset and indexes are missing. Stop the server, run python prepare_data.py, then start it again.");
  if (notes.length) {
    $("#banner").hidden = false;
    $("#banner").innerHTML = notes.map(esc).join("<br>");
  }
  renderPrompts(INFO.prompts);
  $("#expMethods").innerHTML = INFO.methods.map((m) => `<label><input type="checkbox" value="${m}" checked> ${m}</label>`).join("");
  $("#expConds").innerHTML = INFO.conditions.map((c) => `<label><input type="checkbox" value="${c}" checked> ${c}</label>`).join("");
  $("#rbCond").innerHTML += INFO.conditions.map((c) => `<option>${c}</option>`).join("");
  $("#rbMethod").innerHTML += INFO.methods.map((m) => `<option>${m}</option>`).join("");
  document.querySelectorAll("#tab-experiment input").forEach((i) => (i.oninput = updateCount));
  updateCount();
  poll();
  if (!INFO.data_ready) return;
  QUESTIONS = await api("/api/questions");
  $("#qsel").innerHTML = QUESTIONS.map((q, i) => `<option value="${esc(q.id)}">${i + 1}. ${esc(q.question)}</option>`).join("") +
    `<option value="__custom">✎ Custom question…</option>`;
  questionMeta();
}
init();
