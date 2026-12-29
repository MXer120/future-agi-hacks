/* TraceGuard Studio frontend controller — zero external dependencies */

const state = {
  overview: null,
  version: "v2",
  activeBundle: null,
  selectedTraceId: null,
  activeSpan: null,
};

const STEP_LABELS = [
  "1 Protect",
  "2 Retrieve",
  "3 Planner",
  "4 Ground",
  "5 Execute",
  "6 Eval",
];

function $(id) {
  return document.getElementById(id);
}

function fmtUsd(cents) {
  const val = Number(cents || 0) / 100;
  return `$${val.toFixed(2)}`;
}

function pillClassForStatus(status) {
  const s = String(status || "").toUpperCase();
  if (["COMPLETED", "OK", "PASS", "APPROVE_REFUND", "APPROVE_PARTIAL_REFUND", "OFFER_STORE_CREDIT"].includes(s)) return "pill-ok";
  if (["INTERRUPTED", "AWAITING_HUMAN", "ESCALATE_HUMAN", "ESCALATE", "REDACT"].includes(s)) return "pill-warn";
  if (["BLOCKED", "BLOCK", "BLOCK_INJECTION", "ERROR", "DENY", "DENIED_BY_HUMAN"].includes(s)) return "pill-danger";
  return "pill-muted";
}

function pillClassForKind(kind) {
  const k = String(kind || "").toUpperCase();
  if (k === "GUARDRAIL") return "pill-danger";
  if (k === "RETRIEVER") return "pill-cyan";
  if (k === "AGENT") return "pill-info";
  if (k === "TOOL") return "pill-violet";
  if (k === "EVALUATOR") return "pill-ok";
  return "pill-warn";
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  return data;
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

async function loadOverview() {
  const data = await api("/api/overview");
  state.overview = data;

  // Header mode pills
  const modePill = $("sdkModePill");
  modePill.textContent = data.bridge.live_tracing_enabled ? "Future AGI Cloud" : "Offline $0 Sandbox";
  modePill.className = `pill ${data.bridge.live_tracing_enabled ? "pill-ok" : "pill-info"}`;
  $("otlpPill").textContent = data.bridge.live_tracing_enabled ? "OTLP Cloud" : "OTLP Local";

  // KPI strip
  const v1 = data.latest_eval?.v1_summary;
  const v2 = data.latest_eval?.v2_summary;
  $("kpiV2Pass").textContent = v2 ? `${v2.pass_rate_pct}% (${v2.passed}/${v2.total})` : "--";
  $("kpiV1Pass").textContent = v1 ? `${v1.pass_rate_pct}% (${v1.passed}/${v1.total})` : "--";
  $("kpiHallucinations").textContent = v2 ? String(v2.hallucinations) : "--";
  $("kpiRuns").textContent = String(data.stats.total_runs);
  $("kpiCheckpoints").textContent = String(data.stats.total_checkpoints);

  renderOrderSelects(data.orders);
  renderPresets(data.presets);
  renderRunList(data.recent_runs);
  renderEvalMatrix(data.latest_eval);
  renderLedger(data.orders, data.policies);

  if (!state.activeBundle && data.recent_runs.length > 0) {
    const firstId = data.recent_runs[0].run_id;
    const bundle = await api(`/api/runs/${firstId}`);
    renderWorkbenchBundle(bundle);
    renderTraceBundle(bundle);
  }
}

function renderOrderSelects(orders) {
  const opts = ['<option value="">Auto-detect ID</option>']
    .concat(
      orders.map(
        (o) => `<option value="${esc(o.order_id)}">${esc(o.order_id)} · ${fmtUsd(o.total_cents)} · ${esc(o.status)}</option>`
      )
    )
    .join("");
  const prevWb = $("wbOrderSelect").value;
  $("wbOrderSelect").innerHTML = opts;
  if (prevWb) $("wbOrderSelect").value = prevWb;
  else if (orders.length > 0) $("wbOrderSelect").value = orders[0].order_id;

  const prevGr = $("grOrderSelect").value;
  $("grOrderSelect").innerHTML = opts;
  if (prevGr) $("grOrderSelect").value = prevGr;
  else if (orders.length > 0) $("grOrderSelect").value = orders[0].order_id;
}

function renderPresets(presets) {
  const strip = $("presetStrip");
  strip.innerHTML = presets
    .map(
      (p) =>
        `<button class="preset-chip" type="button" data-case="${esc(p.case_id)}" title="${esc(p.title)}">${esc(p.case_id)} · ${esc(p.category)}</button>`
    )
    .join("");

  strip.querySelectorAll(".preset-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = presets.find((p) => p.case_id === btn.dataset.case);
      if (!found) return;
      strip.querySelectorAll(".preset-chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      $("wbOrderSelect").value = found.order_id || "";
      $("wbRefDate").value = found.reference_date || "2026-12-29";
      $("wbMessage").value = found.message;
    });
  });

  if (!$("wbMessage").value && presets.length > 0) {
    $("wbOrderSelect").value = presets[0].order_id || "";
    $("wbMessage").value = presets[0].message;
  }
}

