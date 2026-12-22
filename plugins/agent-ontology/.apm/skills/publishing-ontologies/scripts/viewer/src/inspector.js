import { META_TYPES, humanize } from "./config.js";
import { state, call, writeHash } from "./state.js";
import { el, safeHref, tag, announce, edgeRefs, copyAnalysisRequest, displayLabel, fullName } from "./util.js";
import { switchTab } from "./tabs.js";
import { rankSearchConcepts } from "./graphdata.js";

const EVIDENCE_PAGE = 25;

// Source category: explicit `category` on the source, then a rule from the area manifest, then its kind.
export function categoryOf(srcNode) {
  if (!srcNode) return { id: "other", label: "Other" };
  const cfg = (state.graph.viewer && state.graph.viewer.source_categories) || [];
  if (srcNode.category) {
    const hit = cfg.find((c) => c.id === srcNode.category);
    return { id: srcNode.category, label: hit ? hit.label : humanize(srcNode.category) };
  }
  const loc = String(srcNode.locator || "").toLowerCase();
  for (const c of cfg) {
    const m = c.match || {};
    if ((m.kind || []).includes(srcNode.kind) || (m.locator_contains || []).some((s) => loc.includes(String(s).toLowerCase()))) {
      return { id: c.id, label: c.label };
    }
  }
  return { id: srcNode.kind || "other", label: humanize(srcNode.kind || "other") };
}

export function inspectNode(nodeId, jump) {
  state.selectedId = nodeId;
  render(state.nodeById.get(nodeId), null);
  document.querySelectorAll(".node-btn").forEach((b) => {
    if (b.dataset.id === nodeId) b.setAttribute("aria-current", "true");
    else b.removeAttribute("aria-current");
  });
  call("highlight", nodeId);
  if (jump) switchTab("details");
  else writeHash();
}

export function inspectEdge(edge, jump) {
  state.selectedId = null;
  call("highlight", null);
  const aid = edge.assertion_id && `assertion:${edge.assertion_id}`;
  if (aid && state.nodeById.has(aid)) render(state.nodeById.get(aid), edge);
  else {
    render({
      id: edge.id, type: "relationship", label: `${edge.source.id || edge.source} ${edge.type} ${edge.target.id || edge.target}`,
      relationship: edge.type, evidence_refs: edgeRefs(state.nodeById, edge), established_by: edge.established_by,
      authority_role: edge.authority_role, unresolved_note: edge.unresolved_note,
    }, edge);
  }
  if (jump) switchTab("details");
}

export function clearInspector() {
  render(null, null);
}

function overrideCallout(node) {
  const box = el("div", { class: "callout callout-success", role: "note" });
  box.appendChild(el("h3", null, "Expert override: takes precedence over all sources"));
  node.human_overrides.forEach((o) => {
    box.appendChild(el("p", null, `${o.id}: ${o.statement}`));
    box.appendChild(el("p", null, `Rationale: ${o.rationale}`));
    const sup = o.supersedes_assertion_ids && o.supersedes_assertion_ids.length ? ` · Supersedes ${o.supersedes_assertion_ids.join(", ")}` : "";
    box.appendChild(el("p", { class: "code" }, `Decided by ${o.decided_by} on ${o.decided_on}${sup}`));
  });
  return box;
}

function tagRow(node) {
  const row = el("div", { class: "tag-row" });
  row.appendChild(el("span", { class: "tag tag-gray" }, humanize(node.type)));
  if (typeof node.concept_degree === "number" && !META_TYPES.has(node.type)) {
    row.appendChild(el("span", { class: "tag tag-gray" }, `${node.concept_degree} linked concepts`));
  }
  if (node.review_state && node.review_state !== "n/a") row.appendChild(tag(node.review_state));
  if (node.promotion_status) row.appendChild(tag(node.promotion_status));
  if (node.needs_re_review) row.appendChild(tag("needs_re_review"));
  if (node.disputed) row.appendChild(tag("disputed"));
  if (node.has_human_override) row.appendChild(el("span", { class: "tag tag-green" }, "Expert override"));
  return row;
}

