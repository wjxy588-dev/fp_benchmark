/* AgentBench 前端逻辑 */
const $ = (s) => document.querySelector(s);
const api = async (path, opts = {}) => {
  const r = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
};

const toast = (msg) => {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2500);
};

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const pct = (v) => (v == null ? "-" : (v * 100).toFixed(1) + "%");
const fmtTime = (ts) => (ts ? new Date(ts * 1000).toLocaleString("zh-CN") : "-");

/* ---------- 页面切换 ---------- */
document.querySelectorAll(".tab").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".page").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $("#page-" + btn.dataset.page).classList.add("active");
    loadPage(btn.dataset.page);
  };
});

function loadPage(page) {
  if (page === "dashboard") loadDashboard();
  if (page === "datasets") loadDatasets();
  if (page === "agents") loadAgents();
  if (page === "newrun") loadNewRunForm();
  if (page === "runs") loadRuns();
  if (page === "compare") loadCompareSelect();
}

/* ---------- 概览 ---------- */
async function loadDashboard() {
  const [datasets, agents, runs] = await Promise.all([
    api("/api/datasets"), api("/api/agents"), api("/api/runs"),
  ]);
  const scored = runs.filter((r) => r.avg_score != null);
  const avgAll = scored.length
    ? (scored.reduce((s, r) => s + r.avg_score, 0) / scored.length).toFixed(3)
    : "-";
  $("#stat-cards").innerHTML = [
    ["数据集", datasets.length, `共 ${datasets.reduce((s, d) => s + d.case_count, 0)} 条用例`],
    ["已注册 Agent", agents.length, ""],
    ["评测运行", runs.length, `${runs.filter((r) => r.status === "running").length} 个进行中`],
    ["平均综合分", avgAll, "全部已完成运行"],
  ].map(([l, v, sub]) => `<div class="card"><div class="label">${l}</div><div class="value">${v}</div><div class="sub">${sub}</div></div>`).join("");

  renderRunTable($("#recent-runs"), runs.slice(0, 8), false);
}

/* ---------- 数据集 ---------- */
let currentDataset = null;

async function loadDatasets() {
  const datasets = await api("/api/datasets");
  $("#dataset-list").innerHTML = datasets.length
    ? `<table><tr><th>ID</th><th>名称</th><th>描述</th><th>用例数</th><th>创建时间</th><th>操作</th></tr>` +
      datasets.map((d) => `<tr>
        <td>${d.id}</td><td><b>${esc(d.name)}</b></td><td>${esc(d.description)}</td>
        <td>${d.case_count}</td><td>${fmtTime(d.created_at)}</td>
        <td>
          <button class="btn small" onclick="viewCases(${d.id}, '${esc(d.name)}')">查看用例</button>
          <button class="btn small danger" onclick="deleteDataset(${d.id})">删除</button>
        </td></tr>`).join("") + `</table>`
    : `<p class="muted">暂无数据集，先创建一个。</p>`;
}

async function createDataset() {
  const name = $("#ds-name").value.trim();
  if (!name) return toast("请输入数据集名称");
  try {
    await api("/api/datasets", { method: "POST", body: { name, description: $("#ds-desc").value } });
    $("#ds-name").value = ""; $("#ds-desc").value = "";
    toast("创建成功");
    loadDatasets();
  } catch (e) { toast(e.message); }
}

async function deleteDataset(id) {
  if (!confirm("删除数据集将同时删除其所有用例，确认？")) return;
  await api(`/api/datasets/${id}`, { method: "DELETE" });
  toast("已删除");
  loadDatasets();
}

