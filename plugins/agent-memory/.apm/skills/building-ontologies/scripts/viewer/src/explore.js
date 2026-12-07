import { select } from "d3-selection";
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from "d3-force";
import { zoom, zoomIdentity } from "d3-zoom";
import { drag } from "d3-drag";
import { scaleSqrt } from "d3-scale";
import { META_TYPES, LENSES, DEFAULT_TOP_N, LARGE_GRAPH, HUB_LABELS, LABEL_ZOOM, LIST_GROUP_PAGE, FAMILY_STYLE, humanize } from "./config.js";
import { state, call, on, writeHash } from "./state.js";
import { el, shortLabel, hashPos, plural } from "./util.js";
import { token, familyOf, styleOf, shapePath, shapeIcon } from "./palette.js";
import { computeSubgraph, limitToTop, keepFamilies, edgesAmong, searchConcepts } from "./graphdata.js";
import { renderChipGroup } from "./chips.js";
import { inspectNode, inspectEdge, clearInspector } from "./inspector.js";

const positions = new Map(); // node id -> {x, y}, so filters do not reshuffle the layout
let lastSignature = "";
let lastTransform = null;
let zoomBehavior = null;
let applyHighlight = () => {};
let fitCurrent = () => {};
let focusSelected = () => {};
let stepZoom = () => {};
let currentZoomK = 1;
let lastSub = null;
const listShown = new Map(); // family -> how many rows are shown

const $ = (id) => document.getElementById(id);

function fillSelects(graph) {
  const cq = $("cq-select");
  cq.appendChild(el("option", { value: "ALL" }, "All questions"));
  graph.nodes.filter((n) => n.type === "competency_question").forEach((n) => cq.appendChild(el("option", { value: n.id }, n.label)));
  const type = $("type-filter");
  type.appendChild(el("option", { value: "ALL" }, "All types"));
  [...new Set(graph.nodes.filter((n) => n.type !== "competency_question").map((n) => n.type))].sort()
    .forEach((t) => type.appendChild(el("option", { value: t }, humanize(t))));
  const review = $("review-filter");
  [["ALL", "All statuses"], ["unreviewed", "Unreviewed"], ["validated", "Validated"], ["corrected", "Corrected"],
    ["rejected", "Rejected"], ["needs_re_review", "Needs re-review"], ["disputed", "Disputed"]]
    .forEach(([v, t]) => review.appendChild(el("option", { value: v }, t)));
  const top = graph.nodes.filter((n) => !META_TYPES.has(n.type)).sort((a, b) => (b.concept_degree || 0) - (a.concept_degree || 0)).slice(0, 3);
  $("concept-search").placeholder = top.length ? `For example: ${top.map((n) => shortLabel(n, 24)).join(", ")}` : "";
}

function syncSelects() {
  const f = state.explore;
  renderLensChips();
  $("cq-select").value = f.cq;
  $("type-filter").value = f.type;
  $("review-filter").value = f.review;
  $("concept-search").value = f.search;
}

function readSelects() {
  const f = state.explore;
  f.cq = $("cq-select").value;
  f.type = $("type-filter").value;
  f.review = $("review-filter").value;
  f.search = $("concept-search").value;
}

function currentSubgraph() {
  const f = state.explore;
  const sub = computeSubgraph(state.graph, f);
  const listNodes = keepFamilies(sub.nodes, f.families);
  const total = listNodes.length;
  const unfiltered = !sub.queryActive && f.cq === "ALL" && f.type === "ALL" && f.review === "ALL";
  const limited = unfiltered && !f.showAll && listNodes.length > DEFAULT_TOP_N;
  const graphNodes = limited ? limitToTop(state.graph, listNodes, DEFAULT_TOP_N, state.selectedId) : listNodes;
  return { ...sub, nodes: graphNodes, listNodes, edges: edgesAmong(state.graph, graphNodes, sub.includeMeta), total, limited };
}

