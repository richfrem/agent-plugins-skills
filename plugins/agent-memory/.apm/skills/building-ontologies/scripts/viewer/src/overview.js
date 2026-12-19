import { META_TYPES, humanize } from "./config.js";
import { state, call } from "./state.js";
import { el, plural, copyAnalysisRequest, shortLabel, displayLabel } from "./util.js";
import { switchTab } from "./tabs.js";
import { inspectNode } from "./inspector.js";
import { renderLearn } from "./learn.js";
import { introText, svgEl } from "./intro.js";

// First page. Order: what this report is (hero), where this one stands and key findings. The learning
// material and the worked example live in the "Learn ontologies" view (learn.js). Counts come from `summary.counts`.

const pct = (n, d) => (d ? Math.round((1000 * n) / d) / 10 : 0);
const num = (n) => Number(n || 0).toLocaleString("en-CA");

function toReview(status) {
  Object.assign(state.review, { status, cq: "ALL", type: "ALL", page: 0, sort: "risk", dir: "desc" });
  call("review-filters-changed");
  switchTab("review");
}

function openInGraph(nodeId) {
  const node = state.nodeById.get(nodeId);
  Object.assign(state.explore, { search: node ? displayLabel(node) : "", showAll: false });
  state.selectedId = nodeId;
  call("filters-changed");
  switchTab("explore");
  inspectNode(nodeId, false);
}

function conflictTargetId(id) {
  if (state.nodeById.has(id)) return id;
  if (state.nodeById.has(`assertion:${id}`)) return `assertion:${id}`;
  return id;
}

// Hero: what this report is, in one breath, with the four numbers that size it.
// Stylised elephant with a pointer to each part and the guess made from it. Shapes only; colours come from CSS.
function elephantFigure(a) {
  const svg = svgEl("svg", { viewBox: "0 0 620 250", class: "ix-elephant", role: "img", "aria-label": a.alt || a.lead || a.title });
  const shape = (tag, attrs) => svg.appendChild(svgEl(tag, { class: "ix-eleph-body", ...attrs }));
  [185, 222, 290, 327].forEach((x) => shape("rect", { x, y: 150, width: 26, height: 70, rx: 6 })); // legs first, body covers their tops
  shape("ellipse", { cx: 260, cy: 120, rx: 110, ry: 60 });
  shape("circle", { cx: 378, cy: 104, r: 42 });
  shape("ellipse", { cx: 356, cy: 102, rx: 22, ry: 32, class: "ix-eleph-ear" });
  svg.appendChild(svgEl("path", { d: "M410,122 C430,150 416,182 430,212", class: "ix-eleph-line ix-eleph-trunk" }));
  svg.appendChild(svgEl("path", { d: "M398,134 Q426,150 446,140", class: "ix-eleph-line ix-eleph-tusk" }));
  svg.appendChild(svgEl("path", { d: "M152,104 Q132,140 126,176", class: "ix-eleph-line" }));
  svg.appendChild(svgEl("circle", { cx: 392, cy: 94, r: 3.5, class: "ix-eleph-eye" }));
  // [from x, y on the drawing] -> [pointer end x, y] -> [label x, y, anchor]; ends stop short of the text.
  const spots = {
    Trunk: [430, 212, 462, 226, 468, 232, "start"], Tusk: [446, 140, 476, 146, 482, 151, "start"],
    Leg: [198, 220, 170, 232, 164, 240, "end"], Side: [260, 62, 260, 32, 260, 24, "middle"], Tail: [126, 176, 96, 190, 90, 196, "end"],
  };
  (a.parts || []).forEach(([part, guess], i) => {
    const sp = spots[part] || Object.values(spots)[i % 5];
    svg.appendChild(svgEl("line", { x1: sp[0], y1: sp[1], x2: sp[2], y2: sp[3], class: "ix-eleph-pointer" }));
    svg.appendChild(svgEl("text", { x: sp[4], y: sp[5], "text-anchor": sp[6], class: "ix-eleph-label" }, `${part}: ${guess.replace(/["“”]/g, "").replace(/^It's /, "")}`));
  });
  return svg;
}

