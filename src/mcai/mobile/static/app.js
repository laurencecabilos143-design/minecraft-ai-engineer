"use strict";

const state = {
  csrf: "",
  view: "dashboard",
  dashboard: null,
  tasks: [],
  taskCounts: {},
  proposals: [],
  screenshots: [],
  experiments: [],
  selectedProposal: null,
  pollTimer: null,
  toastTimer: null,
};

const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function shortSha(value) {
  const text = String(value || "");
  return text.length > 10 ? text.slice(0, 10) : text || "unknown";
}

function fmtDate(value) {
  if (!value) return "unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusClass(status) {
  if (["completed", "succeeded", "analyzed", "verified", "build_succeeded"].includes(status)) return "ok";
  if (["failed", "blocked", "unavailable", "build_failed", "critical_error"].includes(status)) return "bad";
  if (["awaiting_approval", "approval_required", "running", "timed_out", "unconfirmed", "not_run", "unverified"].includes(status)) return "warn";
  return "";
}

function pill(text, status) {
  return `<span class="pill ${statusClass(status)}">${esc(text || "unknown")}</span>`;
}

function kv(rows) {
  return rows.map(([key, value]) => (
    `<div class="kv-row"><span class="key">${esc(key)}</span>` +
    `<span class="value">${esc(value === null || value === undefined || value === "" ? "—" : value)}</span></div>`
  )).join("");
}

function empty(text) {
  return `<div class="empty">${esc(text)}</div>`;
}

function miniItem(title, meta) {
  return `<div class="mini-item"><div class="mini-title">${esc(title)}</div>` +
    (meta ? `<div class="mini-meta">${esc(meta)}</div>` : "") + "</div>";
}

function toast(message, kind = "") {
  const node = $("toast");
  node.textContent = message;
  node.className = `toast ${kind}`;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => node.classList.add("hidden"), 5000);
}

async function api(path, { method = "GET", body = null, csrf = false } = {}) {
  const headers = {};
  if (body !== null) headers["Content-Type"] = "application/json";
  if (csrf) headers["X-CSRF-Token"] = state.csrf;
  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === null ? undefined : JSON.stringify(body),
  });
  let data = {};
  try { data = await response.json(); } catch (_error) { data = {}; }
  if (response.status === 401) {
    if (path !== "/api/auth/login") showLogin();
    throw new Error(data?.error?.message || "authentication required");
  }
  if (!response.ok) {
    throw new Error(data?.error?.message || `request failed (${response.status})`);
  }
  return data;
}

function showLogin() {
  clearInterval(state.pollTimer);
  state.pollTimer = null;
  state.csrf = "";
  state.dashboard = null;
  closeModal();
  $("toast").classList.add("hidden");
  $("app").classList.add("hidden");
  $("login-screen").classList.remove("hidden");
  $("login-token").value = "";
}

function showApp() {
  $("login-screen").classList.add("hidden");
  $("app").classList.remove("hidden");
  showView("dashboard", { refresh: false });
  startPolling();
}

function startPolling() {
  if (state.pollTimer) clearInterval(state.pollTimer);
  state.pollTimer = setInterval(() => {
    if (document.hidden || $("app").classList.contains("hidden")) return;
    refreshDashboard().catch(() => {});
    refreshTasks().catch(() => {});
  }, 10000);
}