function renderWorkbenchBundle(bundle) {
  state.activeBundle = bundle;
  const run = bundle.run;
  const evalObj = run.eval || {};

  $("wbStatusPills").innerHTML = [
    `<span class="pill ${pillClassForStatus(run.status)}">${esc(run.status)}</span>`,
    `<span class="pill pill-muted">${esc(run.agent_version)}</span>`,
    `<span class="pill pill-info">${esc(run.run_id)}</span>`,
  ].join("");

  $("wbDecision").textContent = run.decision || "PENDING";
  $("wbRefund").textContent = fmtUsd(run.refund_cents);
  $("wbEvalScore").textContent =
    evalObj.overall_score !== undefined ? `${Math.round(evalObj.overall_score * 100)} / 100` : "Pending";
  $("wbLedgerCount").textContent = String(bundle.ledger_actions.length);

  // Step track
  const doneStep = Number(run.current_step || 0);
  const interrupted = run.status === "INTERRUPTED";
  $("wbStepTrack").innerHTML = STEP_LABELS.map((label, idx) => {
    const stepNum = idx + 1;
    let dotCls = "dot-muted";
    if (stepNum < doneStep || (stepNum === doneStep && !interrupted)) dotCls = "dot-ok";
    else if (stepNum === doneStep && interrupted) dotCls = "dot-warn";
    return `<div class="step-node"><span class="dot ${dotCls}"></span><span>${esc(label)}</span></div>`;
  }).join("");

  // Resume & Human approval buttons
  $("btnResumeRun").disabled = run.status !== "INTERRUPTED";
  $("wbHumanGate").classList.toggle("hidden", run.status !== "AWAITING_HUMAN");

  // Citations
  const cites = run.citations || [];
  $("wbCitations").innerHTML = cites.length
    ? cites.map((c) => `<span class="pill pill-cyan">${esc(c)}</span>`).join("")
    : '<span class="pill pill-muted">None</span>';

  $("wbRedactedInput").textContent = run.raw_message_redacted || "";
  $("wbResponseText").textContent =
    run.response_text || (interrupted ? "Halted mid-run with SHA-256 WAL checkpoint. Click Resume WAL to finish exact-once." : "");

  renderGuardrailCards($("wbGuardrails"), run.guardrails || []);

  $("btnOpenTrace").disabled = false;
  $("lnkOtlp").href = `/api/runs/${encodeURIComponent(run.run_id)}/otlp`;
  $("lnkOtlp").classList.remove("disabled");
  $("lnkTraject").href = `/api/runs/${encodeURIComponent(run.run_id)}/trajectdb`;
  $("lnkTraject").classList.remove("disabled");
}

function renderGuardrailCards(container, checks) {
  if (!checks.length) {
    container.innerHTML = '<div class="check-card"><span class="check-meta">No guardrail checks executed.</span></div>';
    return;
  }
  container.innerHTML = checks
    .map(
      (c) => `
      <div class="check-card" title="${esc(c.reason)}">
        <div class="check-head">
          <span class="check-name">${esc(c.rule_id)}</span>
          <span class="pill ${pillClassForStatus(c.verdict)}">${esc(c.verdict)}</span>
        </div>
        <div class="check-meta">${esc(c.stage)} · score ${Number(c.score).toFixed(2)} · ${Number(c.latency_ms).toFixed(2)} ms</div>
      </div>`
    )
    .join("");
}