// The bundled picture (assets/elephant-analogy.jpg, embedded at build time); the drawn figure is the fallback.
function analogyPicture(a) {
  const tpl = document.getElementById("analogy-image");
  const img = tpl && tpl.content ? tpl.content.querySelector("img") : null;
  if (!img) return elephantFigure(a);
  const pic = img.cloneNode(true);
  pic.setAttribute("alt", a.alt || a.title);
  pic.setAttribute("class", "ix-elephant-img");
  return pic;
}

// Optional analogy under the lead (defaults in intro_text.js; an area can reword or hide it via viewer.intro.analogy).
function analogyBlock(graph) {
  const a = introText(graph).analogy;
  if (!a || !a.title) return null;
  const box = el("aside", { class: "ix-analogy", "aria-labelledby": "ix-analogy-h" });
  box.appendChild(el("h2", { id: "ix-analogy-h" }, a.title));
  if (a.lead) box.appendChild(el("p", null, a.lead));
  const tpl = document.getElementById("analogy-image");
  const hasPicture = a.picture !== false && tpl && tpl.content && tpl.content.querySelector("img");
  if (hasPicture) box.appendChild(analogyPicture(a)); // the picture names each part itself
  else if (Array.isArray(a.parts) && a.parts.length) {
    const ul = el("ul", { class: "ix-analogy-parts" });
    a.parts.forEach(([part, guess]) => {
      const li = el("li");
      li.appendChild(el("strong", null, part));
      li.appendChild(el("span", null, guess));
      ul.appendChild(li);
    });
    box.appendChild(ul);
    if (a.picture !== false) box.appendChild(elephantFigure(a));
  }
  if (a.point) box.appendChild(el("p", null, a.point));
  if (a.link) {
    const go = el("button", { type: "button", class: "btn-link" }, a.link);
    go.addEventListener("click", () => { state.learnNode = "ontology"; renderLearn(graph, { openInGraph }); switchTab("learn"); });
    box.appendChild(go);
  }
  return box;
}

function hero(graph) {
  const o = graph.ontology || {};
  const ov = graph.overview || {};
  const c = graph.summary.counts || {};
  const sec = el("section", { class: "ix-hero", "aria-labelledby": "page-title" });
  sec.appendChild(el("p", { class: "ix-eyebrow" }, `Ontology review · ${humanize(o.status || "draft")} · Version ${o.version || "0"}`));
  sec.appendChild(el("h1", { id: "page-title" }, ov.title || o.name || "Knowledge area"));
  sec.appendChild(el("p", { class: "ix-lead" }, ov.decisions || "A map of what is known about this subject, built from its sources."));
  sec.appendChild(el("p", null, "Every statement in this report links back to the source and the quote it came from, so you can check it."));
  const an = analogyBlock(graph);
  if (an) sec.appendChild(an);
  const stats = el("ul", { class: "ix-stats", "aria-label": "Size of this ontology" });
  [["concepts", "concepts"], ["links", "links between them"], ["claims", "source-cited claims"], ["sources", "sources"]].forEach(([k, label]) => {
    const li = el("li");
    li.appendChild(el("span", { class: "ix-stat-num" }, num(c[k])));
    li.appendChild(el("span", { class: "ix-stat-label" }, label));
    stats.appendChild(li);
  });
  sec.appendChild(stats);
  const acts = el("div", { class: "actions" });
  const start = el("button", { class: "btn btn-primary", type: "button" }, "What is an ontology?");
  start.addEventListener("click", () => { state.learnNode = "ontology"; renderLearn(graph, { openInGraph }); switchTab("learn"); });
  const explore = el("button", { class: "btn btn-outline", type: "button" }, "Explore the graph");
  explore.addEventListener("click", () => switchTab("explore"));
  const review = el("button", { class: "btn btn-outline", type: "button" }, "Open the review queue");
  review.addEventListener("click", () => toReview("actionable"));
  acts.append(start, explore, review);
  sec.appendChild(acts);
  return sec;
}

