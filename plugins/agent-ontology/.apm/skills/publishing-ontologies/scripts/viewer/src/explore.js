import { select } from "d3-selection";
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from "d3-force";
import { zoom, zoomIdentity } from "d3-zoom";
import { drag } from "d3-drag";
import { scaleSqrt } from "d3-scale";
import { META_TYPES, LENSES, DEFAULT_TOP_N, LARGE_GRAPH, HUB_LABELS, LABEL_ZOOM, EDGE_LABEL_ZOOM, LIST_GROUP_PAGE, FAMILY_STYLE, humanize } from "./config.js";
import { state, call, on, writeHash } from "./state.js";
import { el, shortLabel, hashPos, plural, fullName, blurb, spaceName } from "./util.js";
import { token, familyOf, styleOf, shapePath, shapeIcon } from "./palette.js";
import { computeSubgraph, limitToTop, keepFamilies, edgesAmong, searchConcepts, focusNeighborhood, lensTypes, DETAIL_FAMILIES, FOCUS_NEIGHBOR_LIMIT } from "./graphdata.js";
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
  const listIds = new Set(listNodes.map((n) => n.id));
  const relatedCount = sub.queryActive ? listNodes.filter((n) => !sub.matchIds.has(n.id)).length : 0;
  const focusId = sub.queryActive
    ? ((state.selectedId && listIds.has(state.selectedId) && state.selectedId) || (sub.isUniqueExact && listIds.has(sub.topMatchId) ? sub.topMatchId : null))
    : null;
  let graphNodes = listNodes;
  let limited = false;
  if (sub.queryActive && !f.showAll) {
    if (focusId) {
      const focused = focusNeighborhood(state.graph, focusId, FOCUS_NEIGHBOR_LIMIT, sub.includeMeta, listIds);
      graphNodes = focused.nodes;
      limited = focused.totalNeighbors > FOCUS_NEIGHBOR_LIMIT;
    } else if (sub.matchIds.size > FOCUS_NEIGHBOR_LIMIT || listNodes.length > FOCUS_NEIGHBOR_LIMIT) {
      const candidateMatches = listNodes.filter((n) => sub.matchIds.has(n.id)).sort((a, b) => (sub.matchRank.get(a.id) ?? 1e9) - (sub.matchRank.get(b.id) ?? 1e9));
      graphNodes = candidateMatches.slice(0, FOCUS_NEIGHBOR_LIMIT);
      limited = listNodes.length > graphNodes.length;
    }
  } else {
    const unfiltered = !sub.queryActive && f.cq === "ALL" && f.type === "ALL" && f.review === "ALL";
    limited = unfiltered && f.sample && listNodes.length > DEFAULT_TOP_N;
    graphNodes = limited ? limitToTop(state.graph, listNodes, DEFAULT_TOP_N, state.selectedId, lensTypes(f.lenses)) : listNodes;
  }
  return { ...sub, nodes: graphNodes, listNodes, edges: edgesAmong(state.graph, graphNodes, sub.includeMeta), total, limited, relatedCount, focusId };
}

