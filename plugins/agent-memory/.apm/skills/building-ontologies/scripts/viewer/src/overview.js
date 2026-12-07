import { META_TYPES, humanize } from "./config.js";
import { state, call } from "./state.js";
import { el, plural, copyAnalysisRequest } from "./util.js";
import { switchTab } from "./tabs.js";
import { inspectNode } from "./inspector.js";

const pct = (n, d) => (d ? Math.round((1000 * n) / d) / 10 : 0);

function progress(label, done, total) {
  const wrap = el("div", { class: "progress" });
  const bar = el("div", { class: "progress-bar", role: "progressbar", "aria-label": label, "aria-valuemin": 0, "aria-valuemax": total, "aria-valuenow": done });
  const fill = el("div", { class: "progress-fill" });
  fill.style.setProperty("--pct", `${pct(done, total)}%`);
  bar.appendChild(fill);
  wrap.appendChild(bar);
  return wrap;
}

function toReview(status) {
  state.review.status = status;
  state.review.page = 0;
  call("review-filters-changed");
  switchTab("review");
}

// Facts the promotion banner is built from, so the reasons are counts a reviewer can act on.
export function blockers(graph) {
  const s = graph.summary;
  const assertions = graph.nodes.filter((n) => n.type === "assertion");
  return {
    unreviewed: assertions.filter((n) => n.review_state === "unreviewed").length + (s.review ? s.review.unreviewed : 0),
    conflicts: (s.conflicts || []).length,
    stale: s.stale_assertions_count || 0,
    blocked: graph.nodes.filter((n) => n.promotion_status === "blocked").length,
  };
}

function banner(graph) {
  const s = graph.summary;
  const b = blockers(graph);
  const needsAttention = b.conflicts > 0 || b.stale > 0 || b.blocked > 0;
  const box = el("div", { class: `alert ${s.promotion_ready || !needsAttention ? "alert-success" : "alert-warning"}`, role: "status" });
  const title = s.promotion_ready ? "Ready to promote" : needsAttention ? "Needs attention before promotion" : "Source-cited draft (no open conflicts or stale claims)";
  box.appendChild(el("h2", null, title));
  if (s.promotion_ready || !needsAttention) return box;
  const list = el("ul");
  [
    [b.conflicts, "open conflicts between sources", "disputed"],
    [b.stale, "claims cite a source that has changed", "needs_re_review"],
    [b.blocked, "items are blocked", "ALL"],
  ].forEach(([n, text, status]) => {
    if (!n) return;
    const li = el("li");
    const btn = el("button", { class: "btn-link", type: "button" }, `${n.toLocaleString("en-CA")} ${text}`);
    btn.addEventListener("click", () => toReview(status));
    li.appendChild(btn);
    list.appendChild(li);
  });
  box.appendChild(list);
  return box;
}

function kpis(graph) {
  const s = graph.summary;
  const grid = el("div", { class: "kpi-grid" });
  [
    ["Concepts", graph.nodes.filter((n) => !META_TYPES.has(n.type)).length],
    ["Links between concepts", graph.edges.filter((e) => e.direct_concept_edge).length],
    ["Sources", graph.nodes.filter((n) => n.type === "source").length],
    ["Open conflicts", (s.conflicts || []).length],
    ["Expert overrides", s.human_overrides_count || 0],
    ["Stale claims", s.stale_assertions_count || 0],
  ].forEach(([label, val]) => {
    const c = el("div", { class: "card kpi" });
    c.appendChild(el("p", { class: "kpi-label" }, label));
    c.appendChild(el("p", { class: "kpi-num" }, val.toLocaleString("en-CA")));
    grid.appendChild(c);
  });
  return grid;
}