function renderChips() {
  const f = state.explore;
  const chips = $("filter-chips");
  chips.textContent = "";
  [["lens", f.lenses.size > 0, `Perspective: ${[...f.lenses].map((k) => (LENSES.find((l) => l.key === k) || {}).label).join(", ")}`],
    ["families", f.families.size > 0, `Show: ${[...f.families].map((k) => FAMILY_STYLE[k] && FAMILY_STYLE[k].label).join(", ")}`],
    ["cq", f.cq !== "ALL", `Question: ${(state.nodeById.get(f.cq) || {}).label || f.cq}`],
    ["type", f.type !== "ALL", `Type: ${humanize(f.type)}`],
    ["review", f.review !== "ALL", `Status: ${humanize(f.review)}`],
    ["search", Boolean(f.search.trim()), `Search: ${f.search.trim()}`]].forEach(([key, active, text]) => {
    if (!active) return;
    const b = el("button", { class: "chip", type: "button", "aria-label": `Remove filter ${text}` }, `${text} ×`);
    b.addEventListener("click", () => { if (key === "lens") f.lenses.clear(); else if (key === "families") f.families.clear(); else f[key] = key === "search" ? "" : "ALL"; filtersChanged(); });
    chips.appendChild(b);
  });
}

function renderLensChips() {
  renderChipGroup($("lens-chips"), LENSES.filter((l) => l.key !== "concepts").map((l) => ({ key: l.key, label: l.label })),
    state.explore.lenses, () => renderExplorer(), { allLabel: "All concepts", label: "Perspective" });
}

// Type legend: multi-select. Pick one or more types to show; "All types" clears the choice.
function renderLegend(sub) {
  const present = new Set(state.graph.nodes.filter((n) => !META_TYPES.has(n.type) || sub.includeMeta).map((n) => familyOf(n.type)));
  const items = Object.keys(FAMILY_STYLE).filter((f) => present.has(f)).map((fam) => ({ key: fam, label: FAMILY_STYLE[fam].label, icon: shapeIcon(fam) }));
  renderChipGroup($("legend"), items, state.explore.families, () => renderExplorer(true), { allLabel: "All types", label: "Show concept types" });
}

function renderStatus(sub) {
  const f = state.explore;
  const out = $("search-status");
  const parts = [];
  if (sub.queryActive) {
    parts.push(sub.matchIds.size ? `${plural(sub.matchIds.size, "match", "matches")} (+${Math.max(0, sub.nodes.length - sub.matchIds.size)} linked concepts)` : `No matches for "${f.search.trim()}"`);
  } else if (sub.limited) {
    parts.push(`Graph: ${sub.nodes.length.toLocaleString("en-CA")} most connected of ${sub.total.toLocaleString("en-CA")} concepts · List: all ${sub.total.toLocaleString("en-CA")}`);
  } else {
    parts.push(`Showing ${sub.nodes.length.toLocaleString("en-CA")} of ${sub.total.toLocaleString("en-CA")} concepts`);
  }
  out.textContent = parts.join(" ");
  const toggle = $("show-all");
  toggle.hidden = !(sub.limited || f.showAll);
  toggle.textContent = f.showAll ? `Show the ${DEFAULT_TOP_N} most connected` : `Show all ${sub.total.toLocaleString("en-CA")} concepts`;
  $("large-graph").hidden = sub.nodes.length <= LARGE_GRAPH;
}

function renderList(sub) {
  lastSub = sub;
  const box = $("node-list");
  box.textContent = "";
  const listQ = ($("list-filter")?.value || "").trim().toLowerCase();
  const sourceNodes = sub.listNodes || sub.nodes;
  const visible = listQ
    ? sourceNodes.filter((n) => `${n.id} ${n.label || ""} ${shortLabel(n, 120)}`.toLowerCase().includes(listQ))
    : sourceNodes;
  if ((sub.queryActive || listQ) && !visible.length) box.appendChild(el("p", { class: "hint" }, listQ ? `No concepts in view match "${listQ}".` : "No concepts matched. Use Clear all filters to start again."));
  const sorted = [...visible].sort((a, b) => {
    if (sub.queryActive) {
      const d = (sub.matchIds.has(b.id) ? 1 : 0) - (sub.matchIds.has(a.id) ? 1 : 0);
      if (d) return d;
      if (sub.matchIds.has(a.id) && sub.matchRank) {
        const rd = (sub.matchRank.get(a.id) ?? 1e9) - (sub.matchRank.get(b.id) ?? 1e9);
        if (rd) return rd;
      }
    }
    return (b.concept_degree || 0) - (a.concept_degree || 0) || a.id.localeCompare(b.id);
  });
  const groups = new Map();
  sorted.forEach((n) => groups.set(familyOf(n.type), [...(groups.get(familyOf(n.type)) || []), n]));
  groups.forEach((nodes, fam) => {
    const det = el("details", { open: true });
    det.appendChild(el("summary", null, `${FAMILY_STYLE[fam].label} (${nodes.length})`));
    const shown = listQ ? nodes.length : (listShown.get(fam) || LIST_GROUP_PAGE);
    nodes.slice(0, shown).forEach((n) => {
      const btn = el("button", { class: "node-btn", type: "button", "data-id": n.id });
      if (n.id === state.selectedId) btn.setAttribute("aria-current", "true");
      btn.appendChild(shapeIcon(fam, 14));
      const label = shortLabel(n, 48).replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2");
      btn.appendChild(el("span", { class: "node-name" }, label));
      if (sub.queryActive && sub.matchIds.has(n.id)) btn.appendChild(el("span", { class: "tag tag-blue" }, "Match"));
      btn.appendChild(el("span", { class: "node-deg" }, String(n.concept_degree || 0)));
      btn.addEventListener("click", () => {
        const inGraph = (lastSub && lastSub.nodes || []).some((g) => g.id === n.id);
        inspectNode(n.id, false);
        if (!inGraph) renderExplorer();
      });
      det.appendChild(btn);
    });
    if (nodes.length > shown) {
      const more = el("button", { class: "btn btn-outline btn-sm", type: "button" }, `Show ${Math.min(LIST_GROUP_PAGE, nodes.length - shown)} more`);
      more.addEventListener("click", () => { listShown.set(fam, shown + LIST_GROUP_PAGE); renderList(sub); });
      det.appendChild(more);
    }
    box.appendChild(det);
  });
}

