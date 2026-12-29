import {
  request,
  setToken,
  escape as e,
  pathID,
  money,
  number,
  date,
  label,
  status,
  json,
  empty,
  lineChart,
  candleChart,
  withSelected,
  researchErrorMessage,
} from "./client.js";
import { SpatialScene } from "./spatial.js";

const $ = (selector) => document.querySelector(selector);
const pages = {
  portfolio: ["Portfolio Overview", "M3 17l5-5 4 3 8-10M3 21h18"],
  studio: [
    "Agent Studio",
    "M12 3v5m0 8v5M3 12h5m8 0h5M5 5l4 4m6 6 4 4M5 19l4-4m6-6 4-4",
  ],
  research: ["AI Research Workspace", "m12 3 2 6 6 3-6 2-2 6-2-6-6-2 6-3z"],
  terminal: [
    "Paper Trading Terminal",
    "M7 3v18m10-18v18M4 7h6v7H4zm10 3h6v7h-6z",
  ],
  memory: ["RAG & Memory", "M12 3 4 7v10l8 4 8-4V7zM4 7l8 5 8-5m-8 5v9"],
  approvals: [
    "Human Approvals",
    "m12 3 8 4v6c0 5-8 8-8 8s-8-3-8-8V7zm-4 9 3 3 5-6",
  ],
  risk: ["Deterministic Risk Engine", "m12 3 8 4v6c0 5-8 8-8 8s-8-3-8-8V7z"],
};
const state = {
  me: null,
  route: "portfolio",
  selectedRun: null,
  selectedProposal: null,
  symbol: "DEMO",
  company: null,
  companyMatches: [],
  page: 0,
  memoryKind: "episode",
  records: [],
  search: [],
  catalog: [],
  events: [],
  scene: null,
  paused: false,
  flat: false,
  streamTimer: null,
  epoch: 0,
  controller: null,
  ticketID: crypto.randomUUID(),
  researchKey: crypto.randomUUID(),
};
let pendingAction = null,
  noticeTimer;