async function viewCases(id, name) {
  currentDataset = id;
  $("#case-panel").style.display = "block";
  $("#case-panel-title").textContent = `用例列表 - ${name}`;
  const cases = await api(`/api/datasets/${id}/cases`);
  $("#case-list").innerHTML = cases.length
    ? `<table><tr><th>ID</th><th>输入</th><th>参考答案</th><th>标签</th></tr>` +
      cases.map((c) => `<tr><td>${c.id}</td><td>${esc(c.input.slice(0, 80))}</td>
        <td>${esc((c.expected || "").slice(0, 60))}</td>
        <td>${JSON.parse(c.tags || "[]").map((t) => `<span class="badge tag">${esc(t)}</span>`).join("")}</td></tr>`).join("") + `</table>`
    : `<p class="muted">该数据集还没有用例。</p>`;
}

async function bulkAddCases() {
  if (!currentDataset) return;
  const lines = $("#bulk-cases").value.split("\n").map((l) => l.trim()).filter(Boolean);
  const cases = [];
  for (const line of lines) {
    try { cases.push(JSON.parse(line)); }
    catch { return toast(`JSON 解析失败: ${line.slice(0, 50)}`); }
  }
  if (!cases.length) return toast("请输入用例");
  try {
    const r = await api(`/api/datasets/${currentDataset}/cases`, { method: "POST", body: { cases } });
    toast(`导入 ${r.inserted} 条用例`);
    $("#bulk-cases").value = "";
    viewCases(currentDataset, $("#case-panel-title").textContent.replace("用例列表 - ", ""));
    loadDatasets();
  } catch (e) { toast(e.message); }
}

/* ---------- Agent ---------- */
async function loadAgents() {
  const agents = await api("/api/agents");
  $("#agent-list").innerHTML = agents.length
    ? `<table><tr><th>ID</th><th>名称</th><th>类型</th><th>配置</th><th>操作</th></tr>` +
      agents.map((a) => `<tr><td>${a.id}</td><td><b>${esc(a.name)}</b></td>
        <td><span class="badge tag">${a.type}</span></td>
        <td class="mono">${esc(a.config.slice(0, 80))}</td>
        <td><button class="btn small danger" onclick="deleteAgent(${a.id})">删除</button></td></tr>`).join("") + `</table>`
    : `<p class="muted">暂无 Agent。可注册 HTTP Agent，或注册内置 Demo Agent 快速体验。</p>`;
}

async function createAgent() {
  const name = $("#ag-name").value.trim();
  if (!name) return toast("请输入名称");
  let config = {};
  const raw = $("#ag-config").value.trim();
  if (raw) { try { config = JSON.parse(raw); } catch { return toast("配置 JSON 无效"); } }
  try {
    await api("/api/agents", { method: "POST", body: { name, type: $("#ag-type").value, config } });
    $("#ag-name").value = ""; $("#ag-config").value = "";
    toast("注册成功");
    loadAgents();
  } catch (e) { toast(e.message); }
}

async function deleteAgent(id) {
  if (!confirm("确认删除该 Agent？")) return;
  await api(`/api/agents/${id}`, { method: "DELETE" });
  loadAgents();
}

/* ---------- 发起评测 ---------- */
async function loadNewRunForm() {
  const [datasets, agents, ev] = await Promise.all([
    api("/api/datasets"), api("/api/agents"), api("/api/evaluators"),
  ]);
  $("#run-dataset").innerHTML = datasets.map((d) =>
    `<option value="${d.id}">${esc(d.name)}（${d.case_count} 用例）</option>`).join("");
  $("#run-agent").innerHTML = agents.map((a) =>
    `<option value="${a.id}">${esc(a.name)}（${a.type}）</option>`).join("");
  $("#run-evaluators").innerHTML = ev.evaluators.map((name) =>
    `<label><input type="checkbox" value="${name}" ${["contains", "llm_judge"].includes(name) ? "checked" : ""}> ${name}</label>`).join("");
}