function factRows(node, box) {
  [
    ["ID", node.id], ["Definition", node.definition], ["Tool", node.tool], ["Risk", node.risk],
    ["Transition", node.transition ? `${node.transition.from} to ${node.transition.to}` : null],
    ["Locator", node.locator], ["Source summary", node.summary], ["Revision", node.revision],
    ["Classification", node.export_classification], ["Established by", node.established_by],
    ["Authority role", node.authority_role], ["Relationship", node.relationship], ["Unresolved note", node.unresolved_note],
  ].forEach(([label, val]) => {
    if (val === undefined || val === null || val === "") return;
    const row = el("div", { class: "kv" });
    row.appendChild(el("strong", null, `${label}: `));
    const href = label === "Locator" ? safeHref(val) : null;
    if (href) row.appendChild(el("a", { href, target: "_blank", rel: "noopener noreferrer" }, val));
    else row.appendChild(el("span", { class: label === "Locator" || label === "ID" ? "code" : null }, String(val)));
    box.appendChild(row);
  });
  if (node.review) {
    const r = node.review;
    box.appendChild(el("div", { class: "kv" }, `Review: ${humanize(r.outcome)} by ${r.by} on ${r.on}${r.note ? ` (${r.note})` : ""}`));
  }
}

function conceptSummary(node, box) {
  const text = node.definition || node.description || node.summary;
  if (!text) return;
  const callout = el("div", { class: "callout", role: "region", "aria-label": "Summary" });
  callout.appendChild(el("h4", null, "Summary"));
  callout.appendChild(el("p", { class: "kv" }, text));
  box.appendChild(callout);
}

function impactPaths(node, box) {
  const outAdj = new Map();
  const inAdj = new Map();
  state.graph.edges.forEach((e) => {
    if (!e.direct_concept_edge) return;
    if (!outAdj.has(e.source)) outAdj.set(e.source, []);
    outAdj.get(e.source).push(e);
    if (!inAdj.has(e.target)) inAdj.set(e.target, []);
    inAdj.get(e.target).push(e);
  });
  const upstream = (inAdj.get(node.id) || []).slice(0, 12);
  const downstream = (outAdj.get(node.id) || []).slice(0, 12);
  if (!upstream.length && !downstream.length) return;
  const det = el("details");
  det.appendChild(el("summary", null, `Impact & dependency paths (${upstream.length} upstream, ${downstream.length} downstream)`));
  [["Upstream prerequisites", upstream, true], ["Downstream consumers", downstream, false]].forEach(([title, list, isIn]) => {
    if (!list.length) return;
    const hdr = el("div", { class: "kv" });
    hdr.appendChild(el("strong", null, title));
    det.appendChild(hdr);
    list.forEach((e) => {
      const otherId = isIn ? e.source : e.target;
      const other = state.nodeById.get(otherId);
      const row = el("div", { class: "kv" });
      const b = el("button", { class: "btn-link", type: "button" }, `${isIn ? "←" : "→"} ${humanize(e.type)} ${(other && other.label) || otherId}`);
      b.addEventListener("click", () => inspectEdge(e, false));
      row.appendChild(b);
      det.appendChild(row);
    });
  });
  box.appendChild(det);
}

function relationshipGroups(node, edges, box) {
  if (!edges.length) return;
  box.appendChild(el("h4", null, `Relationships (${edges.length})`));
  const byType = new Map();
  edges.forEach((e) => byType.set(e.type, [...(byType.get(e.type) || []), e]));
  [...byType.entries()].sort((a, b) => b[1].length - a[1].length).forEach(([type, list]) => {
    const det = el("details", edges.length <= 20 && list.length <= 5 ? { open: true } : null);
    det.appendChild(el("summary", null, `${humanize(type)} (${list.length})`));
    list.slice(0, EVIDENCE_PAGE).forEach((e) => {
      const out = e.source === node.id;
      const other = state.nodeById.get(out ? e.target : e.source);
      const b = el("button", { class: "btn-link", type: "button" }, `${out ? "to" : "from"} ${other ? other.label : (out ? e.target : e.source)}`);
      b.addEventListener("click", () => inspectEdge(e, false));
      const row = el("div", { class: "kv" });
      row.appendChild(b);
      det.appendChild(row);
    });
    if (list.length > EVIDENCE_PAGE) det.appendChild(el("p", { class: "hint" }, `${list.length - EVIDENCE_PAGE} more not shown. Narrow the view in the graph.`));
    box.appendChild(det);
  });
}