function showView(name, { refresh = true } = {}) {
  state.view = name;
  document.querySelectorAll(".view").forEach((node) => node.classList.add("hidden"));
  const selected = $(`view-${name}`);
  if (selected) selected.classList.remove("hidden");
  document.querySelectorAll(".nav-button").forEach((button) => {
    const active = button.dataset.view === name;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  if (refresh) {
    if (name === "dashboard") refreshDashboard().catch(showError);
    if (name === "tasks") refreshTasks().catch(showError);
    if (name === "review") refreshProposals().catch(showError);
    if (name === "screenshots") refreshScreenshots().catch(showError);
    if (name === "experiments") refreshExperiments().catch(showError);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function showError(error) {
  toast(error?.message || String(error), "bad");
}

async function refreshAll() {
  const jobs = [
    refreshDashboard(),
    refreshTasks(),
    refreshProposals(),
    refreshScreenshots(),
    refreshExperiments(),
  ];
  const results = await Promise.allSettled(jobs);
  const failure = results.find((item) => item.status === "rejected");
  if (failure) throw failure.reason;
}

async function refreshDashboard() {
  try {
    const data = await api("/api/dashboard");
    state.dashboard = data;
    renderDashboard(data);
    $("connection-pill").textContent = "connected";
    $("connection-pill").className = "pill ok";
  } catch (error) {
    $("connection-pill").textContent = "offline";
    $("connection-pill").className = "pill bad";
    throw error;
  }
}

function renderDashboard(data) {
  const project = data.project || {};
  const repo = data.repository || {};
  const task = data.task || {};
  const build = data.build || {};
  const runtime = data.runtime || {};
  const tests = data.test_status || {};
  $("project-name").textContent = project.name || "Minecraft AI Engineer";
  $("project-meta").textContent = `${project.loader || "unknown"} · Minecraft ${project.minecraft_version || "unknown"}`;
  $("project-kv").innerHTML = kv([
    ["Loader", project.loader],
    ["Minecraft", project.minecraft_version],
    ["Loader version", project.loader_version],
    ["Java files", project.java_count],
    ["Project root", project.root],
  ]);
  $("repo-kv").innerHTML = repo.available
    ? kv([["Branch", repo.branch], ["Commit", shortSha(repo.commit)], ["Working tree", repo.dirty ? "dirty" : "clean"]])
    : kv([["Repository", repo.error || "unavailable"]]);
  const active = (task.active || [])[0];
  $("task-kv").innerHTML = active
    ? kv([["Status", active.status], ["Kind", active.kind], ["Goal", active.goal], ["Phase", active.phase]])
    : kv([["Active task", "none"], ["Counts", JSON.stringify(task.counts || {})]]);
  $("build-kv").innerHTML = build.report
    ? kv([
      ["Status", build.report.status],
      ["Gradle confirmed", build.report.gradle_confirmed ? "yes" : "no"],
      ["Tasks", (build.report.tasks || []).join(", ")],
      ["Duration", `${Number(build.report.duration_seconds || 0).toFixed(1)}s`],
    ])
    : kv([["Status", build.status || "not_run"], ["Detail", build.error || "No build report yet"]]);
  const diagnostics = build.report?.diagnostics || [];
  $("build-diagnostics").innerHTML = (diagnostics.length
    ? diagnostics.slice(0, 4).map((item) => miniItem(item.message || "Build diagnostic", `${item.severity || "error"} · ${item.file || "unknown file"}`)).join("")
    : "") + `<div class="action-row"><button class="ghost" type="button" data-action="build-reports">All build reports</button></div>`;
  const run = runtime.run;
  $("runtime-kv").innerHTML = run
    ? kv([
      ["State", run.state],
      ["Backend", run.backend],
      ["Launch recorded", run.launch_recorded ? "yes" : "no"],
      ["Capture", run.capture_status],
      ["Screenshots", (run.screenshots || []).length],
    ])
    : kv([["Status", runtime.status || "not_run"], ["Detail", runtime.error || "No runtime run"] ]);
  $("runtime-evidence").innerHTML = (run
    ? miniItem("Evidence scope", runtime.evidence_scope || "runtime_run_present")
    : "") + `<div class="action-row"><button class="ghost" type="button" data-action="runtime-runs">Runtime runs</button></div>`;
  $("tests-kv").innerHTML = kv([["Status", tests.status || "not_run"], ["Detail", tests.detail || "No test runner connected"]]);

  const latest = data.latest_run;
  $("latest-run-status").className = `pill ${statusClass(latest?.status || "not_run")}`;
  $("latest-run-status").textContent = latest?.status || "not run";
  $("latest-run").innerHTML = latest
    ? kv([
      ["Goal", latest.goal],
      ["Outcome", latest.outcome],
      ["Phase", latest.phase],
      ["Iterations", `${latest.iterations || 0}/${latest.max_iterations || 0}`],
      ["Proposal", latest.proposal_id || "—"],
      ["Experiment", latest.experiment_id || "—"],
    ])
    : kv([["Latest run", "No improvement run recorded"]]);
  $("recent-operations").innerHTML = (data.recent_operations || []).length
    ? data.recent_operations.map((item) => miniItem(item.label, `${item.type} · ${item.status} · ${fmtDate(item.created_at)}`)).join("")
    : empty("No recent operations.");
  const errors = data.errors || [];
  $("dashboard-errors").innerHTML = errors.length
    ? errors.map((item) => miniItem(item, "reported by the backend")).join("")
    : empty("No backend errors or warnings.");
  const limitations = data.limitations || [];
  $("limitations").innerHTML = limitations.length
    ? limitations.map((item) => miniItem(item, "known limitation")).join("")
    : empty("No limitations reported.");
}

async function refreshTasks() {
  const data = await api("/api/tasks");
  state.tasks = data.tasks || [];
  state.taskCounts = data.counts || {};
  renderTasks();
}

function renderTasks() {
  $("task-counts").textContent = Object.entries(state.taskCounts)
    .map(([key, value]) => `${key}: ${value}`)
    .join(" · ");
  $("task-list").innerHTML = state.tasks.length
    ? state.tasks.map(taskCard).join("")
    : empty("No tasks in this server session.");
}

function taskCard(task) {
  const result = task.result || {};
  const nextStep = result.next_step || "";
  const run = result.run || {};
  const build = result.build || {};
  const extras = [];
  if (task.error) extras.push(`<div class="task-meta">Error: ${esc(task.error)}</div>`);
  if ((task.warnings || []).length) extras.push(`<div class="task-meta">Warnings: ${esc(task.warnings.join(" · "))}</div>`);
  if (nextStep) extras.push(`<div class="task-meta">${esc(nextStep)}</div>`);
  if (run.status) extras.push(`<div class="task-meta">Improvement run: ${esc(run.status)} · ${esc(run.outcome || "")}</div>`);
  if (build.status) extras.push(`<div class="task-meta">Build: ${esc(build.status)} · ${esc((build.tasks || []).join(", "))}</div>`);
  const actions = [];
  if (task.proposal_id) actions.push(`<button class="ghost" type="button" data-action="proposal" data-id="${esc(task.proposal_id)}">Review proposal</button>`);
  if (task.experiment_id) actions.push(`<button class="ghost" type="button" data-action="experiment" data-id="${esc(task.experiment_id)}">Experiment</button>`);
  if (task.build_report_id) actions.push(`<button class="ghost" type="button" data-action="build-report" data-id="${esc(task.build_report_id)}">Build report</button>`);
  return `<article class="card task-card">
    <div class="task-top">
      <div><p class="eyebrow">${esc(task.kind)}</p><p class="task-goal">${esc(task.goal)}</p></div>
      ${pill(task.status, task.status)}
    </div>
    <div class="task-meta">${esc(task.task_id)} · queued ${esc(fmtDate(task.created_at))}${task.finished_at ? ` · finished ${esc(fmtDate(task.finished_at))}` : ""}</div>
    ${extras.join("")}
    ${actions.length ? `<div class="action-row">${actions.join("")}</div>` : ""}
  </article>`;
}

async function refreshProposals() {
  const data = await api("/api/proposals");
  state.proposals = data.proposals || [];
  renderProposals();
}

function renderProposals() {
  $("proposal-list").innerHTML = state.proposals.length
    ? state.proposals.map((proposal) => {
      const decision = proposal.decision;
      return `<article class="card proposal-card">
        <div class="proposal-top">
          <div><p class="eyebrow">Proposal</p><p class="task-goal">${esc(proposal.summary || "No summary")}</p></div>
          ${pill(decision ? decision.decision : (proposal.reviewed ? "reviewed" : "needs review"), decision ? decision.decision : (proposal.reviewed ? "completed" : "awaiting_approval"))}
        </div>
        <div class="proposal-meta">${esc(proposal.proposal_id)} · plan ${esc(proposal.plan_id)} · ${esc(fmtDate(proposal.created_at))}</div>
        <div class="proposal-meta">Files: ${esc((proposal.changed_files || []).join(", ") || "none")}</div>
        ${(proposal.warnings || []).length ? `<div class="proposal-meta">Warnings: ${esc(proposal.warnings.join(" · "))}</div>` : ""}
        <div class="action-row"><button type="button" data-action="proposal" data-id="${esc(proposal.proposal_id)}">Inspect diff</button></div>
      </article>`;
    }).join("")
    : empty("No Phase 7 proposals found.");
}

async function openProposal(proposalId) {
  const data = await api(`/api/proposals/${encodeURIComponent(proposalId)}`);
  const proposal = data.proposal || {};
  const plan = data.plan || {};
  const decision = data.decision;
  const changes = proposal.changes || [];
  const warnings = [...(proposal.warnings || []), ...(proposal.review_warnings || []), ...(data.warnings || [])];
  const validation = plan.verification_requirements || [];
  const changeHtml = changes.map((change) => `<div class="diff-block">
    <h4>${esc(change.path)}${change.create ? " (new file)" : ""}</h4>
    <div class="proposal-meta">${esc(change.rationale || "No rationale provided")}</div>
    <pre>${esc(change.diff || change.content || "No diff available")}</pre>
  </div>`).join("");
  const reviewed = proposal.reviewed === true;
  const actionHtml = decision
    ? `<p class="fine-print">Decision recorded: ${esc(decision.decision)} at ${esc(fmtDate(decision.decided_at))}.</p>`
    : `<div class="action-row">
        <button class="primary" type="button" data-action="approve" data-id="${esc(proposal.proposal_id)}" ${reviewed ? "" : "disabled"}>Approve and apply</button>
        <button class="ghost danger" type="button" data-action="reject" data-id="${esc(proposal.proposal_id)}">Reject</button>
      </div>
      <p class="fine-print">${reviewed ? "Approval writes source files using the Phase 7 transactional editor. It is never automatic." : "This proposal must be reviewed before it can be approved. Rejection is still available."}</p>`;
  $("proposal-detail").innerHTML = `<div class="card-heading"><h3>${esc(proposal.proposal_id)}</h3>${pill(decision ? decision.decision : (proposal.reviewed ? "reviewed" : "unreviewed"), decision ? decision.decision : (proposal.reviewed ? "completed" : "awaiting_approval"))}</div>
    <div class="kv">${kv([
      ["Plan", proposal.plan_id],
      ["Summary", proposal.summary],
      ["Reviewed", proposal.reviewed ? "yes" : "no"],
      ["Created", fmtDate(proposal.created_at)],
    ])}</div>
    ${plan.goal ? `<h3>Plan goal</h3><p>${esc(plan.goal)}</p>` : ""}
    ${validation.length ? `<h3>Validation requirements</h3>${validation.map((item) => miniItem(item, "Phase 7 requirement")).join("")}` : ""}
    ${warnings.length ? `<h3>Warnings</h3>${warnings.map((item) => miniItem(item, "review warning")).join("")}` : ""}
    <h3>Unified diff</h3>
    ${changeHtml || empty("This proposal has no file changes.")}
    ${actionHtml}`;
  $("proposal-detail").classList.remove("hidden");
  $("proposal-detail").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function decideProposal(proposalId, approve) {
  const verb = approve ? "approve and apply" : "reject";
  if (!window.confirm(`Are you sure you want to ${verb} ${proposalId}?`)) return;
  if (approve) {
    await api(`/api/proposals/${encodeURIComponent(proposalId)}/approve`, {
      method: "POST",
      body: { approve: true, note: "Approved from the mobile control interface." },
      csrf: true,
    });
    toast("Proposal approved and applied.", "ok");
  } else {
    await api(`/api/proposals/${encodeURIComponent(proposalId)}/reject`, {
      method: "POST",
      body: { note: "Rejected from the mobile control interface." },
      csrf: true,
    });
    toast("Proposal rejected; no source was changed.", "ok");
  }
  $("proposal-detail").classList.add("hidden");
  await Promise.all([refreshProposals(), refreshDashboard(), refreshTasks()]);
}

async function refreshScreenshots() {
  const data = await api("/api/screenshots");
  state.screenshots = data.screenshots || [];
  $("screenshot-count").textContent = `${state.screenshots.length} captured`;
  $("screenshot-grid").innerHTML = state.screenshots.length
    ? state.screenshots.map((shot) => `<button class="screenshot-card" type="button" data-shot-id="${esc(shot.screenshot_id)}">
        <img src="${esc(shot.image_url)}" alt="Minecraft screenshot from ${esc(shot.run_id)}" loading="lazy">
        <span class="shot-meta"><strong>${esc(shot.run_id)}</strong><span>${esc(fmtDate(shot.captured_at))}</span><span>${esc(shot.width)}×${esc(shot.height)} · ${esc(shot.side)}</span></span>
      </button>`).join("")
    : empty("No validated runtime screenshots are available.");
}

async function openScreenshot(screenshotId) {
  const data = await api(`/api/screenshots/${encodeURIComponent(screenshotId)}`);
  const shot = data.screenshot || {};
  const vision = data.vision;
  const experiments = data.experiments || [];
  const html = `<img src="${esc(shot.image_url)}" alt="Minecraft screenshot from ${esc(shot.run_id)}">
    <div class="kv">${kv([
      ["Screenshot", shot.screenshot_id],
      ["Runtime", shot.run_id],
      ["Captured", fmtDate(shot.captured_at)],
      ["Dimensions", `${shot.width}×${shot.height}`],
      ["Source", shot.source],
      ["Loader", `${shot.loader} ${shot.loader_version}`],
      ["Minecraft", shot.minecraft_version],
      ["SHA-256", shot.sha256],
    ])}</div>
    ${experiments.length ? `<h3>Experiments</h3>${experiments.map((id) => miniItem(id, "associated runtime experiment")).join("")}` : ""}
    ${visionHtml(vision)}`;
  openModal("Screenshot evidence", html);
}

function visionHtml(vision) {
  if (!vision) return `<h3>Vision analysis</h3>${empty("No Phase 5 vision report is attached to this runtime.")}`;
  const analysis = vision.analysis || {};
  const observations = analysis.observations || [];
  const guesses = analysis.guesses || [];
  const problems = analysis.problems || [];
  const suggestions = analysis.suggestions || [];
  const comparison = vision.comparison;
  return `<h3>Vision analysis</h3>
    <div class="kv">${kv([
      ["Status", vision.status],
      ["Provider", vision.provider],
      ["Model", vision.model],
      ["Created", fmtDate(vision.created_at)],
    ])}</div>
    ${analysis.summary ? `<p>${esc(analysis.summary)}</p>` : ""}
    ${observations.length ? `<h3>Observed</h3>${observations.map((item) => miniItem(item.statement, `${item.category || "visual"} · confidence ${item.confidence ?? "unknown"}`)).join("")}` : ""}
    ${guesses.length ? `<h3>Guesses</h3>${guesses.map((item) => miniItem(item.statement, "model estimate, not measured")).join("")}` : ""}
    ${problems.length ? `<h3>Problems</h3>${problems.map((item) => miniItem(item.statement, `${item.severity || "unknown"} severity`)).join("")}` : ""}
    ${suggestions.length ? `<h3>Suggestions</h3>${suggestions.map((item) => miniItem(item, "vision suggestion")).join("")}` : ""}
    ${comparison ? `<h3>Comparison</h3><div class="kv">${kv([
      ["Dimensions match", comparison.dimensions_match ? "yes" : "no"],
      ["Exact bytes match", comparison.exact_bytes_match ? "yes" : "no"],
      ["Estimated similarity", comparison.estimated_similarity ?? "not reported"],
      ["Measurement", comparison.measured ? "measured" : "model estimate"],
    ])}</div>` : ""}
    ${(vision.warnings || []).length ? `<h3>Warnings</h3>${vision.warnings.map((item) => miniItem(item, "vision warning")).join("")}` : ""}`;
}

async function refreshExperiments() {
  const data = await api("/api/experiments");
  state.experiments = data.experiments || [];
  renderExperiments();
}

function renderExperiments() {
  $("experiment-list").innerHTML = state.experiments.length
    ? state.experiments.map((record) => `<article class="card experiment-card">
        <div class="experiment-top">
          <div><p class="eyebrow">Experiment</p><p class="task-goal">${esc(record.goal)}</p></div>
          ${pill(record.verification || record.outcome || "unverified", record.verification || record.outcome)}
        </div>
        <div class="experiment-meta">${esc(record.experiment_id)} · ${esc(fmtDate(record.updated_at))} · ${esc(record.outcome || "no outcome")}</div>
        <div class="experiment-meta">Files: ${esc((record.files_changed || []).join(", ") || "none")}</div>
        <div class="action-row"><button type="button" data-action="experiment" data-id="${esc(record.experiment_id)}">Open record</button></div>
      </article>`).join("")
    : empty("No Phase 7 experiments recorded yet.");
}

async function openExperiment(experimentId) {
  const data = await api(`/api/experiments/${encodeURIComponent(experimentId)}`);
  const record = data.experiment || {};
  const buildResults = record.build_results || [];
  const visual = record.screenshot_evaluation;
  const problems = record.problems || [];
  const successes = record.successful_approaches || [];
  const failures = record.unsuccessful_approaches || [];
  const html = `<div class="kv">${kv([
    ["Goal", record.goal],
    ["Status", record.status],
    ["Outcome", record.outcome],
    ["Verification", record.verification],
    ["Loader", `${record.loader} ${record.loader_version}`],
    ["Minecraft", record.minecraft_version],
    ["Files changed", (record.files_changed || []).join(", ") || "none"],
    ["Backups", (record.backups || []).join(", ") || "none"],
  ])}</div>
  ${buildResults.length ? `<h3>Build results</h3>${buildResults.map((item) => miniItem(`${item.status || "unknown"} · exit ${item.returncode ?? "?"}`, `success=${item.success ?? false}`)).join("")}` : ""}
  ${visual ? `<h3>Screenshot evaluation</h3><pre>${esc(JSON.stringify(visual, null, 2))}</pre>` : ""}
  ${problems.length ? `<h3>Problems</h3>${problems.map((item) => miniItem(item, "recorded problem")).join("")}` : ""}
  ${successes.length ? `<h3>Successful approaches</h3>${successes.map((item) => miniItem(item, "lesson")).join("")}` : ""}
  ${failures.length ? `<h3>Unsuccessful approaches</h3>${failures.map((item) => miniItem(item, "lesson")).join("")}` : ""}
  ${(record.warnings || []).length ? `<h3>Warnings</h3>${record.warnings.map((item) => miniItem(item, "warning")).join("")}` : ""}`;
  openModal("Experiment record", html);
}

async function openBuildReports() {
  const data = await api("/api/build/reports");
  const reports = data.reports || [];
  const html = reports.length
    ? reports.map((report) => `<article class="card"><div class="card-heading"><h3>${esc(report.run_id)}</h3>${pill(report.status, report.status)}</div><div class="kv">${kv([
      ["Tasks", (report.tasks || []).join(", ")],
      ["Gradle confirmed", report.gradle_confirmed ? "yes" : "no"],
      ["Duration", `${Number(report.duration_seconds || 0).toFixed(1)}s`],
    ])}</div><div class="action-row"><button type="button" data-action="build-report" data-id="${esc(report.run_id)}">Open report</button></div></article>`).join("")
    : empty("No build reports found.");
  openModal("Build reports", html);
}

async function openBuildReport(reportId) {
  const data = await api(`/api/build/reports/${encodeURIComponent(reportId)}`);
  const report = data.report || {};
  const logs = data.logs || {};
  const html = `<div class="kv">${kv([
    ["Status", report.status],
    ["Gradle confirmed", report.gradle_confirmed ? "yes" : "no"],
    ["Exit code", report.returncode],
    ["Tasks", (report.tasks || []).join(", ")],
  ])}</div>
  ${(report.diagnostics || []).length ? `<h3>Diagnostics</h3>${report.diagnostics.map((item) => miniItem(item.message, `${item.severity || "error"} · ${item.file || "unknown"}`)).join("")}` : ""}
  ${logs.stdout_tail ? `<h3>stdout tail</h3><pre>${esc(logs.stdout_tail)}</pre>` : ""}
  ${logs.stderr_tail ? `<h3>stderr tail</h3><pre>${esc(logs.stderr_tail)}</pre>` : ""}`;
  openModal("Build report", html);
}

async function openRuntimeRuns() {
  const data = await api("/api/runtime/runs");
  const runs = data.runs || [];
  const html = runs.length
    ? runs.map((run) => `<article class="card"><div class="card-heading"><h3>${esc(run.run_id)}</h3>${pill(run.state, run.state)}</div><div class="kv">${kv([
      ["Side", run.side],
      ["Backend", run.backend],
      ["Launch recorded", run.launch_recorded ? "yes" : "no"],
      ["Capture", run.capture_status],
    ])}</div><div class="action-row"><button type="button" data-action="runtime-run" data-id="${esc(run.run_id)}">Open run</button></div></article>`).join("")
    : empty("No runtime runs found.");
  openModal("Runtime runs", html);
}

async function openRuntimeRun(runId) {
  const data = await api(`/api/runtime/runs/${encodeURIComponent(runId)}`);
  const run = data.run || {};
  const evidence = data.evidence;
  const html = `<div class="kv">${kv([
    ["Run", run.run_id],
    ["State", run.state],
    ["Side", run.side],
    ["Backend", run.backend],
    ["Launch recorded", run.launch_recorded ? "yes" : "no"],
    ["Capture", run.capture_status],
    ["Screenshots", (run.screenshots || []).length],
  ])}</div>
  ${evidence ? `<h3>Evidence</h3><div class="kv">${kv([
    ["Minecraft started", evidence.minecraft_started ? "yes" : "not verified"],
    ["World status", evidence.world?.status || "unknown"],
    ["Logs", (evidence.logs || []).length],
    ["Crash reports", (evidence.crash_reports || []).length],
    ["Loaded mods", (evidence.loaded_mods || []).length],
  ])}</div>` : ""}
  ${visionHtml(data.vision)}`;
  openModal("Runtime run", html);
}

function openModal(title, html) {
  $("modal-title").textContent = title;
  $("modal-body").innerHTML = html;
  $("modal").classList.remove("hidden");
  document.body.classList.add("modal-open");
}

function closeModal() {
  $("modal").classList.add("hidden");
  $("modal-body").innerHTML = "";
  document.body.classList.remove("modal-open");
}

async function handleAction(action, id) {
  if (action === "proposal") return openProposal(id);
  if (action === "approve") return decideProposal(id, true);
  if (action === "reject") return decideProposal(id, false);
  if (action === "experiment") return openExperiment(id);
  if (action === "build-report") return openBuildReport(id);
  if (action === "runtime-run") return openRuntimeRun(id);
  if (action === "build-reports") return openBuildReports();
  if (action === "runtime-runs") return openRuntimeRuns();
  return undefined;
}

function bindEvents() {
  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.submitter || event.target.querySelector("button[type=submit]");
    button.disabled = true;
    $("login-error").textContent = "";
    try {
      const data = await api("/api/auth/login", {
        method: "POST",
        body: { token: $("login-token").value },
      });
      state.csrf = data.csrf_token;
      showApp();
      refreshAll().catch(showError);
    } catch (error) {
      $("login-error").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });

  $("logout").addEventListener("click", async () => {
    try {
      await api("/api/auth/logout", { method: "POST", body: {}, csrf: true });
    } catch (_error) {
      // The local session may already be gone; locking the UI is still correct.
    }
    showLogin();
  });

  $("refresh-all").addEventListener("click", () => {
    refreshAll().then(() => toast("Dashboard refreshed.", "ok")).catch(showError);
  });

  document.querySelectorAll(".nav-button").forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.view));
  });

  $("task-kind").addEventListener("change", () => {
    const isBuild = $("task-kind").value === "build";
    $("build-approval-row").classList.toggle("hidden", !isBuild);
    if (!isBuild) $("task-approve").checked = false;
    $("task-hint").textContent = isBuild
      ? "Build tasks run only the allowlisted Gradle build task and require the approval checkbox."
      : "Improve tasks stop at a reviewed proposal. Source is never changed until you approve that proposal.";
  });

  $("task-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const kind = $("task-kind").value;
    const goal = $("task-goal").value.trim();
    const approve = $("task-approve").checked;
    const button = event.submitter || event.target.querySelector("button[type=submit]");
    button.disabled = true;
    $("task-message").textContent = "";
    try {
      const data = await api("/api/tasks", {
        method: "POST",
        body: { kind, goal, approve },
        csrf: true,
      });
      $("task-message").textContent = `Queued ${data.task?.task_id || "task"}.`;
      toast("Task queued.", "ok");
      $("task-goal").value = "";
      $("task-approve").checked = false;
      await Promise.all([refreshTasks(), refreshDashboard()]);
    } catch (error) {
      $("task-message").textContent = error.message;
      showError(error);
    } finally {
      button.disabled = false;
    }
  });

  document.addEventListener("click", async (event) => {
    const shot = event.target.closest("[data-shot-id]");
    if (shot) {
      openScreenshot(shot.dataset.shotId).catch(showError);
      return;
    }
    const button = event.target.closest("[data-action]");
    if (!button) return;
    try {
      await handleAction(button.dataset.action, button.dataset.id);
    } catch (error) {
      showError(error);
    }
  });

  $("modal-close").addEventListener("click", closeModal);
  document.querySelectorAll("[data-close-modal]").forEach((node) => {
    node.addEventListener("click", closeModal);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeModal();
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !$("app").classList.contains("hidden")) {
      refreshDashboard().catch(() => {});
      refreshTasks().catch(() => {});
    }
  });
}

async function boot() {
  bindEvents();
  try {
    const session = await api("/api/auth/session");
    state.csrf = session.csrf_token;
    showApp();
    refreshAll().catch(showError);
  } catch (_error) {
    showLogin();
  }
}

boot();