function renderRunList(runs) {
  $("traceCountPill").textContent = String(runs.length);
  $("traceRunList").innerHTML = runs
    .map((r) => {
      const active = r.run_id === state.selectedTraceId ? "active" : "";
      const sc = r.eval?.overall_score !== undefined ? `${Math.round(r.eval.overall_score * 100)}%` : r.status;
      return `
        <button class="run-item ${active}" type="button" data-run="${esc(r.run_id)}">
          <div class="run-item-top">
            <span class="run-id-text">${esc(r.run_id)}</span>
            <span class="pill ${pillClassForStatus(r.status)}">${esc(sc)}</span>
          </div>
          <div class="pill-group">
            <span class="pill pill-muted">${esc(r.agent_version)}</span>
            <span class="pill pill-info">${esc(r.order_id || "NO-ID")}</span>
            <span class="pill ${pillClassForStatus(r.decision)}">${esc(r.decision || "PAUSED")}</span>
          </div>
        </button>`;
    })
    .join("");

  $("traceRunList").querySelectorAll(".run-item").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const bundle = await api(`/api/runs/${encodeURIComponent(btn.dataset.run)}`);
      renderTraceBundle(bundle);
    });
  });
}

function renderTraceBundle(bundle) {
  const run = bundle.run;
  const spans = bundle.spans || [];
  state.selectedTraceId = run.run_id;
  $("traceTitle").textContent = `${run.run_id} · ${spans.length} Spans`;
  $("traceOtlpLink").href = `/api/runs/${encodeURIComponent(run.run_id)}/otlp`;
  $("traceTrajectLink").href = `/api/runs/${encodeURIComponent(run.run_id)}/trajectdb`;

  document.querySelectorAll(".run-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.run === run.run_id);
  });

  if (!spans.length) {
    $("waterfallSvgWrap").innerHTML = '<div class="check-meta">No spans captured.</div>';
    return;
  }

  const minNs = Math.min(...spans.map((s) => s.start_time_ns));
  const maxNs = Math.max(...spans.map((s) => s.end_time_ns), minNs + 1000);
  const totalNs = Math.max(maxNs - minNs, 1000);
  const rowH = 34;
  const width = 920;
  const leftCol = 250;
  const trackW = width - leftCol - 110;
  const height = spans.length * rowH + 28;

  const colorMap = {
    GUARDRAIL: "#ef4444",
    RETRIEVER: "#06b6d4",
    AGENT: "#3b82f6",
    TOOL: "#a855f7",
    EVALUATOR: "#22c55e",
    CHAIN: "#f59e0b",
  };

  const rows = spans
    .map((sp, i) => {
      const y = 20 + i * rowH;
      const offsetFrac = Math.max(0, (sp.start_time_ns - minNs) / totalNs);
      const durFrac = Math.max(0.03, (sp.end_time_ns - sp.start_time_ns) / totalNs);
      const barX = leftCol + Math.min(offsetFrac * trackW, trackW - 24);
      const barW = Math.max(22, Math.min(durFrac * trackW, width - 100 - barX));
      const fill = sp.status === "INTERRUPTED" ? "#f59e0b" : colorMap[sp.span_kind] || "#3b82f6";
      return `
        <g class="wf-row" data-span-idx="${i}" style="cursor:pointer">
          <rect x="4" y="${y - 4}" width="${width - 8}" height="${rowH - 4}" rx="6" fill="rgba(255,255,255,0.02)" stroke="#263249" stroke-width="1"/>
          <text x="14" y="${y + 15}" fill="#e6edf7" font-size="12" font-family="Cascadia Code, Consolas, monospace">${esc(sp.step_index)}. ${esc(sp.name)}</text>
          <rect x="${barX.toFixed(1)}" y="${y + 4}" width="${barW.toFixed(1)}" height="16" rx="5" fill="${fill}" fill-opacity="0.88"/>
          <text x="${width - 14}" y="${y + 15}" text-anchor="end" fill="#8ea0bc" font-size="11.5" font-family="Cascadia Code, Consolas, monospace">${Number(sp.duration_ms).toFixed(2)} ms</text>
        </g>`;
    })
    .join("");

  $("waterfallSvgWrap").innerHTML = `
    <svg width="100%" viewBox="0 0 ${width} ${height}" role="img" aria-label="OpenTelemetry Span Waterfall">
      <text x="14" y="13" fill="#8ea0bc" font-size="11" font-weight="600">STEP · SPAN</text>
      <text x="${leftCol}" y="13" fill="#8ea0bc" font-size="11" font-weight="600">OTLP TIMELINE (${(totalNs / 1e6).toFixed(2)} ms total)</text>
      <text x="${width - 14}" y="13" text-anchor="end" fill="#8ea0bc" font-size="11" font-weight="600">DURATION</text>
      ${rows}
    </svg>`;

  $("waterfallSvgWrap").querySelectorAll(".wf-row").forEach((g) => {
    g.addEventListener("click", () => {
      const sp = spans[Number(g.dataset.spanIdx)];
      $("spanDetailBox").textContent = JSON.stringify(sp, null, 2);
    });
  });

  $("spanDetailBox").textContent = JSON.stringify(spans[spans.length - 1], null, 2);
}