function renderChips() {
  const f = state.explore;
  const drawerCount = (f.cq !== "ALL" ? 1 : 0) + (f.type !== "ALL" ? 1 : 0) + (f.review !== "ALL" ? 1 : 0);
  const toggleBtn = $("filters-toggle");
  if (toggleBtn) toggleBtn.textContent = drawerCount ? `Filters (${drawerCount})` : "Filters";
  const clearBtn = $("filters-clear");
  if (clearBtn) clearBtn.hidden = !(drawerCount > 0 || f.lenses.size > 0 || f.families.size > 0 || Boolean(f.search.trim()));
  const chips = $("filter-chips");
  chips.textContent = "";
  [["cq", f.cq !== "ALL", `Question: ${(state.nodeById.get(f.cq) || {}).label || f.cq}`],
    ["type", f.type !== "ALL", `Concept type: ${humanize(f.type)}`],
    ["review", f.review !== "ALL", `Review status: ${humanize(f.review)}`]].forEach(([key, active, text]) => {
    if (!active) return;
    const b = el("button", { class: "chip", type: "button", "aria-label": `Remove filter ${text}` }, `${text} ×`);
    b.addEventListener("click", () => { f[key] = "ALL"; filtersChanged(); });
    chips.appendChild(b);
  });
  if (f.cq !== "ALL") {
    const cqId = f.cq.replace(/^cq:/, "");
    const graph = state.graph || {};
    const fp = (graph.summary && graph.summary.export_fingerprint) || null;
    const cached = (graph.answers || []).find((a) => a && a.cq_id === cqId);
    const det = el("details", { class: "lx-block lx-gov cq-row", style: "width:100%" });
    det.open = true;
    const statusLabel = cached ? (cached.status === "validated" ? "Human validated" : "LLM generated (unreviewed)") : "No cached answer";
    const freshLabel = cached && fp && cached.export_fingerprint
      ? (cached.export_fingerprint === fp ? "Current" : "Stale — graph updated")
      : "";
    det.appendChild(el("summary", { class: "cq-summary" }, `Answer summary (${cqId}) · ${statusLabel}${freshLabel ? ` · ${freshLabel}` : ""}`));
    const body = el("div", { class: "cq-body" });
    if (cached && cached.summary) {
      const box = el("div", { class: "callout" });
      box.appendChild(el("p", null, cached.summary));
      if (Array.isArray(cached.claim_ids) && cached.claim_ids.length) {
        box.appendChild(el("p", { class: "hint" }, `Cited claims: ${cached.claim_ids.join(", ")}`));
      }
      body.appendChild(box);
    } else {
      body.appendChild(el("p", { class: "hint" }, "No cached answer summary yet for this question."));
    }
    const copyPrompt = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy prompt");
    copyPrompt.addEventListener("click", async () => {
      const qLabel = (state.nodeById.get(f.cq) || {}).label || cqId;
      const prompt = [
        `Using querying-ontologies (graph fingerprint: ${fp || "unknown"}), answer ${cqId}: "${qLabel}"`,
        "Cite exact claim IDs and source revisions from query_ontology.py.",
        "If no current cached answer exists in answers.json, append/update it with status: \"llm_generated\" (never overwrite a human-validated entry).",
      ].join("\n");
      let ok = false;
      try { await navigator.clipboard.writeText(prompt); ok = true; } catch (_e) {
        const ta = document.createElement("textarea");
        ta.value = prompt;
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand("copy");
        ta.remove();
      }
      copyPrompt.textContent = ok ? "Copied prompt" : "Copy failed";
      setTimeout(() => { copyPrompt.textContent = "Copy prompt"; }, 1800);
    });
    const actions = el("div", { class: "actions" });
    actions.appendChild(copyPrompt);
    body.appendChild(actions);
    det.appendChild(body);
    chips.appendChild(det);
  }
}

// A perspective is a preset for "Types shown", so both controls always describe the same filter.
export function syncFamiliesToLenses() {
  const f = state.explore;
  const types = lensTypes(f.lenses);
  if (!types) { f.families = new Set(); return; }
  const fams = new Set(types);
  if (f.lenses.has("provenance")) { fams.add("source"); fams.add("assertion"); }
  f.families = fams;
}

function renderLensChips() {
  const present = new Set(state.graph.nodes.filter((n) => !META_TYPES.has(n.type)).map((n) => familyOf(n)));
  const shown = LENSES.filter((l) => l.key !== "concepts" && (!l.families || l.families.some((fam) => present.has(fam))));
  renderChipGroup($("lens-chips"), shown.map((l) => ({ key: l.key, label: l.label })),
    state.explore.lenses, () => { syncFamiliesToLenses(); renderExplorer(); }, { allLabel: "All concepts", label: "Perspective" });
}

