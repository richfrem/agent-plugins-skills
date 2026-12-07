import { META_TYPES, FAMILY_STYLE, humanize } from "./config.js";
import { state, call } from "./state.js";
import { el, plural, copyAnalysisRequest, shortLabel } from "./util.js";
import { switchTab } from "./tabs.js";
import { inspectNode } from "./inspector.js";
import { familyOf, shapePath } from "./palette.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const pct = (n, d) => (d ? Math.round((1000 * n) / d) / 10 : 0);

function svgEl(tag, attrs = {}, text = null) {
  const node = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([k, v]) => { if (v != null) node.setAttribute(k, String(v)); });
  if (text != null) node.textContent = text;
  return node;
}

function toReview(status) {
  state.review.status = status;
  state.review.page = 0;
  call("review-filters-changed");
  switchTab("review");
}

function openConceptInExplore(node) {
  state.explore.search = node.label || node.id;
  state.explore.showAll = false;
  state.selectedId = node.id;
  call("filters-changed");
  switchTab("explore");
  inspectNode(node.id, false);
}

// Facts the promotion status is built from, so the reasons are counts a reviewer can act on.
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

function conflictTargetId(id) {
  if (state.nodeById.has(id)) return id;
  if (state.nodeById.has(`assertion:${id}`)) return `assertion:${id}`;
  return id;
}