async function createRun() {
  const name = $("#run-name").value.trim() || `run-${Date.now()}`;
  const evaluators = [...document.querySelectorAll("#run-evaluators input:checked")].map((c) => c.value);
  if (!evaluators.length) return toast("至少选择一个评分器");
  const judge_config = {};
  if ($("#judge-base").value) judge_config.base_url = $("#judge-base").value;
  if ($("#judge-key").value) judge_config.api_key = $("#judge-key").value;
  if ($("#judge-model").value) judge_config.model = $("#judge-model").value;
  try {
    await api("/api/runs", {
      method: "POST",
      body: {
        name,
        dataset_id: +$("#run-dataset").value,
        agent_id: +$("#run-agent").value,
        evaluators,
        concurrency: +$("#run-concurrency").value || 4,
        judge_config,
      },
    });
    toast("评测已启动");
    document.querySelector('[data-page="runs"]').click();
  } catch (e) { toast(e.message); }
}

/* ---------- 运行列表与结果 ---------- */
let pollTimer = null;
let currentRun = null;
let runChart = null;

function renderRunTable(el, runs, clickable = true) {
  el.innerHTML = runs.length
    ? `<table><tr><th>ID</th><th>名称</th><th>数据集</th><th>Agent</th><th>状态</th><th>平均分</th><th>进度</th><th>时间</th></tr>` +
      runs.map((r) => `<tr ${clickable ? `class="clickable" onclick="viewRun(${r.id})"` : ""}>
        <td>${r.id}</td><td><b>${esc(r.name)}</b></td><td>${esc(r.dataset_name)}</td><td>${esc(r.agent_name)}</td>
        <td><span class="badge ${r.status}">${r.status}</span></td>
        <td>${r.avg_score != null ? r.avg_score.toFixed(3) : "-"}</td>
        <td>${r.progress
          ? `<div class="progress-bar" style="width:120px"><div style="width:${(r.progress.done / Math.max(r.progress.total, 1)) * 100}%"></div></div>
             <span class="muted">${r.progress.done}/${r.progress.total}</span>`
          : `${r.result_count ?? "-"} 条`}</td>
        <td class="muted">${fmtTime(r.created_at)}</td></tr>`).join("") + `</table>`
    : `<p class="muted">暂无评测运行。</p>`;
}

async function loadRuns() {
  const runs = await api("/api/runs");
  renderRunTable($("#run-list"), runs);
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    const fresh = await api("/api/runs");
    renderRunTable($("#run-list"), fresh);
    if (currentRun && fresh.find((r) => r.id === currentRun && r.status !== "running")) {
      clearInterval(pollTimer);
      viewRun(currentRun);
    }
  }, 2000);
}