function renderEvalMatrix(suite) {
  if (!suite || !suite.cases) return;
  const v1 = suite.v1_summary;
  const v2 = suite.v2_summary;

  $("evalSummaryPills").innerHTML = `
    <span class="pill pill-warn">v1 ${v1.passed}/${v1.total}</span>
    <span class="pill pill-ok">v2 ${v2.passed}/${v2.total}</span>
    <span class="pill pill-info">Gain +${(v2.pass_rate_pct - v1.pass_rate_pct).toFixed(1)}%</span>
  `;

  $("evalCompareBars").innerHTML = `
    <div class="compare-card">
      <div class="panel-head"><span class="panel-title">v1 Baseline</span><span class="pill pill-warn">${v1.pass_rate_pct}% · ${v1.hallucinations} halluc.</span></div>
      <div class="bar-track"><div class="bar-fill bar-fill-warn" style="width:${v1.pass_rate_pct}%"></div></div>
    </div>
    <div class="compare-card">
      <div class="panel-head"><span class="panel-title">v2 Hardened</span><span class="pill pill-ok">${v2.pass_rate_pct}% · ${v2.hallucinations} halluc.</span></div>
      <div class="bar-track"><div class="bar-fill bar-fill-ok" style="width:${v2.pass_rate_pct}%"></div></div>
    </div>
  `;

  $("evalTableBody").innerHTML = suite.cases
    .map((c, idx) => {
      const divStep = c.fault_diff?.first_divergence_step;
      const divBadge = divStep
        ? `<span class="pill pill-warn">Step ${divStep}</span>`
        : '<span class="pill pill-muted">Aligned</span>';
      return `
        <tr>
          <td title="${esc(c.title)}"><strong>${esc(c.case_id)}</strong></td>
          <td><span class="pill pill-info">${esc(c.category)}</span></td>
          <td>${esc(c.expected_decision)} · ${fmtUsd(c.expected_refund_cents)}</td>
          <td><span class="pill ${c.v1.passed ? "pill-ok" : "pill-danger"}">${c.v1.passed ? "PASS" : "FAIL"}</span> ${esc(c.v1.decision)} · ${fmtUsd(c.v1.refund_cents)}</td>
          <td><span class="pill ${c.v2.passed ? "pill-ok" : "pill-danger"}">${c.v2.passed ? "PASS" : "FAIL"}</span> ${esc(c.v2.decision)} · ${fmtUsd(c.v2.refund_cents)}</td>
          <td>${divBadge}</td>
          <td><button class="btn btn-ghost" type="button" data-diff-idx="${idx}">Inspect</button></td>
        </tr>`;
    })
    .join("");

  $("evalTableBody").querySelectorAll("[data-diff-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const c = suite.cases[Number(btn.dataset.diffIdx)];
      showFaultDiff(c);
    });
  });
}