// One on/off button per type family. An empty set in state means every family is on.
function renderTypeChips() {
  const f = state.explore;
  const meta = f.lenses.has("provenance");
  const counts = new Map();
  state.graph.nodes.filter((n) => n.type !== "competency_question" && (meta || !META_TYPES.has(n.type)))
    .forEach((n) => counts.set(familyOf(n), (counts.get(familyOf(n)) || 0) + 1));
  const keys = Object.keys(FAMILY_STYLE).filter((k) => counts.has(k));
  const box = $("type-chips");
  box.textContent = "";
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", "Types shown");
  box.appendChild(el("span", { class: "hint" }, "Types shown:"));
  keys.forEach((key) => {
    const on = f.families.size ? f.families.has(key) : !DETAIL_FAMILIES.has(key);
    const chip = el("button", { class: "multi-chip", type: "button", "aria-pressed": String(on) });
    chip.appendChild(el("span", { class: "multi-check", "aria-hidden": "true" }, on ? "✓" : ""));
    chip.appendChild(shapeIcon(key, 14));
    chip.appendChild(document.createTextNode(`${FAMILY_STYLE[key].label} (${counts.get(key).toLocaleString("en-CA")})`));
    chip.addEventListener("click", () => {
      const defaults = keys.filter((k) => !DETAIL_FAMILIES.has(k));
      const next = new Set(f.families.size ? f.families : defaults);
      if (on) next.delete(key); else next.add(key);
      if (!next.size) return; // at least one type stays on
      f.families = next.size === defaults.length && defaults.every((k) => next.has(k)) ? new Set() : next;
      [...f.lenses].filter((l) => l !== "provenance").forEach((l) => f.lenses.delete(l));
      renderExplorer();
    });
    box.appendChild(chip);
  });
}

function renderStatus(sub) {
  const f = state.explore;
  const out = $("search-status");
  const detail = $("search-detail");
  let statusText = "";
  let detailText = "";
  if (sub.queryActive) {
    if (sub.isUniqueExact && sub.topMatchId) {
      const topNode = state.nodeById.get(sub.topMatchId) || { id: sub.topMatchId };
      const topName = spaceName(shortLabel(topNode, 48));
      statusText = `Exact match: ${topName} · Showing ${sub.nodes.length.toLocaleString("en-CA")} concepts`;
      detailText = `${plural(sub.matchIds.size, "match", "matches")} · ${plural(sub.relatedCount || 0, "related concept", "related concepts")} (${sub.total.toLocaleString("en-CA")} total)`;
    } else if (sub.matchIds.size) {
      statusText = `Matches: ${plural(sub.matchIds.size, "concept")} · Showing ${sub.nodes.length.toLocaleString("en-CA")} concepts`;
      detailText = `${plural(sub.relatedCount || 0, "related concept", "related concepts")} (${sub.total.toLocaleString("en-CA")} total)`;
    } else {
      statusText = `No matches for "${f.search.trim()}"`;
    }
  } else if (sub.limited) {
    statusText = `Showing a sample of ${sub.nodes.length.toLocaleString("en-CA")} of ${sub.total.toLocaleString("en-CA")} concepts`;
    } else {
    statusText = `Showing ${sub.nodes.length.toLocaleString("en-CA")} of ${sub.total.toLocaleString("en-CA")} concepts`;
  }
  out.textContent = statusText;
  if (detail) detail.textContent = detailText;
  const toggle = $("show-all");
  const unfiltered = !sub.queryActive && f.cq === "ALL" && f.type === "ALL" && f.review === "ALL";
  const canSample = unfiltered && sub.total > DEFAULT_TOP_N;
  toggle.hidden = sub.queryActive ? !(sub.limited || f.showAll) : !canSample;
  if (sub.queryActive) toggle.textContent = f.showAll ? "Focus graph" : "Expand graph";
  else toggle.textContent = f.sample ? `Show all ${sub.total.toLocaleString("en-CA")}` : "Show sample";
  $("large-graph").hidden = sub.nodes.length <= LARGE_GRAPH;
}