function cqCards(graph) {
  const wrap = el("div", { class: "cq-grid" });
  (graph.summary.cq_coverage || []).forEach((row) => {
    const ids = row.assertion_ids || [];
    const done = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).review_state === "validated").length;
    const disputed = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).disputed).length;
    const card = el("div", { class: "card" });
    card.appendChild(el("h3", null, `${row.id}: ${row.question}`));
    card.appendChild(el("p", null, `${plural(ids.length, "source-cited claim")} · ${plural(row.element_count, "model element")}`));
    const metaParts = [];
    if (disputed) metaParts.push(plural(disputed, "open conflict"));
    if (done) metaParts.push(`${done.toLocaleString("en-CA")} human-validated`);
    if (metaParts.length) card.appendChild(el("p", { class: "hint" }, metaParts.join(" · ")));
    const actions = el("div", { class: "actions" });
    const explore = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Explore this question");
    explore.addEventListener("click", () => {
      state.explore.cq = `cq:${row.id}`;
      call("filters-changed");
      switchTab("explore");
    });
    const review = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Review this question's items");
    review.addEventListener("click", () => {
      state.review.cq = `cq:${row.id}`;
      state.review.page = 0;
      call("review-filters-changed");
      switchTab("review");
    });
    actions.append(explore, review);
    card.appendChild(actions);
    wrap.appendChild(card);
  });
  return wrap;
}

function conflictTargetId(id) {
  if (state.nodeById.has(id)) return id;
  if (state.nodeById.has(`assertion:${id}`)) return `assertion:${id}`;
  return id;
}

