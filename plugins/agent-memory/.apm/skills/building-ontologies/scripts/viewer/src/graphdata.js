import { META_TYPES, LENSES } from "./config.js";
import { familyOf } from "./palette.js";
import { edgeRefs } from "./util.js";

export function normalizeSearchText(raw) {
  return String(raw || "")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

const STOP = new Set(["what", "do", "we", "know", "about", "the", "a", "an", "for", "of", "in", "on", "to", "is", "are", "how", "where"]);
export const queryTokens = (query) => normalizeSearchText(query).split(/\s+/).filter((t) => t && !STOP.has(t));

export function searchConcepts(graph, query, allowedIds) {
  const tokens = queryTokens(query);
  if (!tokens.length) return [];
  const phrase = tokens.join(" ");
  const compactPhrase = tokens.join("");
  const edgeText = new Map();
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  graph.edges.forEach((e) => {
    if (!e.direct_concept_edge) return;
    const parts = [e.type || ""];
    edgeRefs(byId, e).forEach((ref) => {
      if (ref.excerpt) parts.push(ref.excerpt);
      if (ref.source_id) parts.push(ref.source_id);
    });
    const snippet = parts.join(" ");
    [e.source, e.target].forEach((nid) => edgeText.set(nid, `${edgeText.get(nid) || ""} ${snippet}`));
  });
  const all = [];
  const partial = [];
  graph.nodes.filter((n) => !META_TYPES.has(n.type) && (!allowedIds || allowedIds.has(n.id))).forEach((n) => {
    const primary = normalizeSearchText(`${n.id} ${n.label || ""} ${n.definition || ""} ${n.tool || ""} ${n.locator || ""}`);
    const primaryCompact = primary.replace(/\s+/g, "");
    const full = `${primary} ${normalizeSearchText(edgeText.get(n.id) || "")}`;
    const fullCompact = full.replace(/\s+/g, "");
    let matched = 0;
    let score = 0;
    if (primary.includes(phrase) || primaryCompact.includes(compactPhrase)) score += 10;
    else if (full.includes(phrase) || fullCompact.includes(compactPhrase)) score += 5;
    tokens.forEach((t) => {
      if (primary.includes(t) || primaryCompact.includes(t)) { matched += 1; score += 4; }
      else if (full.includes(t) || fullCompact.includes(t)) { matched += 1; score += 1; }
    });
    if (matched === tokens.length) all.push({ node: n, score });
    else if (matched > 0) partial.push({ node: n, score });
  });
  const pool = all.length ? all : partial;
  pool.sort((a, b) => b.score - a.score || (b.node.concept_degree || 0) - (a.node.concept_degree || 0));
  return pool.map((s) => s.node);
}

// Concepts that answer one competency question, without placing the question node on the canvas.
export function conceptsForCq(graph, cqId) {
  const short = cqId.replace(/^cq:/, "");
  const ids = new Set();
  graph.edges.forEach((edge) => {
    if (edge.target === cqId && edge.type === "serves") ids.add(edge.source);
    if (edge.direct_concept_edge && Array.isArray(edge.cq_ids) && edge.cq_ids.includes(short)) {
      ids.add(edge.source);
      ids.add(edge.target);
    }
  });
  return ids;
}

// Union of the node types of every selected perspective; null when none restricts the types.
const lensTypes = (lenses) => {
  const types = new Set();
  [...lenses].forEach((key) => (LENSES.find((l) => l.key === key) || {}).types?.forEach((t) => types.add(t)));
  return types.size ? types : null;
};

// Apply the lens, question, type, review and search filters; returns the nodes and edges to draw.
export function computeSubgraph(graph, f) {
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  const includeMeta = f.lenses.has("provenance");
  let candidates = graph.nodes.filter((n) => n.type !== "competency_question" && (includeMeta || !META_TYPES.has(n.type)));
  if (f.cq !== "ALL") {
    const cqSet = conceptsForCq(graph, f.cq);
    const claimIds = includeMeta ? new Set(graph.edges.filter((e) => e.target === f.cq).map((e) => e.source)) : null;
    candidates = candidates.filter((n) => cqSet.has(n.id) || (claimIds && claimIds.has(n.id)));
  }
  let kept = new Set(candidates.map((n) => n.id));
  const primary = lensTypes(f.lenses);
  if (primary) {
    const seeds = new Set(candidates.filter((n) => primary.has(n.type)).map((n) => n.id));
    const expanded = new Set(seeds);
    graph.edges.forEach((e) => {
      if (!kept.has(e.source) || !kept.has(e.target)) return;
      if (seeds.has(e.source)) expanded.add(e.target);
      if (seeds.has(e.target)) expanded.add(e.source);
    });
    kept = expanded;
  }
  let nodes = candidates.filter((n) => {
    if (!kept.has(n.id)) return false;
    if (f.type !== "ALL" && n.type !== f.type) return false;
    if (f.review === "needs_re_review") return Boolean(n.needs_re_review);
    if (f.review === "disputed") return Boolean(n.disputed);
    return f.review === "ALL" || n.review_state === f.review;
  });
  const hasQuery = queryTokens(f.search).length > 0;
  let matchIds = new Set();
  let matchRank = new Map();
  if (hasQuery) {
    const allowed = new Set(nodes.map((n) => n.id));
    let hits = searchConcepts(graph, f.search, allowed);
    if (!hits.length) hits = searchConcepts(graph, f.search, null);
    matchIds = new Set(hits.map((n) => n.id));
    matchRank = new Map(hits.map((n, i) => [n.id, i]));
    const withNeighbours = new Set(matchIds);
    graph.edges.forEach((e) => {
      const s = nodeById.get(e.source);
      const t = nodeById.get(e.target);
      if (!s || !t || (!includeMeta && (META_TYPES.has(s.type) || META_TYPES.has(t.type)))) return;
      if (matchIds.has(e.source)) withNeighbours.add(e.target);
      if (matchIds.has(e.target)) withNeighbours.add(e.source);
    });
    nodes = graph.nodes.filter((n) => withNeighbours.has(n.id));
  }
  return { nodes, matchIds, matchRank, queryActive: hasQuery, includeMeta };
}

// Keep the most connected concepts (plus the selection and its neighbours) so the default view is readable.
export function limitToTop(graph, nodes, topN, keepId) {
  if (nodes.length <= topN) return nodes;
  const keep = new Set([...nodes].sort((a, b) => (b.concept_degree || 0) - (a.concept_degree || 0)
    || a.id.localeCompare(b.id)).slice(0, topN).map((n) => n.id));
  if (keepId) {
    keep.add(keepId);
    graph.edges.forEach((e) => {
      if (e.source === keepId) keep.add(e.target);
      if (e.target === keepId) keep.add(e.source);
    });
  }
  return nodes.filter((n) => keep.has(n.id));
}

// Keep only the chosen type families; an empty set keeps everything.
export function keepFamilies(nodes, chosen) {
  return chosen.size ? nodes.filter((n) => chosen.has(familyOf(n.type))) : nodes;
}

export function edgesAmong(graph, nodes, includeMeta) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  return graph.edges.filter((e) => {
    const s = byId.get(e.source);
    const t = byId.get(e.target);
    if (!s || !t) return false;
    return includeMeta || (!META_TYPES.has(s.type) && !META_TYPES.has(t.type));
  });
}