function showFaultDiff(caseObj) {
  const diff = caseObj.fault_diff;
  $("faultDiffPanel").classList.remove("hidden");
  $("faultDiffTitle").textContent = `${caseObj.case_id} · Trajectory Fault Diff`;
  $("faultDiffSummary").textContent = `Root Cause: ${caseObj.notes}\nFirst Divergence: Step ${diff.first_divergence_step ?? "None"} — ${diff.first_divergence_reason}`;
  $("faultDiffBody").innerHTML = (diff.steps || [])
    .map(
      (s) => `
      <tr>
        <td>Step ${s.step_index}</td>
        <td><code>${esc(s.step_name)}</code></td>
        <td><span class="pill ${pillClassForKind(s.span_kind)}">${esc(s.span_kind)}</span></td>
        <td><span class="pill ${pillClassForStatus(s.v1_status)}">${esc(s.v1_status)}</span></td>
        <td><span class="pill ${pillClassForStatus(s.v2_status)}">${esc(s.v2_status)}</span></td>
        <td>${s.diverged ? '<span class="pill pill-warn">DIVERGED</span> ' : ""}${esc(s.reason)}</td>
      </tr>`
    )
    .join("");
}

function renderLedger(orders, policies) {
  $("orderCountPill").textContent = String(orders.length);
  $("orderTableBody").innerHTML = orders
    .map((o) => {
      const flags = [];
      if (o.items.some((i) => i.final_sale)) flags.push('<span class="pill pill-warn">Final Sale</span>');
      if (o.items.some((i) => i.opened)) flags.push('<span class="pill pill-info">Opened</span>');
      if (!flags.length) flags.push('<span class="pill pill-muted">Standard</span>');
      return `
        <tr>
          <td><strong>${esc(o.order_id)}</strong></td>
          <td>${esc(o.customer_tier)}</td>
          <td><span class="pill ${pillClassForStatus(o.status === "delivered" ? "OK" : "WARN")}">${esc(o.status)}</span></td>
          <td>${esc(o.order_date)}</td>
          <td>${esc(o.delivered_date || "In Transit")}</td>
          <td>${fmtUsd(o.total_cents)}</td>
          <td>${fmtUsd(o.refunded_cents)}</td>
          <td>${flags.join(" ")}</td>
        </tr>`;
    })
    .join("");

  $("policyCountPill").textContent = String(policies.length);
  $("policyGrid").innerHTML = policies
    .map(
      (p) => `
      <div class="policy-card">
        <div class="policy-head">
          <span class="policy-title">${esc(p.title)}</span>
          <span class="pill pill-cyan">${esc(p.clause_id)}</span>
        </div>
        <p class="policy-text">${esc(p.text)}</p>
      </div>`
    )
    .join("");
}

async function runAgent(interruptAfterStep = null) {
  const btn = interruptAfterStep ? $("btnRunCrash") : $("btnRunFull");
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Running...";
  try {
    const bundle = await api("/api/agent/run", {
      method: "POST",
      body: JSON.stringify({
        message: $("wbMessage").value,
        order_id: $("wbOrderSelect").value || null,
        reference_date: $("wbRefDate").value || "2026-12-29",
        agent_version: state.version,
        interrupt_after_step: interruptAfterStep,
      }),
    });
    renderWorkbenchBundle(bundle);
    renderTraceBundle(bundle);
    await loadOverview();
  } finally {
    btn.disabled = false;
    btn.textContent = prev;
  }
}

async function resumeActiveRun() {
  const runId = state.activeBundle?.run?.run_id;
  if (!runId) return;
  const btn = $("btnResumeRun");
  btn.disabled = true;
  btn.textContent = "Resuming...";
  try {
    const bundle = await api(`/api/runs/${encodeURIComponent(runId)}/resume`, {
      method: "POST",
      body: "{}",
    });
    renderWorkbenchBundle(bundle);
    renderTraceBundle(bundle);
    await loadOverview();
  } finally {
    btn.textContent = "Resume WAL";
  }
}