async function viewRun(runId) {
  currentRun = runId;
  const [summary, results] = await Promise.all([
    api(`/api/runs/${runId}/summary`), api(`/api/runs/${runId}/results`),
  ]);
  $("#run-detail").style.display = "block";
  $("#run-detail-title").textContent = `运行 #${runId} · ${summary.run.name}`;
  $("#run-summary-cards").innerHTML = [
    ["综合平均分", summary.avg_score ?? "-", ""],
    ["通过率(≥0.6)", pct(summary.pass_rate), `${summary.total} 条用例`],
    ["人工评分", summary.avg_human_score ?? "-", `已标注 ${summary.human_annotated} 条`],
    ["平均延迟", summary.avg_latency_ms + " ms", ""],
    ["总 Token", summary.total_tokens, ""],
    ["平均工具调用", summary.avg_tool_calls, `平均步数 ${summary.avg_steps}`],
    ["执行错误", summary.errors, ""],
  ].map(([l, v, sub]) => `<div class="card"><div class="label">${l}</div><div class="value">${v}</div><div class="sub">${sub}</div></div>`).join("");

  // 评分器维度柱状图
  const evNames = Object.keys(summary.evaluator_stats);
  if (runChart) runChart.destroy();
  if (evNames.length) {
    runChart = new Chart($("#run-chart"), {
      type: "bar",
      data: {
        labels: evNames,
        datasets: [
          { label: "通过率", data: evNames.map((n) => summary.evaluator_stats[n].pass_rate), backgroundColor: "#2563eb" },
          { label: "平均分", data: evNames.map((n) => summary.evaluator_stats[n].avg_score), backgroundColor: "#93c5fd" },
        ],
      },
      options: { scales: { y: { min: 0, max: 1 } }, plugins: { title: { display: true, text: "各评分器表现" } } },
    });
  }

  $("#result-list").innerHTML = `<table><tr><th>ID</th><th>输入</th><th>输出</th><th>综合分</th><th>人工</th><th>延迟</th><th>Token</th><th>工具</th><th>状态</th></tr>` +
    results.map((r) => `<tr class="clickable" onclick="viewResult(${r.id})">
      <td>${r.id}</td><td>${esc(r.input.slice(0, 50))}</td><td>${esc((r.output || "").slice(0, 50))}</td>
      <td class="${r.aggregate_score >= 0.6 ? "pass-text" : "fail-text"}">${r.aggregate_score ?? "-"}</td>
      <td>${r.human_score != null ? "⭐" + r.human_score : "-"}</td>
      <td>${r.latency_ms}ms</td><td>${r.prompt_tokens + r.completion_tokens}</td><td>${r.tool_calls}</td>
      <td>${r.error ? `<span class="badge fail">错误</span>` : `<span class="badge pass">正常</span>`}</td></tr>`).join("") + `</table>`;
}

/* ---------- 结果详情 & 标注 ---------- */
let annotateScore = 0;

async function viewResult(resultId) {
  const r = await api(`/api/results/${resultId}`);
  annotateScore = r.human_score ?? 0;
  const traj = r.trajectory.map((s) => {
    const label = { thought: "思考", tool_call: `工具调用: ${s.tool || ""}`, observation: "观察", final_answer: "最终回答" }[s.type] || s.type;
    const detail = s.type === "tool_call" ? JSON.stringify(s.args || {}) : s.content;
    return `<div class="traj-step ${s.type}"><div class="type">${esc(label)}</div><div class="content">${esc(detail)}</div></div>`;
  }).join("");

  const chips = Object.entries(r.scores).map(([name, s]) =>
    `<div class="score-chip">
      <div class="name ${s.passed ? "pass-text" : "fail-text"}">${name}: ${typeof s.score === "number" ? s.score.toFixed(2) : s.score} ${s.passed ? "✓" : "✗"}</div>
      <div class="reason">${esc(s.reason || "")}</div>
    </div>`).join("");

  $("#modal-body").innerHTML = `
    <h3>结果 #${r.id}</h3>
    <div class="kv">
      <div class="k">任务输入</div><div>${esc(r.input)}</div>
      <div class="k">参考答案</div><div>${esc(r.expected || "（无）")}</div>
      <div class="k">Agent 输出</div><div style="white-space:pre-wrap">${esc(r.output || "（空）")}</div>
      ${r.error ? `<div class="k">错误</div><div class="fail-text">${esc(r.error)}</div>` : ""}
      <div class="k">过程指标</div><div>延迟 ${r.latency_ms}ms · prompt ${r.prompt_tokens} tok · completion ${r.completion_tokens} tok · 工具调用 ${r.tool_calls} 次 · ${r.steps} 步</div>
    </div>
    <h4>自动评分</h4>
    <div class="score-chips">${chips || '<span class="muted">无</span>'}</div>
    <h4>执行轨迹</h4>
    <div class="trajectory">${traj || '<span class="muted">无轨迹</span>'}</div>
    <div class="annotate-box">
      <h4>人工标注（0-5 分）</h4>
      <div class="star-row">${[1, 2, 3, 4, 5].map((i) =>
        `<span class="star ${annotateScore >= i ? "on" : ""}" data-v="${i}" onclick="setStar(${i})">★</span>`).join("")}
        <span class="muted" style="margin-left:8px" id="star-label">${annotateScore ? annotateScore + " 分" : "未评分"}</span></div>
      <textarea id="human-note" rows="2" placeholder="备注（可选）" style="width:100%">${esc(r.human_note || "")}</textarea>
      <div style="margin-top:8px">
        <button class="btn primary" onclick="submitAnnotate(${r.id})">保存标注</button>
        <button class="btn" onclick="closeModal()">关闭</button>
      </div>
    </div>`;
  $("#modal-mask").classList.add("open");
}