function briefHero(graph) {
  const ov = graph.overview || {};
  const s = graph.summary;
  const b = blockers(graph);
  const sourcesCount = graph.nodes.filter((n) => n.type === "source").length;
  const needsAttention = b.conflicts > 0 || b.stale > 0 || b.blocked > 0;
  const statusLabel = s.promotion_ready
    ? "Ready to promote"
    : needsAttention
      ? `Needs attention (${b.conflicts} open conflicts${b.stale ? `, ${b.stale} stale` : ""})`
      : "Source-cited draft";

  const hero = el("section", { class: "brief-hero" });
  const topRow = el("div", { class: "brief-hero-top" });
  topRow.appendChild(el("h1", { class: "brief-title" }, ov.title || graph.ontology.name || "Knowledge area"));
  const statusBtn = el("button", {
    class: `tag ${s.promotion_ready ? "tag-green" : needsAttention ? "tag-yellow" : "tag-blue"} brief-status-btn`,
    type: "button",
  }, `${humanize(graph.ontology.status || "draft")} · ${sourcesCount.toLocaleString("en-CA")} sources · ${statusLabel}`);
  statusBtn.addEventListener("click", () => toReview(b.conflicts ? "disputed" : "ALL"));
  topRow.appendChild(statusBtn);
  hero.appendChild(topRow);

  const decisions = ov.decisions || "Structured knowledge area linking documented rules, configurations, and verification evidence to support architecture and governance decisions.";
  hero.appendChild(el("p", { class: "brief-lead" }, decisions));

  const actions = el("div", { class: "actions" });
  const exploreBtn = el("button", { class: "btn btn-primary btn-sm", type: "button" }, "Explore graph");
  exploreBtn.addEventListener("click", () => switchTab("explore"));
  const reviewBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Review findings");
  reviewBtn.addEventListener("click", () => toReview(b.conflicts ? "disputed" : "ALL"));
  actions.append(exploreBtn, reviewBtn);
  hero.appendChild(actions);
  return hero;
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
      label: "Documented & connected",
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
  sec.appendChild(el("h2", null, "Executive summary"));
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

function whatIsOntologySection() {
  const sec = el("section", { class: "brief-section" });
  sec.appendChild(el("h2", null, "What is an ontology?"));
  const split = el("div", { class: "brief-split" });
  const copy = el("div", { class: "brief-copy" });
  copy.appendChild(el("p", { class: "brief-intro" }, "An ontology is a shared model of what exists, what it means, how it connects, and what can happen under defined rules."));
  copy.appendChild(el("p", { class: "brief-intro" }, "It supplies canonical terms and shapes so the knowledge graph can link specific claims back to verbatim quotes, Git revisions, and review decisions."));
  split.appendChild(copy);

  const fig = el("figure", { class: "brief-figure card" });
  const svg = svgEl("svg", { viewBox: "0 0 760 205", class: "brief-svg", role: "img", "aria-label": "Diagram showing how Ontology terms, Knowledge Graph claims, and Evidence sources connect." });

  const cols = [
    { x: 16, w: 224, title: "1. Ontology (shared terms)", sub: "Canonical types & rules" },
    { x: 268, w: 224, title: "2. Knowledge graph (claims)", sub: "Typed, traceable links" },
    { x: 520, w: 224, title: "3. Evidence sources", sub: "Verbatim quotes & revisions" },
  ];
  cols.forEach((c) => {
    svg.appendChild(svgEl("rect", { x: c.x, y: 12, width: c.w, height: 180, rx: 6, fill: "var(--color-surface-default)", stroke: "var(--color-border-dark)", "stroke-width": 1.2 }));
    svg.appendChild(svgEl("text", { x: c.x + 12, y: 34, class: "svg-title" }, c.title));
    svg.appendChild(svgEl("text", { x: c.x + 12, y: 50, class: "svg-sub" }, c.sub));
  });

  // Column 1: graph legend shapes matching palette.js
  [["resource", "Resource", 82], ["capability", "Capability / action", 114], ["policy", "Policy / guard", 146], ["domain", "Initiative / domain", 174]].forEach(([type, lbl, cy]) => {
    const st = FAMILY_STYLE[familyOf(type)];
    const g = svgEl("g", { transform: `translate(38,${cy})` });
    g.appendChild(svgEl("path", { d: shapePath(st.shape, 200), fill: `var(${st.fill})`, stroke: `var(${st.stroke})`, "stroke-width": 1.5 }));
    svg.appendChild(g);
    svg.appendChild(svgEl("text", { x: 56, y: cy + 4, class: "svg-label" }, lbl));
  });

  // Column 2: connected claims
  const pStyle = FAMILY_STYLE.policy;
  const rStyle = FAMILY_STYLE.resource;
  svg.appendChild(svgEl("line", { x1: 318, y1: 92, x2: 432, y2: 92, stroke: "var(--color-border-dark)", "stroke-width": 2 }));
  svg.appendChild(svgEl("text", { x: 375, y: 84, "text-anchor": "middle", class: "svg-edge" }, "constrains"));
  svg.appendChild(svgEl("line", { x1: 318, y1: 154, x2: 432, y2: 154, stroke: "var(--color-danger)", "stroke-width": 2, "stroke-dasharray": "5,3" }));
  svg.appendChild(svgEl("text", { x: 375, y: 146, "text-anchor": "middle", class: "svg-edge-danger" }, "disputed"));
  [[318, 92, pStyle, "Policy"], [432, 92, rStyle, "Resource"], [318, 154, pStyle, "Rule A"], [432, 154, rStyle, "Config B"]].forEach(([cx, cy, st, lbl]) => {
    const g = svgEl("g", { transform: `translate(${cx},${cy})` });
    g.appendChild(svgEl("path", { d: shapePath(st.shape, 260), fill: `var(${st.fill})`, stroke: `var(${st.stroke})`, "stroke-width": 1.5 }));
    svg.appendChild(g);
    svg.appendChild(svgEl("text", { x: cx, y: cy + 22, "text-anchor": "middle", class: "svg-label" }, lbl));
  });

  // Column 3: evidence sources
  ["Docs & policies (rev, quote)", "Code & config repos", "Skills & runtime records"].forEach((txt, i) => {
    const y = 70 + i * 40;
    svg.appendChild(svgEl("rect", { x: 536, y, width: 192, height: 28, rx: 4, fill: "var(--color-surface-white)", stroke: "var(--color-border-dark)", "stroke-width": 1 }));
    svg.appendChild(svgEl("text", { x: 546, y: y + 18, class: "svg-label" }, txt));
  });

  fig.appendChild(svg);
  fig.appendChild(el("figcaption", { class: "hint" }, "Shapes and colors match the Explore graph: circles are resources, squares are capabilities, diamonds are policies/guards, triangles are domains, and dashed red lines mark disputed claims."));
  split.appendChild(fig);
  sec.appendChild(split);
  return sec;
}

function researchMethodSection(graph) {
  const sec = el("section", { class: "brief-section" });
  sec.appendChild(el("h2", null, "How this research was conducted"));
  const s = graph.summary;
  const prov = s.provenance || {};
  const sources = graph.nodes.filter((n) => n.type === "source");
  const assertions = graph.nodes.filter((n) => n.type === "assertion");
  const validated = assertions.filter((n) => n.review_state === "validated").length;
  const parserCount = prov.parser_extracted || 0;
  const agentCount = prov.agent_proposed || Math.max(0, assertions.length - parserCount);

  const wfFig = el("figure", { class: "brief-figure card" });
  const wfSvg = svgEl("svg", { viewBox: "0 0 760 112", class: "brief-svg", role: "img", "aria-label": "Research workflow pipeline from Sources to Script Extraction, Agent Synthesis, and Human Review." });
  const stages = [
    ["1. Sources", `${sources.length.toLocaleString("en-CA")} files & URLs`, "--color-surface-default", "--color-border-dark"],
    ["2. Script extraction", `${parserCount.toLocaleString("en-CA")} parser claims`, "--color-info-bg", "--color-brand-primary"],
    ["3. Agent synthesis", `${agentCount.toLocaleString("en-CA")} proposed claims`, "--color-info-bg", "--color-info"],
    ["4. Human review", `${validated.toLocaleString("en-CA")} validated · ${(s.conflicts || []).length} conflicts`, (s.conflicts || []).length ? "--color-warning-bg" : "--color-success-bg", (s.conflicts || []).length ? "--color-warning" : "--color-success"],
  ];
  stages.forEach(([title, sub, fill, stroke], idx) => {
    const x = 12 + idx * 190;
    wfSvg.appendChild(svgEl("rect", { x, y: 14, width: 166, height: 74, rx: 6, fill: `var(${fill})`, stroke: `var(${stroke})`, "stroke-width": 1.5 }));
    wfSvg.appendChild(svgEl("text", { x: x + 12, y: 42, class: "svg-title" }, title));
    wfSvg.appendChild(svgEl("text", { x: x + 12, y: 64, class: "svg-label" }, sub));
    if (idx < 3) {
      const ax = x + 166;
      wfSvg.appendChild(svgEl("line", { x1: ax + 2, y1: 51, x2: ax + 20, y2: 51, stroke: "var(--color-border-dark)", "stroke-width": 1.8 }));
      wfSvg.appendChild(svgEl("polygon", { points: `${ax + 16},46 ${ax + 24},51 ${ax + 16},56`, fill: "var(--color-border-dark)" }));
    }
  });
  wfFig.appendChild(wfSvg);
  wfFig.appendChild(el("figcaption", { class: "hint" }, "Every claim preserves its extraction method, source revision, and human review state."));
  sec.appendChild(wfFig);

  const steps = [
    ["1. Sources inventoried", `${sources.length.toLocaleString("en-CA")} sources`, "Docs, code/config repos, skills, and runtime records registered with Git revisions or content hashes."],
    ["2. Script extraction", `${parserCount.toLocaleString("en-CA")} parser claims`, "Deterministic scripts extract structured resources and verify every quote verbatim against the source file."],
    ["3. Agent synthesis", `${agentCount.toLocaleString("en-CA")} proposed claims`, `Linked across policy (${(prov.policy || 0).toLocaleString("en-CA")}), configuration (${(prov.configuration || 0).toLocaleString("en-CA")}), and observation (${(prov.observation || 0).toLocaleString("en-CA")}).`],
    ["4. Human review & limits", `${validated.toLocaleString("en-CA")} validated`, `${(s.conflicts || []).length} open conflicts and ${s.stale_assertions_count || 0} stale claims remain queued for SME review.`],
  ];
  const grid = el("div", { class: "brief-grid" });
  steps.forEach(([title, metric, desc]) => {
    const c = el("div", { class: "card brief-card" });
    c.appendChild(el("p", { class: "kpi-label" }, title));
    c.appendChild(el("p", { class: "brief-metric" }, metric));
    c.appendChild(el("p", { class: "hint" }, desc));
    grid.appendChild(c);
  });
  sec.appendChild(grid);
  return sec;
}

function pickFeaturedConcept(graph) {
  const pref = graph.overview && graph.overview.featured_concept;
  if (pref && state.nodeById.has(pref)) return state.nodeById.get(pref);
  const concepts = graph.nodes.filter((n) => !META_TYPES.has(n.type));
  return [...concepts].sort((a, b) => (b.disputed ? 1 : 0) - (a.disputed ? 1 : 0) || (b.concept_degree || 0) - (a.concept_degree || 0))[0] || null;
}

function edgeLane(edge) {
  const asn = state.nodeById.get(`assertion:${edge.assertion_id}`);
  const refs = (asn && asn.evidence_refs) || edge.evidence_refs || [];
  const srcText = refs.map((r) => {
    const src = state.nodeById.get(`source:${r.source_id}`);
    return `${r.source_id || ""} ${(src && src.locator) || ""} ${(src && src.kind) || ""}`.toLowerCase();
  }).join(" ");
  const role = edge.authority_role || "";
  if (role === "observation" || role === "verification") return "observation";
  if (role === "configuration") return "configuration";
  if (srcText.includes("learn.microsoft.com") || srcText.includes("microsoft_learn") || role === "guidance") return "reference";
  if (role === "policy") return "policy";
  return "reference";
}

function workedExampleSection(graph) {
  const center = pickFeaturedConcept(graph);
  if (!center) return null;
  const sec = el("section", { class: "brief-section" });
  const centerLabel = shortLabel(center, 36).replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2");
  sec.appendChild(el("h2", null, `Worked example: ${centerLabel}`));
  const caption = (graph.overview && graph.overview.featured_caption)
    || `Actual workspace claims around ${centerLabel}, separated by reference guidance, policy requirements, declared configuration, and observed verification.`;
  sec.appendChild(el("p", { class: "brief-intro" }, caption));

  const customLanes = (graph.overview && graph.overview.worked_lanes) || {};
  const lanes = [
    { key: "reference", title: customLanes.reference || "Reference / Docs", x: 16, y: 16, side: "left" },
    { key: "policy", title: customLanes.policy || "Policy / Required", x: 16, y: 158, side: "left" },
    { key: "configuration", title: customLanes.configuration || "Configured / Declared", x: 544, y: 16, side: "right" },
    { key: "observation", title: customLanes.observation || "Observed / Verified", x: 544, y: 158, side: "right" },
  ];

  const relEdges = graph.edges.filter((e) => e.direct_concept_edge && (e.source === center.id || e.target === center.id));
  const sortedEdges = [...relEdges].sort((a, b) => (b.disputed ? 1 : 0) - (a.disputed ? 1 : 0));
  const byLane = new Map();
  const seenNodes = new Set();
  sortedEdges.forEach((e) => {
    const laneKey = edgeLane(e);
    const otherId = e.source === center.id ? e.target : e.source;
    const other = state.nodeById.get(otherId);
    if (!other || other.id === center.id || byLane.has(laneKey) || seenNodes.has(other.id)) return;
    byLane.set(laneKey, { edge: e, node: other });
    seenNodes.add(other.id);
  });

  const fig = el("figure", { class: "brief-figure card" });
  const svg = svgEl("svg", { viewBox: "0 0 780 286", class: "brief-svg", role: "img", "aria-label": `Worked example diagram for ${centerLabel} comparing four evidence lanes.` });
  const cx = 390;
  const cy = 143;

  lanes.forEach((lane) => {
    const item = byLane.get(lane.key);
    const boxW = 220;
    const boxH = 112;
    const edgeX = lane.side === "left" ? lane.x + boxW : lane.x;
    const edgeY = lane.y + boxH / 2;
    const cAttachX = lane.side === "left" ? cx - 44 : cx + 44;

    if (item) {
      const e = item.edge;
      const isDisputed = Boolean(e.disputed || e.type === "contradicts");
      const unreviewed = (state.nodeById.get(`assertion:${e.assertion_id}`) || {}).review_state === "unreviewed";
      svg.appendChild(svgEl("line", {
        x1: edgeX, y1: edgeY, x2: cAttachX, y2: cy,
        stroke: isDisputed ? "var(--color-danger)" : "var(--color-border-dark)",
        "stroke-width": 2,
        "stroke-dasharray": isDisputed ? "5,3" : null,
      }));
      svg.appendChild(svgEl("rect", {
        x: lane.x, y: lane.y, width: boxW, height: boxH, rx: 6,
        fill: isDisputed ? "var(--color-danger-bg)" : "var(--color-surface-default)",
        stroke: isDisputed ? "var(--color-danger)" : "var(--color-border-dark)",
        "stroke-width": isDisputed ? 1.6 : 1.2,
      }));
      svg.appendChild(svgEl("text", { x: lane.x + 12, y: lane.y + 22, class: "svg-title" }, lane.title));

      const st = FAMILY_STYLE[familyOf(item.node.type)];
      const ng = svgEl("g", { transform: `translate(${lane.x + 24},${lane.y + 52})`, class: "svg-clickable", tabindex: "0" });
      ng.appendChild(svgEl("path", { d: shapePath(st.shape, 200), fill: `var(${st.fill})`, stroke: `var(${isDisputed ? "--color-danger" : st.stroke})`, "stroke-width": 1.6 }));
      ng.addEventListener("click", () => inspectNode(item.node.id, true));
      svg.appendChild(ng);

      const nLbl = shortLabel(item.node, 24).replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2");
      svg.appendChild(svgEl("text", { x: lane.x + 40, y: lane.y + 56, class: "svg-label" }, nLbl));
      const stateLabel = isDisputed ? `${humanize(e.type)} · Disputed` : `${humanize(e.type)}${unreviewed ? " · Unreviewed" : ""}`;
      svg.appendChild(svgEl("text", { x: lane.x + 12, y: lane.y + 92, class: isDisputed ? "svg-edge-danger" : "svg-sub" }, stateLabel));
    } else {
      svg.appendChild(svgEl("line", {
        x1: edgeX, y1: edgeY, x2: cAttachX, y2: cy,
        stroke: "var(--color-border-dark)", "stroke-width": 1.2, "stroke-dasharray": "3,4",
      }));
      svg.appendChild(svgEl("rect", {
        x: lane.x, y: lane.y, width: boxW, height: boxH, rx: 6,
        fill: "var(--color-surface-white)", stroke: "var(--color-border-dark)",
        "stroke-width": 1.2, "stroke-dasharray": "4,3",
      }));
      svg.appendChild(svgEl("text", { x: lane.x + 12, y: lane.y + 22, class: "svg-title" }, lane.title));
      svg.appendChild(svgEl("text", { x: lane.x + 12, y: lane.y + 58, class: "svg-sub" }, "No source or observation recorded"));
      svg.appendChild(svgEl("text", { x: lane.x + 12, y: lane.y + 82, class: "svg-edge-danger" }, "Gap: unverified in live env"));
    }
  });

  const cStyle = FAMILY_STYLE[familyOf(center.type)];
  const cg = svgEl("g", { transform: `translate(${cx},${cy})`, class: "svg-clickable", tabindex: "0" });
  cg.appendChild(svgEl("path", { d: shapePath(cStyle.shape, 760), fill: `var(${cStyle.fill})`, stroke: `var(${cStyle.stroke})`, "stroke-width": 2.5 }));
  cg.addEventListener("click", () => inspectNode(center.id, true));
  svg.appendChild(cg);
  svg.appendChild(svgEl("text", { x: cx, y: cy + 32, "text-anchor": "middle", class: "svg-title" }, centerLabel));

  fig.appendChild(svg);
  fig.appendChild(el("figcaption", { class: "hint" }, "Click any shape to inspect its claims and citations. Dashed red borders mark disputed claims; dashed empty boxes mark missing evidence."));
  const acts = el("div", { class: "actions" });
  const inspBtn = el("button", { class: "btn btn-primary btn-sm", type: "button" }, `Inspect ${centerLabel}`);
  inspBtn.addEventListener("click", () => inspectNode(center.id, true));
  const expBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Open in Explore graph");
  expBtn.addEventListener("click", () => openConceptInExplore(center));
  acts.append(inspBtn, expBtn);
  fig.appendChild(acts);
  sec.appendChild(fig);
  return sec;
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
  const root = document.getElementById("view-overview");
  root.textContent = "";
  root.appendChild(briefHero(graph));
  root.appendChild(executiveSummarySection(graph));
  const worked = workedExampleSection(graph);
  if (worked) root.appendChild(worked);
  root.appendChild(whatIsOntologySection());
  root.appendChild(researchMethodSection(graph));

  const qa = userQaSection(graph);
  if (qa) {
    root.appendChild(el("h2", null, "What this helps answer"));
    root.appendChild(qa);
  }
  root.appendChild(el("h2", null, "Knowledge coverage & competency questions"));
  root.appendChild(kpis(graph));
  root.appendChild(cqCards(graph));
  root.appendChild(el("h2", null, "Sources by type"));
  root.appendChild(kindBars(graph));

  const ready = readinessMatrix(graph);
  if (ready) {
    root.appendChild(el("h2", null, "Guardrail readiness (policy vs configuration vs observation)"));
    root.appendChild(ready);
  }
  if ((graph.summary.conflicts || []).length) {
    const det = el("details", { class: "brief-section" });
    det.appendChild(el("summary", null, `Open disagreements (${graph.summary.conflicts.length}) — resolve in Review queue`));
    const tbl = el("table", { class: "data-table" });
    const head = el("tr");
    ["What disagrees", "Claim A", "Claim B"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
    tbl.appendChild(el("thead")).appendChild(head);
    const body = el("tbody");
    graph.summary.conflicts.forEach((c) => {
      const tr = el("tr");
      tr.appendChild(el("td", null, c.message));
      [c.assertion_id, c.target_id].forEach((id) => {
        const b = el("button", { class: "btn-link code", type: "button" }, id);
        b.addEventListener("click", () => inspectNode(conflictTargetId(id), true));
        tr.appendChild(el("td")).appendChild(b);
      });
      body.appendChild(tr);
    });
    tbl.appendChild(body);
    det.appendChild(tbl);
    root.appendChild(det);
  }
}