// Where it stands: what gates promotion (model elements) kept apart from the claims backlog.
function standing(graph) {
  const c = graph.summary.counts || {};
  const ready = Boolean(graph.summary.promotion_ready);
  const sec = el("section", { class: "brief-section", "aria-labelledby": "ix-standing-h" });
  sec.appendChild(el("h2", { id: "ix-standing-h" }, "Where this ontology stands"));
  const box = el("div", { class: `alert ${ready ? "alert-success" : "alert-warning"}`, role: "status" });
  box.appendChild(el("h3", null, ready ? "Ready to promote" : "Draft: not ready to promote yet"));
  if (!ready) {
    const list = el("ul");
    [
      [c.gating_elements, (n) => `${plural(n, "model element")} need an expert decision before promotion`, "gating"],
      [c.conflicts, (n) => `${plural(n, "conflict")} between sources`, "conflict"],
      [c.stale_claims, (n) => `${plural(n, "claim")} cite a source that has changed`, "needs_re_review"],
      [c.blocked, (n) => `${plural(n, "item")} blocked`, "blocked"],
    ].forEach(([n, text, status]) => {
      if (!n) return;
      const li = el("li");
      const b = el("button", { class: "btn-link", type: "button" }, text(n));
      b.addEventListener("click", () => toReview(status));
      li.appendChild(b);
      list.appendChild(li);
    });
    box.appendChild(list);
  }
  sec.appendChild(box);
  const label = `${num(c.claims_validated)} of ${num(c.claims)} claims validated by an expert (${pct(c.claims_validated, c.claims)}%)`;
  const bar = el("div", { class: "progress-bar", role: "progressbar", "aria-label": "Claims validated", "aria-valuemin": 0, "aria-valuemax": c.claims || 0, "aria-valuenow": c.claims_validated || 0, "aria-valuetext": label });
  const fill = el("div", { class: "progress-fill" });
  fill.style.setProperty("--pct", `${Math.max(pct(c.claims_validated, c.claims), c.claims_validated ? 0.5 : 0)}%`);
  bar.appendChild(fill);
  sec.appendChild(bar);
  sec.appendChild(el("p", { class: "hint" }, `${label}. Claims are the review backlog; they do not block promotion.`));
  return sec;
}

const FINDING_BADGE = {
  scope: "tag-blue",
  documented: "tag-blue",
  configured: "tag-green",
  observed: "tag-green",
  human_reviewed: "tag-green",
  unresolved: "tag-red",
};

function defaultFindings(graph) {
  const concepts = graph.nodes.filter((n) => !META_TYPES.has(n.type));
  const sources = graph.nodes.filter((n) => n.type === "source");
  const assertions = graph.nodes.filter((n) => n.type === "assertion");
  const topConcept = [...concepts].sort((a, b) => (b.concept_degree || 0) - (a.concept_degree || 0))[0];
  const firstConflict = (graph.summary.conflicts || [])[0];
  const out = [{
    kind: "scope",
    label: "Scope",
    text: `Covers ${sources.length.toLocaleString("en-CA")} sources, ${concepts.length.toLocaleString("en-CA")} concepts, and ${assertions.length.toLocaleString("en-CA")} source-cited claims.`,
    target_id: topConcept ? topConcept.id : null,
    link_label: topConcept ? `Inspect ${shortLabel(topConcept, 28)}` : null,
  }];
  if (topConcept) {
    out.push({
      kind: "documented",
      label: "Most connected concept",
      text: `${shortLabel(topConcept, 40)} is the most connected concept (${topConcept.concept_degree || 0} linked concepts).`,
      target_id: topConcept.id,
      link_label: "View concept evidence",
    });
  }
  if (firstConflict) {
    out.push({
      kind: "unresolved",
      label: "Unresolved question",
      text: firstConflict.message,
      target_id: conflictTargetId(firstConflict.assertion_id),
      link_label: "Inspect conflict",
    });
  }
  return out;
}