function notify(text, error = false) {
  const box = $("#notice");
  box.textContent = text;
  box.className = error ? "error" : "";
  box.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => (box.hidden = true), 6500);
}
function fail(error) {
  if (error.name === "AbortError") return;
  if (error.status === 401) {
    logout();
    notify("Your access token is no longer valid. Connect again.", true);
  } else
    notify(
      error.message || "The operation failed. Refresh before trying again.",
      true,
    );
}
function nav() {
  for (const [selector, keys] of [
    [
      "#workspace-nav",
      ["portfolio", "studio", "research", "terminal", "memory"],
    ],
    ["#governance-nav", ["approvals", "risk"]],
  ]) {
    $(selector).innerHTML = keys
      .map(
        (key) =>
          `<a class="nav-item ${state.route === key ? "active" : ""}" ${state.route === key ? 'aria-current="page"' : ""} href="#${key}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="${pages[key][1]}"/></svg>${{ portfolio: "Portfolio Overview", studio: "Agent Studio", research: "AI Research", terminal: "Paper Terminal", memory: "RAG & Memory", approvals: "Approvals", risk: "Risk Engine" }[key]}</a>`,
      )
      .join("");
  }
  $("#page-title").textContent = pages[state.route][0];
  $("#identity").textContent = state.me
    ? `${state.me.actor} · ${state.me.role}`
    : "Not connected";
  $("#access-button").textContent = state.me ? "Disconnect" : "Connect";
  $("#mobile-access").textContent = state.me ? "Disconnect" : "Connect";
  $("#account-label").textContent = state.me
    ? `${state.me.account} / ${state.me.backend}`
    : "Authenticated workspace";
  $("#kill-state").textContent = state.risk
    ? state.risk.kill_switch
      ? "ARMED"
      : "DISARMED"
    : "UNKNOWN";
  $("#kill-state").className = state.risk?.kill_switch ? "loss" : "gain";
}
const canResearch = () => state.me && state.me.role !== "viewer";
const isOperator = () => state.me?.role === "operator";
const disabled = (allowed) => (allowed ? "" : "disabled");
const read = (path) => request(path, { signal: state.controller.signal });
function stop() {
  clearTimeout(state.streamTimer);
  state.controller?.abort();
  state.scene?.dispose();
  state.scene = null;
}
function logout() {
  stop();
  setToken("");
  state.me = null;
  state.risk = null;
  state.selectedRun = null;
  state.selectedProposal = null;
  state.records = [];
  state.search = [];
  state.events = [];
  state.detail = null;
  $("#access-token").value = "";
  load();
}
function route() {
  const hash = location.hash.slice(1);
  const next = Object.hasOwn(pages, hash) ? hash : "portfolio";
  if (next !== state.route) state.page = 0;
  state.route = next;
  load();
}
async function load() {
  stop();
  const epoch = ++state.epoch;
  state.controller = new AbortController();
  nav();
  if (!state.me) {
    $("#content").innerHTML =
      `<section class="welcome"><span class="brand-mark">AT</span><span class="eyebrow">INTELLIGENCE, WITH OVERSIGHT</span><h2>Your paper-trading workspace.</h2><p class="muted">Research with a dynamic agent team. Inspect the evidence.<br>Keep every trading decision under human control.</p><button class="primary" data-act="connect">Connect workspace →</button><p class="small muted">Local workspace · Persistent research · Simulated execution only</p></section>`;
    return;
  }
  $("#content").innerHTML = '<div class="loading">Loading workspace…</div>';
  try {
    state.risk = await read("/controls/risk");
    if (state.route === "portfolio") await loadPortfolio();
    if (state.route === "terminal") await loadTerminal();
    if (state.route === "research" || state.route === "studio")
      await loadResearch();
    if (state.route === "approvals" || state.route === "risk")
      await loadProposals();
    if (state.route === "memory") await loadMemory();
    if (epoch !== state.epoch) return;
    nav();
    render();
  } catch (error) {
    if (epoch !== state.epoch) return;
    if (error.name !== "AbortError")
      $("#content").innerHTML =
        `<div class="error-box">${e(error.message)}<p class="small">Your action was not automatically retried. Use Refresh to reconnect.</p></div>`;
    fail(error);
  }
}
async function loadPortfolio() {
  const [account, positions, history] = await Promise.all([
    read("/portfolio"),
    read("/positions?limit=100"),
    read("/memory/portfolio?limit=100"),
  ]);
  state.account = account;
  state.positions = positions.items;
  state.history = history.items.map((i) => i.record);
}
async function loadTerminal() {
  const [account, proposals, orders, market] = await Promise.all([
    read("/portfolio"),
    read(`/trade/proposals?limit=20&after=${state.page}`),
    read("/orders?limit=100"),
    read(`/market/${pathID(state.symbol)}/bars`).catch(() => null),
  ]);
  state.account = account;
  state.proposals = proposals;
  state.orders = orders.items;
  state.market = market;
}
async function loadResearch() {
  const runs = await read("/agents/runs?limit=100");
  state.runs = runs.items;
  if (!state.selectedRun) state.selectedRun = state.runs.at(-1)?.id;
  if (state.selectedRun) {
    [state.detail, state.events] = await Promise.all([
      read(`/agents/runs/${pathID(state.selectedRun)}`),
      getEvents(state.selectedRun),
    ]);
  } else {
    state.detail = null;
    state.events = [];
  }
  if (state.route === "studio")
    state.catalog = (await read("/agents/catalog")).nodes;
}
async function getEvents(run) {
  let after = 0,
    items = [];
  while (items.length < 512) {
    const page = await read(
      `/agents/runs/${pathID(run)}/activity?after=${after}`,
    );
    items.push(...page.items);
    if (page.items.length < 100) break;
    after = page.items.at(-1).id;
  }
  return items;
}
async function loadProposals() {
  state.proposals = await read(`/trade/proposals?limit=20&after=${state.page}`);
  if (!state.selectedProposal)
    state.selectedProposal = state.proposals.items.at(-1)?.id;
  state.review = state.selectedProposal
    ? await read(`/trade/${pathID(state.selectedProposal)}`)
    : null;
  if (state.route === "risk") {
    const [account, positions] = await Promise.all([
      read("/portfolio"),
      read("/positions?limit=100"),
    ]);
    state.account = account;
    state.positions = positions.items;
  }
}
async function loadMemory() {
  const [records, documents] = await Promise.all([
    read(`/memory/${state.memoryKind}?limit=20&after=${state.page}`),
    read("/documents?limit=100"),
  ]);
  state.memoryPage = records;
  state.records = records.items;
  state.documents = documents.items;
}
function render() {
  ({
    portfolio: portfolio,
    terminal: terminal,
    research: research,
    studio: studio,
    approvals: approvals,
    risk: risk,
    memory: memory,
  })[state.route]();
}
function metric(title, value, foot) {
  return `<section class="panel"><div class="metric-label">${e(title)}</div><div class="metric-value">${e(value)}</div><div class="metric-foot">${e(foot)}</div></section>`;
}
function table(headers, rows) {
  return `<div class="table-wrap"><table><thead><tr>${headers.map((h) => `<th>${e(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
function pagination(next, count) {
  return `<div class="row pagination"><span class="muted">Showing ${count} records · cursor ${state.page}</span><button data-act="first-page" ${disabled(state.page > 0)}>First page</button><button data-act="next-page" data-cursor="${next}" ${disabled(count === 20)}>Next →</button></div>`;
}
function portfolio() {
  const a = state.account;
  $("#content").innerHTML =
    `<div class="grid four">${metric("Portfolio equity", money(a.equity), "Current account observation")}${metric("Available cash", money(a.cash), "Unreserved account cash")}${metric("Buying power", money(a.buying_power), "Execution rechecks availability")}${metric("Unrealized P&L", money(a.unrealized_pnl), "Unknown values stay unavailable")}</div><div class="grid two section-gap"><section class="panel"><div class="panel-head"><div><h3>Portfolio history</h3><p class="small muted">Captured account equity</p></div><button class="secondary" data-act="capture" ${disabled(canResearch())}>＋ Capture snapshot</button></div>${lineChart(state.history)}<p class="capture-note">Account changes include cash flows and all activity. This is not a strategy-return or backtest chart.</p></section><section class="panel"><div class="panel-head"><h3>Workspace status</h3><span class="badge cyan">${e(state.me.backend.toUpperCase())}</span></div><div class="policy-row"><div>Execution permissions<p>Human approval required</p></div><span class="gain">ENFORCED</span></div><div class="policy-row"><div>Emergency kill switch<p>New executions are blocked when armed</p></div>${status(state.risk.kill_switch ? "blocked" : "disarmed")}</div><div class="policy-row"><div>Research memory<p>Private to ${e(state.me.actor)}</p></div><span class="cyan">PERSISTENT</span></div><a href="#research" class="row section-gap">Open AI Research →</a></section></div><section class="panel section-gap"><div class="panel-head"><h3>Open positions</h3><span class="mono muted">${state.positions.length} POSITIONS</span></div>${
      state.positions.length
        ? table(
            ["SYMBOL", "QUANTITY", "MARKET VALUE", "COST BASIS"],
            state.positions.map(
              (p) =>
                `<tr><td>${e(p.symbol)}</td><td>${e(number(p.quantity))}</td><td>${e(money(p.market_value))}</td><td>${e(money(p.cost_basis))}</td></tr>`,
            ),
          )
        : empty(
            "No open positions",
            "Approved simulated fills will appear here.",
          )
    }</section>`;
}
function proposalRows(items) {
  return items.map(
    (p) =>
      `<tr><td title="${e(p.id)}">${e(p.id.slice(0, 8))}</td><td class="${p.proposal.decision === "BUY" ? "gain" : "loss"}">${e(p.proposal.decision)}</td><td>${e(p.proposal.symbol)}</td><td>${e(p.proposal.quantity)}</td><td>${e(money(p.proposal.limit_price))}</td><td>${status(p.status)}</td><td><button data-act="review" data-id="${e(p.id)}">Review →</button></td></tr>`,
  );
}
function terminal() {
  const bars = state.market?.records || [],
    last = bars.at(-1);
  $("#content").innerHTML =
    `${companyPicker()}<div class="grid two"><section class="panel"><div class="panel-head"><div class="row wrap"><h2 class="mono">${e(state.company?.symbol === state.symbol ? companyLabel(state.company) : state.symbol)} ${last ? e(money(last.close)) : "—"}</h2>${state.market ? `<span class="badge ${state.market.synthetic ? "warn" : "cyan"}">${state.market.synthetic ? "SYNTHETIC FIXTURE" : "DAILY BARS"}</span>` : ""}</div></div><form id="market-form" class="row"><label class="small">Market symbol<input name="symbol" aria-label="Market symbol" value="${e(state.symbol)}" pattern="[A-Z][A-Z0-9.\-]{0,14}" maxlength="15" required></label><button type="submit">Load bars</button></form>${candleChart(bars)}<div class="chart-caption"><span>Completed daily bars · not a live quote</span><span>${last ? e(date(last.timestamp)) : "Unavailable"}</span></div></section><section class="panel"><div class="panel-head"><h3>Paper Order Ticket</h3><span class="mono teal">NO REAL MONEY</span></div><form id="ticket-form" class="stack"><label>Symbol<input name="symbol" aria-label="Order symbol" value="${e(state.symbol)}" pattern="[A-Z][A-Z0-9.\-]{0,14}" maxlength="15" required></label><div class="field-grid"><label>Side<select name="decision"><option>BUY</option><option>SELL</option></select></label><label>Qty (Shares)<input name="quantity" type="number" min="1" max="1000000" step="1" value="1" required></label></div><label>Limit price<input name="limit_price" type="number" min="0.01" step="0.01" value="${last ? Number(last.close).toFixed(2) : ""}" required></label><label>Decision rationale<textarea name="rationale" maxlength="4000" required placeholder="Explain your human-authored proposal."></textarea></label><div class="inset row spread"><span class="mono muted small">Buying power</span><span class="mono">${e(money(state.account.buying_power))}</span></div><button class="primary" ${disabled(isOperator())}>Submit to Risk & Human Review</button><p class="small muted">Creates a proposal only. Approval and execution remain separate.${!isOperator() ? " Operator role required." : ""}</p></form></section></div><section class="panel section-gap"><div class="panel-head"><h3>Simulated proposal blotter</h3><span class="mono muted">IMMUTABLE INTENTS</span></div>${state.proposals.items.length ? table(["PROPOSAL", "SIDE", "SYMBOL", "QTY", "LIMIT", "STATUS", ""], proposalRows(state.proposals.items)) : empty("No proposals yet", "Submit a paper order ticket or stage a critic-reviewed strategy.")}${pagination(state.proposals.next_after, state.proposals.items.length)}</section><section class="panel section-gap"><div class="panel-head"><h3>Broker orders & fills</h3><span class="mono muted">UP TO 100 ORDERS</span></div>${
      state.orders.length
        ? table(
            ["ORDER", "SYMBOL", "SIDE", "FILLED / QTY", "STATUS"],
            state.orders.map(
              (o) =>
                `<tr><td>${e(o.id.slice(0, 12))}</td><td>${e(o.symbol)}</td><td>${e(o.side)}</td><td>${e(o.filled_quantity)} / ${e(o.quantity)}</td><td>${status(o.status)}</td></tr>`,
            ),
          )
        : empty(
            "No broker submissions",
            "Research and proposal creation never submit orders.",
          )
    }</section>`;
}
function runSelect() {
  return `<label>Saved research run<select id="run-select"><option value="">Select a run</option>${[
    ...withSelected(state.runs || [], state.detail),
  ]
    .reverse()
    .map(
      (r) =>
        `<option value="${e(r.id)}" ${r.id === state.selectedRun ? "selected" : ""}>${e(r.id.slice(0, 8))} · ${e(r.status)} · ${e(date(r.created))}</option>`,
    )
    .join("")}</select></label>`;
}
function research() {
  $("#content").innerHTML =
    `${companyPicker()}<section class="panel hero"><div class="panel-head"><div><span class="eyebrow">MULTI-AGENT RESEARCH</span><h2>Build a thesis. Follow the evidence.</h2><p class="muted">Dynamic routing, bounded critic revisions, and persistent context.</p></div><a href="#studio" class="badge cyan">Inspect spatial trace ↗</a></div><form id="research-form" class="stack"><label>Research question<textarea name="query" maxlength="6000" placeholder="Research DEMO fundamentals, technicals and recent news…" required></textarea></label><div class="field-grid"><label>Selected symbol (or enter directly)<input name="symbol" value="${e(state.company?.symbol || "")}" pattern="[A-Z][A-Z0-9.\-]{0,14}" maxlength="15" placeholder="DEMO"></label><label>Conversation ID (optional)<input name="session" pattern="[A-Za-z0-9_-]+" maxlength="100" placeholder="A saved session or a new name"></label></div><details><summary>Historical context & document filters</summary><div class="field-grid section-gap"><label>Episode ID for recall / reflection<input name="memory_episode" maxlength="128"></label><label>Document tag (optional)<input name="tag" maxlength="100"></label></div></details><div class="row spread"><span class="small muted">Research never approves or executes a trade.</span><button class="primary" ${disabled(canResearch())}>Start research →</button></div></form></section><section class="panel section-gap">${runSelect()}</section><div id="research-output">${researchOutput()}</div>`;
  startPolling();
}
function companyPicker() {
  return `<section class="panel section-gap"><form id="company-search-form" class="row wrap"><label>Company name or symbol<input name="company_query" maxlength="100" placeholder="HDFC Bank, Apple, HDB…" required></label><button type="submit" class="secondary">Find company</button></form><label>Choose a listing<select id="company-results"><option value="">Search, then select the exchange and currency</option></select></label><p class="small muted" id="company-selection">${state.company ? e(companyLabel(state.company)) : "Choose a listing explicitly. Indian shares and US ADRs are different instruments."}</p></section>`;
}
function companyLabel(company) {
  return `${company.name} — ${company.symbol} · ${company.exchange} · ${company.currency}`;
}

function researchOutput() {
  const d = state.detail,
    r = d?.result;
  if (!d)
    return empty(
      "No research runs yet",
      "Start with a question; the supervisor selects the relevant agents.",
    );
  return `<section class="panel hero section-gap"><div class="row spread"><div class="row wrap">${status(d.status)}<span class="mono small cyan">run ${e(d.id.slice(0, 8))}</span></div><span class="small muted">${e(d.session)}</span></div><h2>${e(r?.query || "Research in progress")}</h2><p class="result-text">${e(r?.summary?.text || d.error || "Observing the dynamically selected agents…")}</p>${r?.errors?.length ? `<p class="capture-note" role="alert">${e(researchErrorMessage(r.errors))}</p>` : ""}<div class="row wrap"><button data-act="stage" ${disabled(canResearch() && Boolean(r?.proposal))}>Stage reviewed proposal</button><button data-act="resume" ${disabled(canResearch() && !["running", "queued"].includes(d.status))}>Resume conversation</button><a href="#studio">Inspect activity →</a></div><p class="capture-note">Proposal confidence is uncalibrated. Staging still requires deterministic risk and human approval.</p></section>${r ? `<div class="grid three section-gap">${analysisCard("Fundamental Analyst", r.analyses?.fundamental || r.evidence?.filter((x) => /profile|financial|ratio|income|balance|cash/.test(x.kind)))}${analysisCard("Technical Analyst", r.analyses?.technical)}${analysisCard("News & Sentiment", r.analyses?.news)}</div><section class="panel section-gap"><div class="panel-head"><h3>Evidence & citations</h3><span class="mono cyan">${r.evidence?.length || 0} SOURCES</span></div>${(r.evidence || []).map(evidenceCard).join("") || empty("No evidence returned")}<details><summary>Critic reviews, proposal and limitations</summary>${json({ reviews: r.reviews, proposal: r.proposal, limitations: r.summary?.limitations, errors: r.errors })}</details></section>` : ""}<section class="panel section-gap"><div class="panel-head"><h3>Observable agent activity</h3><span class="mono muted">NODE / TOOL LIFECYCLE</span></div>${eventsHTML()}</section>`;
}
function analysisCard(title, data) {
  return `<section class="panel analysis-card"><div class="panel-head"><h3>${e(title)}</h3></div>${data && (!Array.isArray(data) || data.length) ? `<span class="badge cyan">RECORDED OUTPUT</span><details open><summary>Inspect structured result</summary>${json(data)}</details>` : empty("Not requested or unavailable", "Only selected, completed analysis is shown.")}</section>`;
}
function evidenceCard(item) {
  return `<article class="evidence-card"><div class="row spread wrap"><span class="mono cyan">${e(item.kind || "evidence")} · ${e(item.id?.slice(0, 24))}</span>${item.synthetic ? '<span class="badge warn">SYNTHETIC</span>' : ""}</div><p>${e(item.text || "Structured evidence; inspect source records below.")}</p><div class="mono muted">${e(item.source || "Stored record")} · ${e(date(item.published_at || item.retrieved_at))}</div><details><summary>Source records & citation locations</summary>${json(item.records || item)}</details></article>`;
}
function eventsHTML() {
  return state.events.length
    ? `<div class="timeline">${state.events.map((v) => `<div class="event"><span>${e(label(v.name) || v.kind)}</span><span class="muted">${e(v.kind)} ${v.duration_ms == null ? "" : `${v.duration_ms} ms`}</span></div>`).join("")}</div>`
    : empty(
        "Waiting for activity",
        "Only observed names, states and timings appear here.",
      );
}
function startPolling() {
  clearTimeout(state.streamTimer);
  if (!state.detail || !["queued", "running"].includes(state.detail.status))
    return;
  const epoch = state.epoch;
  state.streamTimer = setTimeout(async () => {
    try {
      const [detail, events] = await Promise.all([
        read(`/agents/runs/${pathID(state.selectedRun)}`),
        getEvents(state.selectedRun),
      ]);
      if (epoch !== state.epoch) return;
      state.detail = detail;
      state.events = events;
      if (state.route === "research")
        $("#research-output").innerHTML = researchOutput();
      else if (state.route === "studio") {
        const i = state.scene?.selected || 0;
        $("#studio-inspector").innerHTML = studioInspector(i);
        $("#studio-activity").innerHTML = eventsHTML();
        $("#studio-status").innerHTML = status(detail.status);
      }
      startPolling();
    } catch (error) {
      fail(error);
    }
  }, 3000);
}
function studio() {
  const colors = ["#818cf8", "#22d3ee", "#2dd4bf", "#fbbf24"];
  state.nodes = state.catalog.map((name, i) => ({
    label: label(name),
    short: label(name).replace("Financial ", "").replace("Analysis", ""),
    name,
    color: colors[i % 4],
  }));
  $("#content").innerHTML =
    `<div class="spatial-tools"><div class="row"><span class="eyebrow">DYNAMIC AGENT STUDIO</span><span id="studio-status">${status(state.detail?.status || "idle")}</span></div><div class="row"><button data-act="flat">${state.flat ? "Spatial view" : "2D activity table"}</button><button data-act="reset-camera">Reset camera</button><button data-act="pause">Pause animation</button></div></div>${state.flat ? `<section class="panel">${runSelect()}<div class="section-gap">${eventsHTML()}</div></section>` : `<section class="spatial-page"><canvas id="scene" class="spatial-canvas" aria-label="Interactive schematic agent graph; use node buttons for keyboard selection"></canvas><div class="hud hud-left"><span class="eyebrow">ACTIVE RESEARCH TRACE</span><h2>${e(state.detail?.result?.symbol || "Supervisor workspace")}</h2><p>Dynamic delegation with bounded strategy–critic revisions. Select a node to inspect observed activity.</p><div class="section-gap">${runSelect()}</div><div class="node-list">${state.nodes.map((n, i) => `<button data-act="node" data-index="${i}" ${i === 0 ? 'class="selected"' : ""}>${e(n.label)}</button>`).join("")}</div><details><summary>Observed execution phases</summary><div id="studio-activity">${eventsHTML()}</div></details></div><div class="hud hud-right" id="studio-inspector">${studioInspector(0)}</div><div class="hud-footer"><div class="legend"><span class="cyan">● Research agents</span><span class="teal">● Persistent context</span><span class="warn">● Critic review</span></div><span>Schematic layout · Drag to orbit · Scroll to zoom</span></div></section>`}`;
  if (!state.flat)
    state.scene = new SpatialScene($("#scene"), state.nodes, (i) =>
      selectNode(i),
    );
  startPolling();
}
function studioInspector(i) {
  const node = state.nodes[i];
  if (!node) return empty("Select a node");
  const observed = state.events.filter((v) => v.name === node.name);
  const last = observed.at(-1);
  return `<span class="eyebrow">OBSERVABLE ACTIVITY</span><h2>${e(node.label)}</h2>${status(last?.kind || "not_observed")}<div class="divider"></div><p>This view shows recorded lifecycle metadata, not private model reasoning. The diagram is a schematic, not a replay of every control-flow edge.</p>${json({ agent: node.name, run_id: state.detail?.id || null, event_count: observed.length, last_event: last || null })}<a href="#research">Review research & citations →</a>`;
}
function selectNode(i) {
  if (state.scene) state.scene.selected = i;
  document
    .querySelectorAll('[data-act="node"]')
    .forEach((b) =>
      b.classList.toggle("selected", Number(b.dataset.index) === i),
    );
  if (state.route === "studio")
    $("#studio-inspector").innerHTML = studioInspector(i);
  else if (state.route === "memory")
    $("#memory-inspector").innerHTML = memoryInspector(i);
}
function approvalSelect() {
  return `<label>Proposal<select id="proposal-select">${[
    ...withSelected(state.proposals.items, state.review),
  ]
    .reverse()
    .map(
      (p) =>
        `<option value="${e(p.id)}" ${p.id === state.selectedProposal ? "selected" : ""}>${e(p.proposal.symbol)} · ${e(p.proposal.decision)} ${e(p.proposal.quantity)} · ${e(p.status)} · ${e(p.id.slice(0, 8))}</option>`,
    )
    .join("")}</select></label>`;
}
function approvals() {
  const r = state.review;
  if (!r) {
    $("#content").innerHTML =
      `<section class="panel">${empty("No proposals awaiting review", "Create a paper order ticket or stage a critic-accepted research proposal.")}<a href="#terminal" class="row section-gap">Open Paper Terminal →</a>${pagination(state.proposals.next_after, state.proposals.items.length)}</section>`;
    return;
  }
  const p = r.proposal;
  const riskEvent = r.audit.find((a) => a.kind === "risk");
  $("#content").innerHTML =
    `<section class="panel">${approvalSelect()}${pagination(state.proposals.next_after, state.proposals.items.length)}</section><div class="grid two section-gap"><section class="panel"><div class="panel-head"><h2>${e(p.decision)} ${e(p.quantity)} ${e(p.symbol)}</h2>${status(r.status)}</div><dl class="kv"><dt>Limit price</dt><dd>${e(money(p.limit_price))}</dd><dt>Proposal ID</dt><dd>${e(p.id)}</dd><dt>Expires</dt><dd>${e(date(p.expires_at))}</dd><dt>Confidence (uncalibrated)</dt><dd>${p.confidence == null ? "Unavailable" : e(p.confidence)}</dd></dl><div class="divider"></div><p class="result-text">${e(p.rationale)}</p><details open><summary>Latest deterministic risk assessment</summary>${riskEvent ? json(riskEvent.detail.assessment) : '<p class="muted">Risk assessment unavailable. Check the audit record.</p>'}</details><details><summary>Supporting research and critic review</summary>${r.research_review ? json(r.research_review) : '<p class="muted">Human-authored proposal. No AI critic acceptance is claimed.</p>'}</details></section><section class="panel"><div class="panel-head"><h3>Human-in-the-loop gate</h3><span class="badge warn">EXPLICIT ACTION</span></div><p class="muted">Review the immutable proposal and its evidence. Approval records a decision; execution submits a simulated order through fresh risk checks.</p><div class="stack section-gap">${[
      ["Approve proposal", "approve", ["pending"], "primary"],
      ["Reject proposal", "reject", ["pending"], "danger"],
      ["Execute approved simulation", "execute", ["approved"], "accent"],
      [
        "Reconcile order",
        "reconcile",
        ["unknown", "submitting", "accepted", "partially_filled"],
        "secondary",
      ],
      [
        "Cancel open order",
        "cancel",
        ["accepted", "partially_filled"],
        "secondary",
      ],
    ]
      .map(
        ([name, act, allowed, cls]) =>
          `<button class="${cls}" data-act="${act}" ${disabled(isOperator() && allowed.includes(r.status))}>${name}</button>`,
      )
      .join(
        "",
      )}</div><p class="capture-note">${isOperator() ? "Every action requires a separate confirmation." : "Operator role required for trading decisions."} Uncertain submissions are never automatically retried.</p><details open><summary>Persisted approval</summary>${r.approval ? json(r.approval) : '<p class="muted">No human decision recorded.</p>'}</details></section></div><section class="panel section-gap"><div class="panel-head"><h3>Execution & audit trail</h3><span class="mono muted">LATEST 100 EVENTS</span></div>${json({ order: r.order, audit: r.audit })}</section>`;
}
function risk() {
  const latest = state.review?.audit.find((a) => a.kind === "risk"),
    limits = state.risk.limits;
  $("#content").innerHTML =
    `<div class="row spread wrap"><span class="badge gain">NON-LLM POLICY GATE</span><span class="mono small muted">Override allowed: <span class="loss">FALSE</span></span></div><div class="grid two section-gap"><section class="panel"><div class="panel-head"><h3>Active policy configuration</h3><span class="mono muted">SERVER OWNED</span></div>${Object.entries(
      limits,
    )
      .map(
        ([k, v]) =>
          `<div class="policy-row"><div>${e(label(k))}</div><span class="policy-value">${e(Array.isArray(v) ? v.join(", ") : v)}</span></div>`,
      )
      .join(
        "",
      )}</section><div class="stack"><section class="panel"><div class="panel-head"><h3>Emergency kill switch</h3>${status(state.risk.kill_switch ? "blocked" : "disarmed")}</div><p class="muted">When armed, deterministic checks block new executions. Existing broker orders require their own explicit cancellation.</p><button class="${state.risk.kill_switch ? "secondary" : "danger"} section-gap" data-act="kill" ${disabled(isOperator())}>${state.risk.kill_switch ? "Disarm kill switch" : "Arm kill switch"}</button></section><section class="panel"><div class="panel-head"><h3>Portfolio exposure</h3><span class="mono cyan">CURRENT OBSERVATION</span></div>${state.positions.length ? `<div class="bars">${state.positions.map((p) => `<div><div class="row spread small"><span>${e(p.symbol)}</span><span class="mono cyan">${((Number(p.market_value) / Number(state.account.equity)) * 100).toFixed(2)}% · ${e(money(p.market_value))}</span></div><div class="exposure-bar section-gap"><progress max="100" value="${Math.min(100, (Number(p.market_value) / Number(state.account.equity)) * 100)}" aria-label="${e(p.symbol)} portfolio weight"></progress></div></div>`).join("")}</div>` : empty("No equity exposure", "Current account has no open positions.")}<p class="capture-note">Observed market value / equity. No sector VaR or sector-cap policy is inferred.</p></section></div></div><section class="panel section-gap"><div class="panel-head"><h3>Recorded policy evaluation</h3><span class="mono muted">NOT A FRESH EXECUTION CLEARANCE</span></div>${state.proposals.items.length ? approvalSelect() : ""}${latest ? json(latest.detail) : empty("No risk evaluation recorded", "Creating a proposal invokes the existing deterministic checks.")}<a href="#approvals" class="row section-gap">Review proposal and human gate →</a></section>`;
}
function memory() {
  state.memoryNodes = state.search.length
    ? state.search.map((x) => ({
        label: x.records?.[0]?.title || x.kind,
        short: x.id.slice(0, 12),
        color: "#2dd4bf",
        value: x,
        type: "evidence",
      }))
    : [
        ...state.documents.map((x) => ({
          label: x.metadata.title,
          short: x.metadata.document_id,
          color: "#2dd4bf",
          value: x,
          type: "document",
        })),
        ...state.records.map((x) => ({
          label: `${state.memoryKind} · ${(x.record.run_id || x.record.id || "record").slice(0, 8)}`,
          short: state.memoryKind,
          color: "#818cf8",
          value: x.record,
          type: "memory",
        })),
      ];
  state.nodes = state.memoryNodes;
  $("#content").innerHTML =
    `<div class="spatial-tools"><span class="eyebrow">SEMANTIC & EPISODIC WORKSPACE</span><div class="row"><button data-act="flat">${state.flat ? "Spatial view" : "2D records table"}</button><button data-act="reset-camera">Reset camera</button></div></div><section class="panel"><form id="search-form" class="row wrap"><label>Hybrid document search<input name="query" placeholder="What supports the cash outlook?" maxlength="6000" required></label><label>Symbol filter<input name="symbol" pattern="[A-Z][A-Z0-9.\-]{0,14}" maxlength="15" placeholder="Optional"></label><button class="primary" ${disabled(canResearch())}>Search corpus</button><button type="button" data-act="clear-search">Clear results</button></form></section><div class="section-gap">${
      state.flat
        ? `<section class="panel"><h3>Stored records & retrieved evidence</h3>${
            state.memoryNodes.length
              ? table(
                  ["RECORD", "TYPE", ""],
                  state.memoryNodes.map(
                    (n, i) =>
                      `<tr><td>${e(n.label)}</td><td>${e(n.type)}</td><td><button data-act="inspect-record" data-index="${i}">Inspect →</button></td></tr>`,
                  ),
                )
              : empty("No stored records yet")
          }<div id="memory-inspector">${memoryInspector(0)}</div></section>`
        : `<section class="spatial-page"><canvas id="scene" class="spatial-canvas" aria-label="Schematic document and episodic memory map; use record buttons to inspect"></canvas><div class="hud hud-left"><span class="eyebrow">SCOPED HISTORICAL CONTEXT</span><h2>Semantic & Episodic Space</h2><p>Stored documents and historical records. Positions are a schematic layout, not UMAP or measured embedding distances.</p><div class="divider"></div><label>Memory type<select id="memory-kind">${["episode", "outcome", "reflection", "portfolio"].map((k) => `<option ${k === state.memoryKind ? "selected" : ""}>${k}</option>`).join("")}</select></label><div class="node-list">${state.memoryNodes
            .slice(0, 18)
            .map(
              (n, i) =>
                `<button data-act="node" data-index="${i}">${e(n.short)}</button>`,
            )
            .join(
              "",
            )}</div><p class="capture-note">${state.documents.length} document versions · ${state.records.length} memory records on this page</p></div><div class="hud hud-right" id="memory-inspector">${memoryInspector(0)}</div><div class="hud-footer"><div class="legend"><span class="teal">● Documents / retrieved chunks</span><span class="cyan">● Source-linked evidence</span><span>● Episodic history</span></div><span>Actual records · Schematic layout · Drag to orbit</span></div></section>`
    }</div><section class="panel section-gap"><div class="row spread wrap"><h3>Memory pagination</h3>${state.flat ? `<label>Memory type<select id="memory-kind">${["episode", "outcome", "reflection", "portfolio"].map((k) => `<option ${k === state.memoryKind ? "selected" : ""}>${k}</option>`).join("")}</select></label>` : ""}</div>${pagination(state.memoryPage.next_after, state.records.length)}</section><section class="panel section-gap"><div class="panel-head"><div><h3>Ingest a research document</h3><p class="small muted">Text and provenance enter your private corpus. PDF extraction remains available through the local CLI.</p></div></div><form id="ingest-form" class="stack"><div class="field-grid"><label>Document ID<input name="document_id" pattern="[A-Za-z0-9_.-]+" maxlength="100" required></label><label>Title<input name="title" maxlength="500" required></label><label>Symbol<input name="symbol" pattern="[A-Z][A-Z0-9.\-]{0,14}" maxlength="15" value="${e(state.symbol)}" required></label><label>Document type<select name="document_type">${["research", "annual_report", "quarterly_report", "earnings_report", "sec_filing", "transcript"].map((k) => `<option value="${k}">${label(k)}</option>`).join("")}</select></label><label>Published at<input type="datetime-local" name="published_at" required></label><label>Available at<input type="datetime-local" name="available_at" required></label></div><label>Source URL or source identifier<input name="source" maxlength="2000" required></label><label>Document text<textarea name="text" maxlength="100000" required></textarea></label><label class="check"><input type="checkbox" name="synthetic" ${state.me.backend === "mock" ? "checked" : ""}> Synthetic fixture document (required by mock embeddings)</label><div class="row end"><button class="primary" ${disabled(canResearch())}>Ingest into my corpus →</button></div></form></section>`;
  if (!state.flat)
    state.scene = new SpatialScene($("#scene"), state.memoryNodes, (i) =>
      selectNode(i),
    );
}
function memoryInspector(i) {
  const n = state.memoryNodes[i];
  if (!n)
    return `<span class="eyebrow">NOTHING TO INSPECT YET</span><h2>Your memory grows with research.</h2><p>Ingest a document, complete research, or capture a portfolio snapshot. This scene will show the resulting records.</p>`;
  let extra = "";
  if (n.type === "memory" && state.memoryKind === "episode") {
    extra = `<div class="row wrap"><button data-act="reflect" data-id="${e(n.value.run_id)}" ${disabled(canResearch())}>Reflect</button><button data-act="observe" data-id="${e(n.value.run_id)}" ${disabled(canResearch() && Boolean(n.value.proposal))}>Observe outcome</button></div>`;
  }
  return `<span class="eyebrow">${e(n.type.toUpperCase())}</span><h2>${e(n.label)}</h2><p>Original stored provenance and values. Reflections do not change permissions or policies.</p>${n.type === "evidence" ? evidenceCard(n.value) : json(n.value)}${extra}`;
}

function confirmAction(title, description, callback) {
  pendingAction = callback;
  $("#confirm-title").textContent = title;
  $("#confirm-description").textContent = description;
  $("#confirm-check").checked = false;
  $("#confirm-dialog").showModal();
}
async function mutate(path, body = { confirm: true }) {
  await request(path, { method: "POST", body });
  notify("Action recorded. The workspace has been refreshed.");
  await load();
}
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-act]");
  if (!button || button.disabled) return;
  const act = button.dataset.act;
  try {
    if (act === "connect") $("#access-dialog").showModal();
    else if (act === "capture")
      confirmAction(
        "Capture portfolio snapshot",
        "Read the current account and save an immutable observation to your memory?",
        () => mutate("/portfolio/capture"),
      );
    else if (act === "review") {
      state.selectedProposal = button.dataset.id;
      state.page = 0;
      location.hash = "approvals";
      if (state.route === "approvals") await load();
    } else if (
      ["approve", "reject", "execute", "cancel", "reconcile"].includes(act)
    ) {
      const p = state.review.proposal;
      confirmAction(
        `${label(act)} simulated proposal`,
        `${p.decision} ${p.quantity} ${p.symbol} at ${money(p.limit_price)}. Proposal ${p.id}. ${act === "execute" ? "This submits only if persisted human approval and all fresh risk gates pass." : "This action does not bypass execution checks."}`,
        () => mutate(`/trade/${pathID(p.id)}/${act}`),
      );
    } else if (act === "kill")
      confirmAction(
        state.risk.kill_switch ? "Disarm emergency stop" : "Arm emergency stop",
        state.risk.kill_switch
          ? "Allow new executions to proceed through all existing approval and risk checks?"
          : "Block new executions. Open broker orders are not automatically canceled.",
        () =>
          mutate("/controls/kill-switch", {
            confirm: true,
            enabled: !state.risk.kill_switch,
          }),
      );
    else if (act === "stage")
      confirmAction(
        "Stage reviewed proposal",
        "Share this run’s proposal, evidence and critic review for deterministic risk and human review? This does not approve or execute it.",
        () => mutate("/trade/propose", { run_id: state.selectedRun }),
      );
    else if (act === "resume") {
      const id = state.selectedRun;
      confirmAction(
        "Resume saved conversation",
        "Resume this conversation’s latest checkpoint under the original settings and deadline? No historical checkpoint will be replayed.",
        async () => {
          const r = await request(`/agents/runs/${pathID(id)}/resume`, {
            method: "POST",
            body: { confirm: true },
            key: crypto.randomUUID(),
          });
          state.selectedRun = r.id;
          await load();
        },
      );
    } else if (act === "observe")
      confirmAction(
        "Observe trading outcome",
        "Read the current stored ledger outcome for this episode? This does not submit or reconcile an order.",
        () => mutate(`/memory/episode/${pathID(button.dataset.id)}/observe`),
      );
    else if (act === "reflect") {
      const r = await request("/research", {
        method: "POST",
        body: {
          query: "Reflect on this historical episode",
          memory_episode: button.dataset.id,
        },
        key: crypto.randomUUID(),
      });
      state.selectedRun = r.id;
      location.hash = "research";
    } else if (act === "node") selectNode(Number(button.dataset.index));
    else if (act === "inspect-record")
      $("#memory-inspector").innerHTML = memoryInspector(
        Number(button.dataset.index),
      );
    else if (act === "pause") {
      if (state.scene) {
        state.scene.paused = !state.scene.paused;
        button.textContent = state.scene.paused
          ? "Resume animation"
          : "Pause animation";
      }
    } else if (act === "reset-camera") state.scene?.reset();
    else if (act === "flat") {
      state.flat = !state.flat;
      state.scene?.dispose();
      state.scene = null;
      render();
    } else if (act === "clear-search") {
      state.search = [];
      state.scene?.dispose();
      memory();
    } else if (act === "first-page" || act === "next-page") {
      state.page = act === "first-page" ? 0 : Number(button.dataset.cursor);
      state.selectedProposal = null;
      await load();
    }
  } catch (error) {
    fail(error);
  }
});
document.addEventListener("change", async (event) => {
  if (event.target.id === "run-select") {
    state.selectedRun = event.target.value;
    await load();
  }
  if (event.target.id === "proposal-select") {
    state.selectedProposal = event.target.value;
    await load();
  }
  if (event.target.id === "memory-kind") {
    state.memoryKind = event.target.value;
    state.page = 0;
    state.search = [];
    await load();
  }
});
document.addEventListener("input", (event) => {
  if (event.target.closest("#ticket-form"))
    state.ticketID = crypto.randomUUID();
  if (event.target.closest("#research-form"))
    state.researchKey = crypto.randomUUID();
});
document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (
    ![
      "company-search-form",
      "research-form",
      "ticket-form",
      "market-form",
      "search-form",
      "ingest-form",
    ].includes(form.id)
  )
    return;
  event.preventDefault();
  const button = form.querySelector('button[type="submit"],button.primary');
  if (button?.disabled) return;
  const data = Object.fromEntries(new FormData(form));
  if (button) button.disabled = true;
  try {
    if (form.id === "company-search-form") {
      const response = await request(`/companies/search?q=${encodeURIComponent(data.company_query.trim())}`);
      if (!form.isConnected) return;
      state.companyMatches = response.items;
      $("#company-results").innerHTML = `<option value="">${response.items.length ? "Select a listing" : "No matching companies"}</option>` + response.items.map(item => `<option value="${e(item.symbol)}">${e(companyLabel(item))}</option>`).join("");
    }
    if (form.id === "market-form") {
      state.symbol = data.symbol;
      await load();
    }
    if (form.id === "research-form") {
      const body = { query: data.query };
      for (const key of ["symbol", "session", "memory_episode"])
        if (data[key]) body[key] = data[key];
      if (data.tag) body.retrieval_filters = { tags: [data.tag] };
      const run = await request("/research", {
        method: "POST",
        body,
        key: state.researchKey,
      });
      state.selectedRun = run.id;
      state.researchKey = crypto.randomUUID();
      await load();
    }
    if (form.id === "ticket-form") {
      const now = new Date();
      const proposal = {
        id: state.ticketID,
        symbol: data.symbol,
        decision: data.decision,
        quantity: Number(data.quantity),
        limit_price: data.limit_price,
        rationale: data.rationale,
        created_at: now.toISOString(),
        data_timestamp: now.toISOString(),
        expires_at: new Date(now.getTime() + 600000).toISOString(),
      };
      confirmAction(
        "Stage human-authored proposal",
        `${proposal.decision} ${proposal.quantity} ${proposal.symbol} at ${money(proposal.limit_price)}. This creates an immutable proposal and runs risk checks; it does not approve or execute.`,
        async () => {
          const r = await request("/trade/manual", {
            method: "POST",
            body: proposal,
          });
          state.selectedProposal = r.id;
          state.ticketID = crypto.randomUUID();
          state.page = 0;
          location.hash = "approvals";
        },
      );
    }
    if (form.id === "search-form") {
      const filters = data.symbol ? { symbols: [data.symbol] } : {};
      state.search = (
        await request("/documents/search", {
          method: "POST",
          body: { query: data.query, filters },
        })
      ).items;
      state.scene?.dispose();
      memory();
      if (!state.search.length) notify("No matching eligible document chunks.");
    }
    if (form.id === "ingest-form") {
      const { text, ...metadata } = data;
      delete metadata.symbol;
      metadata.symbols = [data.symbol];
      metadata.synthetic = data.synthetic === "on";
      metadata.published_at = new Date(data.published_at).toISOString();
      metadata.available_at = new Date(data.available_at).toISOString();
      await request("/documents/ingest", {
        method: "POST",
        body: { text, metadata },
      });
      notify("Document version ingested into your private corpus.");
      state.search = [];
      await load();
    }
  } catch (error) {
    fail(error);
  } finally {
    if (button?.isConnected) button.disabled = false;
  }
});
$("#access-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button[type=submit]");
  button.disabled = true;
  $("#access-error").textContent = "";
  try {
    setToken($("#access-token").value);
    state.me = await request("/me");
    $("#access-token").value = "";
    $("#access-dialog").close();
    state.symbol = state.me.backend === "mock" ? "DEMO" : "AAPL";
    await load();
  } catch (error) {
    setToken("");
    $("#access-error").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
$("#confirm-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const callback = pendingAction;
  pendingAction = null;
  $("#confirm-dialog").close();
  if (callback)
    try {
      await callback();
    } catch (error) {
      fail(error);
    }
});
$("#cancel-confirm").addEventListener("click", () => {
  pendingAction = null;
  $("#confirm-dialog").close();
});
$("#close-access").addEventListener("click", () => $("#access-dialog").close());
$("#access-button").addEventListener("click", () =>
  state.me ? logout() : $("#access-dialog").showModal(),
);
$("#mobile-access").addEventListener("click", () =>
  state.me ? logout() : $("#access-dialog").showModal(),
);
$("#refresh").addEventListener("click", () => load());
window.addEventListener("hashchange", route);
window.addEventListener("pagehide", () => {
  stop();
  setToken("");
});
route();

document.addEventListener("change", (event) => {
  if (event.target.id !== "company-results") return;
  const company = state.companyMatches.find(item => item.symbol === event.target.value);
  if (!company) return;
  const changed = state.symbol !== company.symbol;
  state.company = company;
  state.symbol = company.symbol;
  const price = document.querySelector("#ticket-form input[name=limit_price]");
  if (changed && price) price.value = "";
  $("#company-selection").textContent = companyLabel(company) + ". Paper trading eligibility is checked separately; NSE/BSE execution is unsupported.";
  for (const id of ["research-form", "market-form", "ticket-form"]) {
    const input = document.querySelector(`#${id} input[name=symbol]`);
    if (input) input.value = company.symbol;
  }
  state.researchKey = crypto.randomUUID();
  state.ticketID = crypto.randomUUID();
});