function ring(d, matchIds) {
  if (d.disputed || d.promotion_status === "blocked") return { color: "--color-danger", dash: "4,3", width: 3 };
  if (matchIds.has(d.id) || d.id === state.selectedId) return { color: "--color-brand-focus", dash: null, width: 3 };
  if (d.has_human_override) return { color: "--color-success", dash: null, width: 3 };
  return null;
}

function layout(simNodes, simEdges, width, height) {
  const fresh = simNodes.filter((n) => !n.cached).length;
  if (!fresh) return;
  const sim = forceSimulation(simNodes)
    .force("link", forceLink(simEdges).id((d) => d.id).distance((d) => 110 + (d.source.r || 10) + (d.target.r || 10)))
    .force("charge", forceManyBody().strength(-460))
    .force("center", forceCenter(width / 2, height / 2))
    .force("collide", forceCollide((d) => d.r + 32))
    .stop();
  simNodes.forEach((n) => { if (n.cached) { n.fx = n.x; n.fy = n.y; } });
  for (let i = 0; i < 180; i += 1) {
    if (i === 60) { simNodes.forEach((n) => { n.fx = null; n.fy = null; }); sim.alpha(0.3); }
    sim.tick();
  }
}

function fit(svg, simNodes, width, height, { maxK = 1.15, trim = true } = {}) {
  if (!simNodes.length) return;
  const pad = 65;
  const xs = simNodes.map((n) => n.x).sort((a, b) => a - b);
  const ys = simNodes.map((n) => n.y).sort((a, b) => a - b);
  const lo = trim && simNodes.length > 10 ? Math.floor(simNodes.length * 0.04) : 0;
  const hi = trim && simNodes.length > 10 ? Math.ceil(simNodes.length * 0.96) - 1 : simNodes.length - 1;
  const minX = xs[lo] - pad; const maxX = xs[hi] + pad;
  const minY = ys[lo] - pad; const maxY = ys[hi] + pad;
  const bw = Math.max(1, maxX - minX); const bh = Math.max(1, maxY - minY);
  const k = Math.min(maxK, Math.min(width / bw, height / bh));
  svg.call(zoomBehavior.transform, zoomIdentity.translate((width - bw * k) / 2 - minX * k, (height - bh * k) / 2 - minY * k).scale(k));
}