function executiveSummarySection(graph) {
  const sec = el("section", { class: "brief-section" });
  sec.appendChild(el("h2", null, "Key findings"));
  const findings = (graph.overview && Array.isArray(graph.overview.findings) && graph.overview.findings.length)
    ? graph.overview.findings
    : defaultFindings(graph);
  const grid = el("div", { class: "brief-grid" });
  findings.forEach((f) => {
    const card = el("div", { class: "card brief-card" });
    card.appendChild(el("span", { class: `tag ${FINDING_BADGE[f.kind] || "tag-blue"}` }, f.label || humanize(f.kind || "finding")));
    card.appendChild(el("p", { class: "brief-card-text" }, f.text));
    if (f.target_id && state.nodeById.has(conflictTargetId(f.target_id))) {
      const btn = el("button", { class: "btn-link", type: "button" }, f.link_label || "View evidence");
      btn.addEventListener("click", () => inspectNode(conflictTargetId(f.target_id), true));
      card.appendChild(btn);
    }
    grid.appendChild(card);
  });
  sec.appendChild(grid);
  return sec;
}

function cqCards(graph) {
  const wrap = el("div", { class: "cq-grid" });
  (graph.summary.cq_coverage || []).forEach((row) => {
    const ids = row.assertion_ids || [];
    const done = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).review_state === "validated").length;
    const disputed = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).disputed).length;
    const card = el("div", { class: "card" });
    card.appendChild(el("h4", null, `${row.id}: ${row.question}`));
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
    const link = el("button", { class: "btn-link", type: "button" }, (node && displayLabel(node)) || nid);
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
    card.appendChild(el("h4", null, `${q.id}: ${q.question}`));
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
        b.addEventListener("click", () => inspectNode(conflictTargetId(cid), true));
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
  const overviewRoot = document.getElementById("view-overview");
  const questionsRoot = document.getElementById("view-questions");
  overviewRoot.textContent = "";
  questionsRoot.textContent = "";

  overviewRoot.appendChild(hero(graph));
  overviewRoot.appendChild(standing(graph));
  overviewRoot.appendChild(executiveSummarySection(graph));

  renderLearn(graph, { openInGraph });

  questionsRoot.appendChild(el("h2", null, "Questions this ontology answers"));
  const qa = userQaSection(graph);
  if (qa) {
    questionsRoot.appendChild(el("h3", null, "Questions people have asked"));
    questionsRoot.appendChild(qa);
  }
  questionsRoot.appendChild(el("h3", null, "Questions it was built to answer"));
  questionsRoot.appendChild(cqCards(graph));

  questionsRoot.appendChild(el("h2", null, "Sources & evidence coverage"));
  questionsRoot.appendChild(el("h3", null, "Sources by type"));
  questionsRoot.appendChild(kindBars(graph));
  const readyTable = readinessMatrix(graph);
  if (readyTable) {
    questionsRoot.appendChild(el("h3", null, "How each governed concept is evidenced"));
    questionsRoot.appendChild(readyTable);
  }
  if ((graph.summary.conflicts || []).length) {
    questionsRoot.appendChild(el("h3", null, `Open conflicts (${graph.summary.conflicts.length})`));
    const tbl = el("table", { class: "data-table" });
    const head = el("tr");
    ["What disagrees", "Claim A", "Claim B"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
    tbl.appendChild(el("thead")).appendChild(head);
    const body = el("tbody");
    graph.summary.conflicts.forEach((cf) => {
      const tr = el("tr");
      tr.appendChild(el("td", null, cf.message));
      [cf.assertion_id, cf.target_id].forEach((id) => {
        const node = state.nodeById.get(conflictTargetId(id));
        const b = el("button", { class: "btn-link", type: "button", title: id }, node ? displayLabel(node, 80) : id);
        b.addEventListener("click", () => inspectNode(conflictTargetId(id), true));
        tr.appendChild(el("td")).appendChild(b);
      });
      body.appendChild(tr);
    });
    tbl.appendChild(body);
    questionsRoot.appendChild(tbl);
  }
}