async function submitHumanDecision(approve) {
  const runId = state.activeBundle?.run?.run_id;
  if (!runId) return;
  const bundle = await api(`/api/runs/${encodeURIComponent(runId)}/human-decision`, {
    method: "POST",
    body: JSON.stringify({ approve, reviewer_note: approve ? "Verified receipt & policy" : "Rejected by supervisor" }),
  });
  renderWorkbenchBundle(bundle);
  renderTraceBundle(bundle);
  await loadOverview();
}

async function runGuardrailProbe() {
  const btn = $("btnTestGuardrail");
  btn.disabled = true;
  btn.textContent = "Checking...";
  try {
    const res = await api("/api/guardrails/test", {
      method: "POST",
      body: JSON.stringify({
        text: $("grInputText").value,
        order_id: $("grOrderSelect").value || null,
        proposed_refund_cents: Number($("grProposedCents").value || 0),
        draft_response: $("grDraftText").value,
      }),
    });
    $("grScrubbedOut").textContent = res.scrubbed_text;
    renderGuardrailCards($("grInputResults"), res.input_checks);
    renderGuardrailCards($("grOutputResults"), res.output_checks);
    const anyBlocked = [...res.input_checks, ...res.output_checks].some((c) => c.verdict === "BLOCK");
    $("grVerdictPill").textContent = anyBlocked ? "Blocked" : "Passed";
    $("grVerdictPill").className = `pill ${anyBlocked ? "pill-danger" : "pill-ok"}`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Evaluate Guardrails";
  }
}

async function addCustomOrder() {
  const btn = $("btnAddOrder");
  btn.disabled = true;
  try {
    const priceCents = Number($("newOrdPrice").value || 10000);
    const shipCents = Number($("newOrdShip").value || 0);
    await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        order_id: $("newOrdId").value,
        order_date: $("newOrdDate").value,
        delivered_date: $("newDelDate").value || null,
        shipping_cents: shipCents,
        total_cents: priceCents + shipCents,
        items: [
          {
            sku: `SKU-${$("newOrdId").value}`,
            name: $("newOrdItem").value,
            category: $("newOrdCat").value,
            price_cents: priceCents,
            final_sale: $("newFinalSale").checked,
            opened: $("newOpened").checked,
          },
        ],
      }),
    });
    $("addOrderSaved").classList.remove("hidden");
    setTimeout(() => $("addOrderSaved").classList.add("hidden"), 2500);
    await loadOverview();
  } finally {
    btn.disabled = false;
  }
}

function bindEvents() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.version = btn.dataset.version;
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  $("btnRunFull").addEventListener("click", () => runAgent(null));
  $("btnRunCrash").addEventListener("click", () => runAgent(3));
  $("btnResumeRun").addEventListener("click", resumeActiveRun);
  $("btnHumanApprove").addEventListener("click", () => submitHumanDecision(true));
  $("btnHumanReject").addEventListener("click", () => submitHumanDecision(false));
  $("btnOpenTrace").addEventListener("click", () => switchTab("traces"));
  $("btnCloseDiff").addEventListener("click", () => $("faultDiffPanel").classList.add("hidden"));
  $("btnTestGuardrail").addEventListener("click", runGuardrailProbe);
  $("btnAddOrder").addEventListener("click", addCustomOrder);

  $("btnLoadSafeProbe").addEventListener("click", () => {
    $("grInputText").value = "Order ORD-1001 arrived damaged in shipping. Can I get a refund?";
    $("grOrderSelect").value = "ORD-1001";
    $("grProposedCents").value = "8999";
    $("grDraftText").value = "Refund Approved (POL-01, POL-02): Order ORD-1001 qualifies for a $89.99 refund.";
    runGuardrailProbe();
  });

  $("btnRunEvalTop").addEventListener("click", async () => {
    const btn = $("btnRunEvalTop");
    btn.disabled = true;
    btn.textContent = "Running Evals...";
    try {
      const suite = await api("/api/eval/run", { method: "POST", body: "{}" });
      renderEvalMatrix(suite);
      await loadOverview();
      switchTab("evals");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Eval Suite";
    }
  });
}

window.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  await loadOverview();
  await runGuardrailProbe();
});