function drawGraph(sub, force) {
  const signature = sub.nodes.map((n) => n.id).sort().join("|");
  if (!force && signature === lastSignature) { applyHighlight(state.selectedId); return; }
  lastSignature = signature;
  const svg = select("#graph-svg");
  const svgEl = $("graph-svg");
  svg.selectAll("*").remove();
  const width = svgEl.clientWidth || 760;
  const height = svgEl.clientHeight || 600;
  const g = svg.append("g");
  zoomBehavior = zoom().scaleExtent([0.2, 4]).on("zoom", (ev) => { lastTransform = ev.transform; currentZoomK = ev.transform.k; g.attr("transform", ev.transform); updateLabels(); });
  svg.call(zoomBehavior);
  svg.on("click", (ev) => { if (ev.target === svgEl) { state.selectedId = null; applyHighlight(null); clearInspector(); writeHash(); } });

  const maxDeg = Math.max(1, ...sub.nodes.map((n) => n.concept_degree || 0));
  const radius = scaleSqrt().domain([0, maxDeg]).range([8, 28]);
  const simNodes = sub.nodes.map((n, i) => {
    const p = positions.get(n.id);
    return { ...n, r: radius(n.concept_degree || 0), cached: Boolean(p), ...(p || hashPos(n.id, i)) };
  });
  // Link ends are resolved here, because the layout (which would resolve them) is skipped when every node is cached.
  const simById = new Map(simNodes.map((n) => [n.id, n]));
  const simEdges = sub.edges.map((e) => ({ ...e, source: simById.get(e.source), target: simById.get(e.target) }));
  layout(simNodes, simEdges, width, height);
  simNodes.forEach((n) => positions.set(n.id, { x: n.x, y: n.y }));

  const neighbours = new Map(simNodes.map((n) => [n.id, new Set([n.id])]));
  simEdges.forEach((e) => {
    const s = e.source.id || e.source; const t = e.target.id || e.target;
    if (neighbours.has(s)) neighbours.get(s).add(t);
    if (neighbours.has(t)) neighbours.get(t).add(s);
  });
  const hubs = new Set([...simNodes].sort((a, b) => (b.concept_degree || 0) - (a.concept_degree || 0)).slice(0, HUB_LABELS).map((n) => n.id));
  const edgeColor = token("--surface-color-border-medium");
  const dangerColor = token("--color-danger");

  const link = g.append("g").selectAll("line").data(simEdges).join("line")
    .attr("class", (d) => (d.disputed || d.type === "contradicts" ? "edge edge-disputed" : "edge"))
    .attr("stroke", (d) => (d.disputed || d.type === "contradicts" ? dangerColor : edgeColor))
    .attr("stroke-width", (d) => (d.direct_concept_edge ? 2 : 1.2))
    .attr("stroke-dasharray", (d) => (d.disputed || d.type === "contradicts" ? "5,3" : null))
    .on("click", (ev, d) => { ev.stopPropagation(); inspectEdge(d, false); });
  const edgeLabelLayer = g.append("g");

  const nodeG = g.append("g").selectAll("g").data(simNodes).join("g")
    .attr("class", "node")
    .on("mouseenter", (_, d) => applyHighlight(d.id))
    .on("mouseleave", () => applyHighlight(state.selectedId))
    .on("click", (ev, d) => { ev.stopPropagation(); inspectNode(d.id, false); })
    .call(drag().on("drag", (ev, d) => { d.x = ev.x; d.y = ev.y; positions.set(d.id, { x: d.x, y: d.y }); place(); }));
  nodeG.append("title").text((d) => `${d.label || d.id} (${humanize(d.type)}, ${d.concept_degree || 0} linked concepts)`);
  nodeG.each(function drawNode(d) {
    const sel = select(this);
    const st = styleOf(d.type);
    const rg = ring(d, sub.matchIds);
    if (rg) {
      sel.append("path").attr("d", shapePath(st.shape, Math.PI * (d.r + 6) ** 2)).attr("fill", "none")
        .attr("stroke", token(rg.color)).attr("stroke-width", rg.width).attr("stroke-dasharray", rg.dash);
      if (d.has_human_override && !d.disputed) {
        sel.append("path").attr("d", shapePath(st.shape, Math.PI * (d.r + 11) ** 2)).attr("fill", "none")
          .attr("stroke", token("--color-success")).attr("stroke-width", 2);
      }
    }
    sel.append("path").attr("d", shapePath(st.shape, Math.PI * d.r * d.r)).attr("fill", token(st.fill))
      .attr("stroke", token(st.stroke)).attr("stroke-width", familyOf(d.type) === "schema" ? 2 : 1.5);
    sel.append("text").attr("class", "node-label").attr("y", d.r + 14).attr("text-anchor", "middle").text(shortLabel(d));
  });

  const labels = nodeG.selectAll("text.node-label");
  let focusSet = null;
  function updateLabels() {
    labels.attr("display", (d) => (currentZoomK >= LABEL_ZOOM || hubs.has(d.id) || sub.matchIds.has(d.id) || (focusSet && focusSet.has(d.id)) ? null : "none"));
  }
  applyHighlight = (focusId) => {
    edgeLabelLayer.selectAll("*").remove();
    const active = Boolean(state.selectedId && neighbours.has(state.selectedId));
    $("zoom-focus").hidden = !active;
    if (!focusId || !neighbours.has(focusId)) {
      focusSet = null;
      nodeG.attr("opacity", 1);
      link.attr("stroke-opacity", 0.8);
    } else {
      focusSet = neighbours.get(focusId);
      nodeG.attr("opacity", (d) => (focusSet.has(d.id) ? 1 : 0.16));
      link.attr("stroke-opacity", (d) => (d.source.id === focusId || d.target.id === focusId ? 0.95 : 0.1));
      edgeLabelLayer.selectAll("text").data(simEdges.filter((d) => d.source.id === focusId || d.target.id === focusId)).join("text")
        .attr("class", "edge-label").attr("text-anchor", "middle")
        .attr("x", (d) => (d.source.x + d.target.x) / 2).attr("y", (d) => (d.source.y + d.target.y) / 2 - 4).text((d) => humanize(d.type));
    }
    updateLabels();
  };
  function place() {
    link.attr("x1", (d) => d.source.x).attr("y1", (d) => d.source.y).attr("x2", (d) => d.target.x).attr("y2", (d) => d.target.y);
    nodeG.attr("transform", (d) => `translate(${d.x},${d.y})`);
    applyHighlight(state.selectedId);
  }
  place();

  fitCurrent = () => fit(svg, simNodes, width, height);
  focusSelected = () => {
    if (!state.selectedId || !neighbours.has(state.selectedId)) return;
    const group = simNodes.filter((n) => neighbours.get(state.selectedId).has(n.id));
    fit(svg, group, width, height, { maxK: 1.8, trim: false });
  };
  stepZoom = (factor) => svg.transition().duration(180).call(zoomBehavior.scaleBy, factor);

  const cachedShare = simNodes.filter((n) => n.cached).length / Math.max(1, simNodes.length);
  if (!lastTransform || cachedShare < 0.5) fit(svg, simNodes, width, height);
  else svg.call(zoomBehavior.transform, lastTransform);
  $("graph-desc").textContent = `Network diagram of ${plural(simNodes.length, "concept")}. Use the list on the left to select a concept with the keyboard.`;
  updateLabels();
}