function evidenceByCategory(node, edges, box) {
  const groups = new Map();
  edges.forEach((e) => edgeRefs(state.nodeById, e).forEach((ref) => {
    const src = state.nodeById.get(`source:${ref.source_id}`);
    const cat = categoryOf(src);
    if (!groups.has(cat.id)) groups.set(cat.id, { label: cat.label, items: [] });
    groups.get(cat.id).items.push({ e, ref, src });
  }));
  box.appendChild(el("h4", null, "Evidence by source type"));
  if (!groups.size) box.appendChild(el("p", { class: "hint" }, "No evidence is recorded for this concept yet."));
  [...groups.values()].sort((a, b) => b.items.length - a.items.length).forEach((g) => {
    const det = el("details", { open: true });
    det.appendChild(el("summary", null, `${g.label} (${g.items.length})`));
    g.items.slice(0, EVIDENCE_PAGE).forEach(({ e, ref, src }) => {
      const card = el("div", { class: "card" });
      const dir = e.source === node.id ? `${e.type} ${e.target}` : `${e.source} ${e.type}`;
      const b = el("button", { class: "btn-link", type: "button" }, `${e.assertion_id}: ${dir}`);
      b.addEventListener("click", () => inspectEdge(e, false));
      card.appendChild(b);
      card.appendChild(el("div", { class: "kv code" }, `${ref.source_id}@${ref.revision}${src && src.locator ? ` (${src.locator})` : ""}`));
      if (ref.excerpt) card.appendChild(el("div", { class: "kv" }, `"${ref.excerpt}"`));
      if (src && src.summary) card.appendChild(el("div", { class: "kv hint" }, `Source summary: ${src.summary}`));
      det.appendChild(card);
    });
    if (g.items.length > EVIDENCE_PAGE) det.appendChild(el("p", { class: "hint" }, `${g.items.length - EVIDENCE_PAGE} more not shown.`));
    box.appendChild(det);
  });
  const expected = (state.graph.viewer && state.graph.viewer.expected_categories) || [];
  const missing = expected.filter((id) => !groups.has(id));
  if (missing.length) {
    const labels = missing.map((id) => ((state.graph.viewer.source_categories || []).find((c) => c.id === id) || { label: humanize(id) }).label);
    box.appendChild(el("p", { class: "hint" }, `Evidence gaps: ${labels.join(", ")}`));
  }
}

function ownEvidence(node, box) {
  if (Array.isArray(node.evidence_refs) && node.evidence_refs.length) {
    box.appendChild(el("h4", null, "Supporting sources"));
    node.evidence_refs.forEach((ref) => {
      const src = state.nodeById.get(`source:${ref.source_id}`);
      const p = el("div", { class: "kv" });
      const b = el("button", { class: "btn-link", type: "button" }, `${ref.source_id} (${ref.revision})`);
      b.addEventListener("click", () => inspectNode(`source:${ref.source_id}`, false));
      p.appendChild(b);
      if (src && src.locator) p.appendChild(el("span", { class: "code" }, ` ${src.locator}`));
      if (ref.excerpt) p.appendChild(el("div", null, `"${ref.excerpt}"`));
      if (src && src.summary) p.appendChild(el("div", { class: "kv hint" }, `Source summary: ${src.summary}`));
      box.appendChild(p);
    });
  }
  if (Array.isArray(node.evidence) && node.evidence.length) {
    box.appendChild(el("h4", null, "Evidence citations"));
    node.evidence.forEach((c) => box.appendChild(el("div", { class: "kv code" }, c)));
  }
  if (Array.isArray(node.blocked_reasons) && node.blocked_reasons.length) {
    box.appendChild(el("h4", null, "Why this is blocked"));
    node.blocked_reasons.forEach((r) => box.appendChild(el("div", { class: "kv" }, r)));
  }
}