function renderList(sub) {
  lastSub = sub;
  const box = $("node-list");
  box.textContent = "";
  const listQ = ($("list-filter")?.value || "").trim().toLowerCase();
  const sourceNodes = sub.listNodes || sub.nodes;
  const visible = listQ
    ? sourceNodes.filter((n) => `${n.id} ${n.label || ""} ${shortLabel(n, 120)} ${(n.aliases || []).join(" ")}`.toLowerCase().includes(listQ))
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
  const paged = !listQ && sorted.length > LIST_GROUP_PAGE;
  if (paged) {
    const all = el("button", { class: "btn btn-outline btn-sm", type: "button", "aria-pressed": String(state.explore.listAll) },
      state.explore.listAll ? "Show fewer in list" : `Show all ${sorted.length.toLocaleString("en-CA")} in list`);
    all.addEventListener("click", () => { state.explore.listAll = !state.explore.listAll; listShown.clear(); renderList(sub); });
    box.appendChild(all);
  }
  const groups = new Map();
  sorted.forEach((n) => groups.set(familyOf(n), [...(groups.get(familyOf(n)) || []), n]));
  const customOrder = Array.isArray(state.graph?.viewer?.group_order) ? state.graph.viewer.group_order : [];
  const familyOrder = [...new Set([...customOrder, ...Object.keys(FAMILY_STYLE), ...groups.keys()])];
  familyOrder.filter((fam) => groups.has(fam)).forEach((fam) => {
    const nodes = groups.get(fam);
    const det = el("details", { open: true });
    det.appendChild(el("summary", null, `${FAMILY_STYLE[fam].label} (${nodes.length})`));
    const shown = listQ || state.explore.listAll ? nodes.length : (listShown.get(fam) || LIST_GROUP_PAGE);
    nodes.slice(0, shown).forEach((n) => {
      const btn = el("button", { class: "node-btn", type: "button", "data-id": n.id });
      if (n.id === state.selectedId) btn.setAttribute("aria-current", "true");
      btn.appendChild(shapeIcon(fam, 14));
      const label = spaceName(shortLabel(n, 48));
      const full = fullName(n);
      const sum = blurb(n);
      const nameBox = el("span", { class: "node-name" }, label);
      if (full) nameBox.appendChild(el("span", { class: "node-sub" }, full));
      if (sum) nameBox.appendChild(el("span", { class: "node-sub node-blurb" }, sum));
      btn.appendChild(nameBox);
      if (sub.queryActive && sub.matchIds.has(n.id)) btn.appendChild(el("span", { class: "tag tag-blue" }, sub.exactIds?.has(n.id) ? "Exact match" : "Match"));
      btn.appendChild(el("span", { class: "node-deg" }, String(n.concept_degree || 0)));
      btn.addEventListener("click", () => {
        inspectNode(n.id, false);
        if (lastSub && lastSub.queryActive && !state.explore.showAll) renderExplorer();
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
  link.append("title").text((d) => `${shortLabel(d.source)} ${humanize(d.label || d.type).toLowerCase()} ${shortLabel(d.target)}`);
  const edgeZoomLayer = g.append("g");
  const edgeLabelLayer = g.append("g");

  const nodeG = g.append("g").selectAll("g").data(simNodes).join("g")
    .attr("class", "node")
    .on("mouseenter", (_, d) => applyHighlight(d.id))
    .on("mouseleave", () => applyHighlight(state.selectedId))
    .on("click", (ev, d) => { ev.stopPropagation(); inspectNode(d.id, false); if (lastSub && lastSub.queryActive && !state.explore.showAll) renderExplorer(); })
    .call(drag().on("drag", (ev, d) => { d.x = ev.x; d.y = ev.y; positions.set(d.id, { x: d.x, y: d.y }); place(); }));
  nodeG.append("title").text((d) => `${d.label || d.id} (${humanize(d.type)}, ${d.concept_degree || 0} linked concepts)`);
  nodeG.each(function drawNode(d) {
    const sel = select(this);
    const st = styleOf(d);
    const rg = ring(d, sub.matchIds);
    if (rg) {
      sel.append("path").attr("class", d.disputed ? "node-ring node-ring-danger" : "node-ring")
        .attr("d", shapePath(st.shape, Math.PI * (d.r + 6) ** 2)).attr("fill", "none")
        .attr("stroke", token(rg.color)).attr("stroke-width", rg.width).attr("stroke-dasharray", rg.dash);
      if (d.has_human_override && !d.disputed) {
        sel.append("path").attr("class", "node-ring node-ring-override")
          .attr("d", shapePath(st.shape, Math.PI * (d.r + 11) ** 2)).attr("fill", "none")
          .attr("stroke", token("--color-success")).attr("stroke-width", 2);
      }
    }
    sel.append("path").attr("class", "node-shape")
      .attr("d", shapePath(st.shape, Math.PI * d.r * d.r)).attr("fill", token(st.fill))
      .attr("stroke", token(st.stroke)).attr("stroke-width", familyOf(d) === "schema" ? 2 : 1.5);
    sel.append("text").attr("class", "node-label").attr("y", d.r + 14).attr("text-anchor", "middle").text(shortLabel(d));
  });

  const labels = nodeG.selectAll("text.node-label");
  let focusSet = null;
  // Once zoomed in, name every relationship in view so a line is never anonymous.
  function updateEdgeLabels() {
    edgeZoomLayer.selectAll("*").remove();
    if (currentZoomK < EDGE_LABEL_ZOOM) return;
    const t = lastTransform || { k: 1, x: 0, y: 0 };
    const inView = (d) => {
      const x = ((d.source.x + d.target.x) / 2) * t.k + t.x; const y = ((d.source.y + d.target.y) / 2) * t.k + t.y;
      return x >= 0 && x <= width && y >= 0 && y <= height;
    };
    edgeZoomLayer.selectAll("text").data(simEdges.filter((d) => d.direct_concept_edge && inView(d))).join("text")
      .attr("class", "edge-label").attr("text-anchor", "middle")
      .attr("x", (d) => (d.source.x + d.target.x) / 2).attr("y", (d) => (d.source.y + d.target.y) / 2 - 3)
      .text((d) => humanize(d.label || d.type));
  }
  function updateLabels() {
    updateEdgeLabels();
    labels.attr("display", (d) => (currentZoomK >= LABEL_ZOOM || hubs.has(d.id) || sub.matchIds.has(d.id) || (focusSet && focusSet.has(d.id)) ? null : "none"));
  }
  applyHighlight = (focusId) => {
    edgeLabelLayer.selectAll("*").remove();
    const active = Boolean(state.selectedId && neighbours.has(state.selectedId));
    $("zoom-focus").hidden = !active;
    if (!focusId || !neighbours.has(focusId)) {
      focusSet = null;
      nodeG.classed("dimmed", false).classed("highlighted", false).classed("selected", false);
      link.classed("dimmed", false).classed("highlighted", false);
    } else {
      focusSet = neighbours.get(focusId);
      nodeG.classed("dimmed", (d) => !focusSet.has(d.id))
        .classed("highlighted", (d) => focusSet.has(d.id) && d.id !== focusId)
        .classed("selected", (d) => d.id === focusId);
      link.classed("dimmed", (d) => d.source.id !== focusId && d.target.id !== focusId)
        .classed("highlighted", (d) => d.source.id === focusId || d.target.id === focusId);
      edgeLabelLayer.selectAll("text").data(simEdges.filter((d) => d.source.id === focusId || d.target.id === focusId)).join("text")
        .attr("class", "edge-label").attr("text-anchor", "middle")
        .attr("x", (d) => (d.source.x + d.target.x) / 2).attr("y", (d) => (d.source.y + d.target.y) / 2 - 4).text((d) => humanize(d.label || d.type));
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
  renderTypeChips();
  renderChips();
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
  document.querySelector(".explore-toolbar")?.addEventListener("submit", (ev) => ev.preventDefault());
  fillSelects(graph);
  syncSelects();
  on("filters-changed", () => { state.explore.showAll = state.explore.showAll || false; filtersChanged(); });
  on("highlight", (id) => applyHighlight(id));
  on("tab-shown", (name) => { if (name === "explore") renderExplorer(); });
  ["cq-select", "type-filter", "review-filter"].forEach((id) => $(id).addEventListener("change", () => renderExplorer()));
  const input = $("concept-search");
  let timer = null;
  const applySearchSelection = () => {
    state.explore.showAll = false;
    renderExplorer();
    if (lastSub && lastSub.queryActive) {
      if (lastSub.isUniqueExact && lastSub.topMatchId) inspectNode(lastSub.topMatchId, false);
      else if (state.selectedId && !lastSub.matchIds.has(state.selectedId)) { state.selectedId = null; clearInspector(); writeHash(); }
    }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(applySearchSelection, 250); });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      clearTimeout(timer);
      state.explore.showAll = false;
      renderExplorer();
      const targetId = (lastSub && lastSub.topMatchId) || (searchConcepts(graph, input.value, null)[0] || {}).id;
      if (targetId) { inspectNode(targetId, false); renderExplorer(); }
    }
    if (ev.key === "Escape") { input.value = ""; state.explore.showAll = false; renderExplorer(); }
  });
  $("filters-toggle")?.addEventListener("click", () => {
    const drawer = $("filters-drawer");
    if (!drawer) return;
    drawer.hidden = !drawer.hidden;
    $("filters-toggle").setAttribute("aria-expanded", String(!drawer.hidden));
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
  $("show-all").addEventListener("click", () => {
    if (lastSub && lastSub.queryActive) state.explore.showAll = !state.explore.showAll;
    else state.explore.sample = !state.explore.sample;
    renderExplorer();
  });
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