export function renderExplorer(force = false) {
  readSelects();
  if (!state.explore.lenses.has("provenance")) {
    state.explore.families.delete("source");
    state.explore.families.delete("assertion");
  }
  const sub = currentSubgraph();
  renderLensChips();
  renderChips();
  renderLegend(sub);
  renderStatus(sub);
  renderList(sub);
  drawGraph(sub, force);
  if (!state.selectedId) clearInspector();
  writeHash();
}

function filtersChanged() {
  syncSelects();
  renderExplorer();
}

export function initExplore() {
  const graph = state.graph;
  fillSelects(graph);
  syncSelects();
  on("filters-changed", () => { state.explore.showAll = state.explore.showAll || false; filtersChanged(); });
  on("highlight", (id) => applyHighlight(id));
  on("tab-shown", (name) => { if (name === "explore") renderExplorer(); });
  ["cq-select", "type-filter", "review-filter"].forEach((id) => $(id).addEventListener("change", () => renderExplorer()));
  const input = $("concept-search");
  let timer = null;
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => renderExplorer(), 250); });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      const hits = searchConcepts(graph, input.value, null);
      if (hits.length) inspectNode(hits[0].id, false);
    }
    if (ev.key === "Escape") { input.value = ""; renderExplorer(); }
  });
  $("filters-clear").addEventListener("click", () => {
    Object.assign(state.explore, { cq: "ALL", type: "ALL", review: "ALL", search: "" });
    if ($("list-filter")) $("list-filter").value = "";
    state.explore.lenses.clear();
    state.explore.families.clear();
    state.selectedId = null;
    filtersChanged();
  });
  const listFilter = $("list-filter");
  if (listFilter) {
    listFilter.addEventListener("input", () => { if (lastSub) renderList(lastSub); });
    listFilter.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") { listFilter.value = ""; if (lastSub) renderList(lastSub); }
    });
  }
  $("show-all").addEventListener("click", () => { state.explore.showAll = !state.explore.showAll; renderExplorer(); });
  $("zoom-in").addEventListener("click", () => stepZoom(1.35));
  $("zoom-out").addEventListener("click", () => stepZoom(1 / 1.35));
  $("zoom-fit").addEventListener("click", () => fitCurrent());
  $("zoom-focus").addEventListener("click", () => focusSelected());
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "/" && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) {
      ev.preventDefault();
      state.tab === "explore" || document.getElementById("tab-explore").click();
      input.focus();
    }
  });
}