function renderEmptyFullInspector(box) {
  box.appendChild(el("h2", null, "Concept details"));
  box.appendChild(el("p", { class: "hint" }, "Pick a concept below, or select one in Explore graph or Review queue to see its definition, links, and evidence."));

  const row = el("div", { class: "actions" });
  const input = el("input", { type: "search", placeholder: "Search concepts by name or alias…", "aria-label": "Search concepts to inspect", class: "details-search" });
  const expBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Open Explore graph");
  expBtn.addEventListener("click", () => switchTab("explore"));
  row.append(input, expBtn);
  box.appendChild(row);

  const list = el("div", { class: "cq-grid details-picker" });
  const concepts = (state.graph.nodes || []).filter((n) => !META_TYPES.has(n.type));
  const featuredId = state.graph.overview && state.graph.overview.featured_concept;
  const topDefaults = [...concepts].sort((a, b) => (a.id === featuredId ? -1 : b.id === featuredId ? 1 : 0) || (b.concept_degree || 0) - (a.concept_degree || 0)).slice(0, 12);

  const drawCards = (items) => {
    list.textContent = "";
    if (!items.length) {
      list.appendChild(el("p", { class: "hint" }, "No matching concepts found."));
      return;
    }
    items.slice(0, 18).forEach((n) => {
      const card = el("div", { class: "card brief-card" });
      const btn = el("button", { class: "btn-link", type: "button" }, displayLabel(n, 48));
      btn.addEventListener("click", () => inspectNode(n.id, true));
      card.appendChild(btn);
      card.appendChild(el("p", { class: "hint" }, `${humanize(n.type)} · ${n.concept_degree || 0} linked concepts`));
      list.appendChild(card);
    });
  };
  drawCards(topDefaults);
  input.addEventListener("input", () => {
    const q = input.value.trim();
    drawCards(q ? rankSearchConcepts(state.graph, q, null).hits : topDefaults);
  });
  box.appendChild(list);
}

function render(node, edgeContext) {
  ["explorer-inspector", "full-inspector"].forEach((id) => {
    const box = document.getElementById(id);
    if (!box) return;
    box.textContent = "";
    if (!node) {
      if (id === "full-inspector") renderEmptyFullInspector(box);
      else box.appendChild(el("p", { class: "hint" }, "Select a concept in the list or graph to see its definition, links and evidence."));
      return;
    }
    box.appendChild(el("h3", null, node.label || node.id));
    const full = fullName(node);
    if (full) box.appendChild(el("p", { class: "node-fullname" }, full));
    box.appendChild(tagRow(node));
    if (Array.isArray(node.aliases) && node.aliases.length) box.appendChild(el("p", { class: "hint" }, `Also known as: ${node.aliases.join("; ")}`));
    if (!META_TYPES.has(node.type)) conceptSummary(node, box);
    if (!META_TYPES.has(node.type)) {
      const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy analysis request");
      copyBtn.addEventListener("click", () => copyAnalysisRequest({
        op: "compare-control",
        concept_id: node.id,
        export_fingerprint: (state.graph.summary && state.graph.summary.export_fingerprint) || null,
      }, copyBtn));
      box.appendChild(el("div", { class: "kv" })).appendChild(copyBtn);
    }
    if (Array.isArray(node.human_overrides) && node.human_overrides.length) box.appendChild(overrideCallout(node));
    if (edgeContext) {
      box.appendChild(el("div", { class: "kv code" }, `${edgeContext.source.id || edgeContext.source} ${edgeContext.type} ${edgeContext.target.id || edgeContext.target}`));
    }
    factRows(node, box);
    const direct = state.graph.edges.filter((e) => e.direct_concept_edge && (e.source === node.id || e.target === node.id));
    if (!META_TYPES.has(node.type)) {
      impactPaths(node, box);
      relationshipGroups(node, direct, box);
      evidenceByCategory(node, direct, box);
    }
    ownEvidence(node, box);
  });
  if (node) announce(`Showing details for ${node.label || node.id}`);
}