function setStar(v) {
  annotateScore = v;
  document.querySelectorAll(".star").forEach((s) => s.classList.toggle("on", +s.dataset.v <= v));
  $("#star-label").textContent = v + " 分";
}

async function submitAnnotate(resultId) {
  try {
    await api(`/api/results/${resultId}/annotate`, {
      method: "POST",
      body: { human_score: annotateScore, human_note: $("#human-note").value },
    });
    toast("标注已保存");
    closeModal();
    if (currentRun) viewRun(currentRun);
  } catch (e) { toast(e.message); }
}

function closeModal(e) {
  if (e && e.target.id !== "modal-mask") return;
  $("#modal-mask").classList.remove("open");
}

/* ---------- 对比 ---------- */
let compareCharts = [];

async function loadCompareSelect() {
  const runs = await api("/api/runs");
  $("#compare-select").innerHTML = runs.filter((r) => r.status === "completed").map((r) =>
    `<label><input type="checkbox" value="${r.id}"> #${r.id} ${esc(r.name)}（${esc(r.agent_name)} · 均分 ${r.avg_score ?? "-"}）</label>`).join("")
    || '<span class="muted">暂无已完成的运行</span>';
}

async function doCompare() {
  const ids = [...document.querySelectorAll("#compare-select input:checked")].map((c) => c.value);
  if (ids.length < 2) return toast("请至少选择两个运行");
  const data = await api(`/api/compare?ids=${ids.join(",")}`);
  compareCharts.forEach((c) => c.destroy());
  compareCharts = [];

  const labels = data.runs.map((s) => `#${s.run.id} ${s.run.name}`);
  const metrics = [
    ["综合平均分", (s) => s.avg_score],
    ["通过率", (s) => s.pass_rate],
    ["平均延迟(ms)", (s) => s.avg_latency_ms],
    ["平均工具调用", (s) => s.avg_tool_calls],
  ];

  $("#compare-result").innerHTML =
    `<div class="panel"><table><tr><th>运行</th><th>Agent</th><th>数据集</th><th>综合分</th><th>通过率</th><th>人工评分</th><th>延迟</th><th>Token</th><th>工具调用</th><th>步数</th></tr>` +
    data.runs.map((s) => `<tr><td><b>#${s.run.id} ${esc(s.run.name)}</b></td><td>${esc(s.run.agent_name)}</td>
      <td>${esc(s.run.dataset_name)}</td><td>${s.avg_score ?? "-"}</td><td>${pct(s.pass_rate)}</td>
      <td>${s.avg_human_score ?? "-"}</td><td>${s.avg_latency_ms}ms</td><td>${s.total_tokens}</td>
      <td>${s.avg_tool_calls}</td><td>${s.avg_steps}</td></tr>`).join("") + `</table></div>` +
    metrics.map((_, i) => `<div class="chart-box"><canvas id="cmp-chart-${i}"></canvas></div>`).join("");

  metrics.forEach(([label, fn], i) => {
    compareCharts.push(new Chart($(`#cmp-chart-${i}`), {
      type: "bar",
      data: { labels, datasets: [{ label, data: data.runs.map(fn), backgroundColor: ["#2563eb", "#7c3aed", "#059669", "#d97706", "#dc2626"] }] },
      options: { plugins: { title: { display: true, text: label } } },
    }));
  });
}

/* ---------- 启动 ---------- */
loadDashboard();