function conflictTable(conflicts, graph) {
  const table = el("table", { class: "data-table" });
  const head = el("tr");
  ["What disagrees", "Claim A", "Claim B", "Agent"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
  table.appendChild(el("thead")).appendChild(head);
  const body = el("tbody");
  conflicts.forEach((c) => {
    const tr = el("tr");
    tr.appendChild(el("td", null, c.message));
    [c.assertion_id, c.target_id].forEach((id) => {
      const b = el("button", { class: "btn-link code", type: "button" }, id);
      b.addEventListener("click", () => inspectNode(conflictTargetId(id), true));
      tr.appendChild(el("td")).appendChild(b);
    });
    const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy request");
    const asnNode = state.nodeById.get(`assertion:${c.assertion_id}`);
    copyBtn.addEventListener("click", () => copyAnalysisRequest({
      op: "compare-control",
      concept_id: (asnNode && asnNode.subject) || c.target_id,
      assertion_id: c.assertion_id,
      export_fingerprint: graph.summary.export_fingerprint || null,
    }, copyBtn));
    tr.appendChild(el("td")).appendChild(copyBtn);
    body.appendChild(tr);
  });
  table.appendChild(body);
  return table;
}

function readinessMatrix(graph) {
  const counts = new Map();
  graph.edges.forEach((e) => {
    if (!e.direct_concept_edge) return;
    const role = e.authority_role || "";
    [e.source, e.target].forEach((nid) => {
      if (!counts.has(nid)) counts.set(nid, { policy: 0, configuration: 0, verification: 0, conflicts: 0 });
      const row = counts.get(nid);
      if (role === "policy" || role === "configuration" || role === "verification") row[role] += 1;
      if (e.disputed) row.conflicts += 1;
    });
  });
  const rows = [...counts.entries()]
    .filter(([, r]) => r.policy > 0 || r.conflicts > 0)
    .sort((a, b) => (b[1].conflicts - a[1].conflicts) || (b[1].policy - a[1].policy) || a[0].localeCompare(b[0]))
    .slice(0, 15);
  if (!rows.length) return null;
  const table = el("table", { class: "data-table" });
  const head = el("tr");
  ["Governed concept", "Policy", "Configured", "Observed", "Conflicts", "Agent"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
  table.appendChild(el("thead")).appendChild(head);
  const body = el("tbody");
  rows.forEach(([nid, r]) => {
    const tr = el("tr");
    const node = state.nodeById.get(nid);
    const link = el("button", { class: "btn-link", type: "button" }, (node && node.label) || nid);
    link.addEventListener("click", () => inspectNode(nid, true));
    tr.appendChild(el("td")).appendChild(link);
    [r.policy, r.configuration, r.verification, r.conflicts].forEach((v) => tr.appendChild(el("td", null, String(v))));
    const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy request");
    copyBtn.addEventListener("click", () => copyAnalysisRequest({
      op: "compare-control",
      concept_id: nid,
      export_fingerprint: graph.summary.export_fingerprint || null,
    }, copyBtn));
    tr.appendChild(el("td")).appendChild(copyBtn);
    body.appendChild(tr);
  });
  table.appendChild(body);
  return table;
}

function kindBars(graph) {
  const counts = new Map();
  graph.nodes.filter((n) => n.type === "source").forEach((n) => counts.set(n.kind || "other", (counts.get(n.kind || "other") || 0) + 1));
  const max = Math.max(1, ...counts.values());
  const list = el("ul", { class: "bar-list" });
  [...counts.entries()].sort((a, b) => b[1] - a[1]).forEach(([kind, n]) => {
    const li = el("li");
    li.appendChild(el("span", { class: "bar-label" }, humanize(kind)));
    const bar = el("span", { class: "bar" });
    bar.style.setProperty("--pct", `${pct(n, max)}%`);
    li.appendChild(bar);
    li.appendChild(el("span", { class: "bar-count" }, n.toLocaleString("en-CA")));
    list.appendChild(li);
  });
  return list;
}

function userQaSection(graph) {
  const items = graph.qa_catalogue || [];
  if (!items.length) return null;
  const wrap = el("div", { class: "cq-grid" });
  items.forEach((q) => {
    const card = el("div", { class: "card" });
    card.appendChild(el("h3", null, `${q.id}: ${q.question}`));
    if (q.answer) card.appendChild(el("p", null, q.answer));
    if (Array.isArray(q.open_gaps) && q.open_gaps.length) {
      card.appendChild(el("p", { class: "hint" }, `Open gaps: ${q.open_gaps.join(" · ")}`));
    }
    if (Array.isArray(q.citations) && q.citations.length) {
      const citRow = el("div", { class: "kv" });
      citRow.appendChild(el("strong", null, "Citations: "));
      q.citations.forEach((cid, i) => {
        if (i) citRow.appendChild(document.createTextNode(", "));
        const b = el("button", { class: "btn-link code", type: "button" }, cid);
        b.addEventListener("click", () => inspectNode(`assertion:${cid}`, true));
        citRow.appendChild(b);
      });
      card.appendChild(citRow);
    }
    const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy request");
    copyBtn.addEventListener("click", () => copyAnalysisRequest({
      op: q.op || "query",
      concept_id: q.query || "",
      export_fingerprint: graph.summary.export_fingerprint || null,
    }, copyBtn));
    const acts = el("div", { class: "actions" });
    acts.appendChild(copyBtn);
    card.appendChild(acts);
    wrap.appendChild(card);
  });
  return wrap;
}

export function renderOverview() {
  const graph = state.graph;
  const root = document.getElementById("view-overview");
  root.textContent = "";
  root.appendChild(banner(graph));
  root.appendChild(kpis(graph));
  const assertions = graph.nodes.filter((n) => n.type === "assertion");
  const validated = assertions.filter((n) => n.review_state === "validated").length;
  const conflictsCount = (graph.summary.conflicts || []).length;
  root.appendChild(el("h2", null, "Coverage and review status"));
  root.appendChild(el("p", { class: "hint" }, `${assertions.length.toLocaleString("en-CA")} source-cited claims · ${conflictsCount.toLocaleString("en-CA")} open conflicts to resolve · ${validated.toLocaleString("en-CA")} human-validated`));
  const qa = userQaSection(graph);
  if (qa) {
    root.appendChild(el("h2", null, "User questions"));
    root.appendChild(qa);
  }
  root.appendChild(el("h2", null, "Ontology competency questions"));
  root.appendChild(cqCards(graph));
  const ready = readinessMatrix(graph);
  if (ready) {
    root.appendChild(el("h2", null, "Guardrail readiness (policy vs configuration vs observation)"));
    root.appendChild(ready);
  }
  if ((graph.summary.conflicts || []).length) {
    root.appendChild(el("h2", null, "Where sources disagree"));
    root.appendChild(conflictTable(graph.summary.conflicts, graph));
  }
  root.appendChild(el("h2", null, "Sources by type"));
  root.appendChild(kindBars(graph));
}
