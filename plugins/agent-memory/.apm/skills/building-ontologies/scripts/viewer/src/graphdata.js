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

export const FOCUS_NEIGHBOR_LIMIT = 24;

export function rankSearchConcepts(graph, query, allowedIds) {
  const tokens = queryTokens(query);
  if (!tokens.length) return { hits: [], exactIds: new Set(), isUniqueExact: false };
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
    const shortId = String(n.id).includes(":") ? String(n.id).split(":").slice(1).join(":") : String(n.id);
    const exactForms = [shortId, n.label, ...(n.aliases || [])].map(normalizeSearchText).filter(Boolean);
    const compactExact = exactForms.map((s) => s.replace(/\s+/g, ""));
    const weakForms = (n.weak_aliases || []).map(normalizeSearchText).filter(Boolean);
    const exact = exactForms.includes(phrase) || compactExact.includes(compactPhrase) ? 1 : 0;
    const weakExact = !exact && weakForms.includes(phrase) ? 1 : 0;
    const aliasText = [...(n.aliases || []), ...(n.weak_aliases || [])].join(" ");
    const primary = normalizeSearchText(`${n.id} ${n.label || ""} ${aliasText} ${n.definition || ""} ${n.tool || ""} ${n.locator || ""}`);
    const primaryCompact = primary.replace(/\s+/g, "");
    const full = `${primary} ${normalizeSearchText(edgeText.get(n.id) || "")}`;
    const fullCompact = full.replace(/\s+/g, "");
    const labelNorm = normalizeSearchText(n.label || shortId) || phrase;
    const specificity = phrase.length / Math.max(phrase.length, labelNorm.length);
    let matched = 0;
    let score = exact ? 1000 : (weakExact ? 400 : 0);
    if (primary.includes(phrase) || primaryCompact.includes(compactPhrase)) score += 100;
    else if (full.includes(phrase) || fullCompact.includes(compactPhrase)) score += 5;
    tokens.forEach((t) => {
      if (primary.includes(t) || primaryCompact.includes(t)) { matched += 1; score += 10; }
      else if (full.includes(t) || fullCompact.includes(t)) { matched += 1; score += 1; }
    });
    score += specificity * 5;
    const row = { node: n, exact, score };
    if (matched === tokens.length) all.push(row);
    else if (matched > 0) partial.push(row);
  });
  const pool = all.length ? all : partial;
  pool.sort((a, b) => b.exact - a.exact || b.score - a.score || (b.node.concept_degree || 0) - (a.node.concept_degree || 0) || a.node.id.localeCompare(b.node.id));
  const exactIds = new Set(pool.filter((s) => s.exact).map((s) => s.node.id));
  return { hits: pool.map((s) => s.node), exactIds, isUniqueExact: exactIds.size === 1 };
}

export function searchConcepts(graph, query, allowedIds) {
  return rankSearchConcepts(graph, query, allowedIds).hits;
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

// Union of the type families of every selected perspective; null when none restricts the types.
export const lensTypes = (lenses) => {
  const types = new Set();
  [...lenses].forEach((key) => (LENSES.find((l) => l.key === key) || {}).families?.forEach((t) => types.add(t)));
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
    const seeds = new Set(candidates.filter((n) => primary.has(familyOf(n))).map((n) => n.id));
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
  let exactIds = new Set();
  let isUniqueExact = false;
  let topMatchId = null;
  let matchRank = new Map();
  if (hasQuery) {
    const allowed = new Set(nodes.map((n) => n.id));
    let ranked = rankSearchConcepts(graph, f.search, allowed);
    if (!ranked.hits.length) ranked = rankSearchConcepts(graph, f.search, null);
    const hits = ranked.hits;
    exactIds = ranked.exactIds;
    isUniqueExact = ranked.isUniqueExact;
    topMatchId = hits.length ? hits[0].id : null;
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
  return { nodes, matchIds, exactIds, isUniqueExact, topMatchId, matchRank, queryActive: hasQuery, includeMeta };
}

const ROLE_WEIGHT = { policy: 0, verification: 1, observation: 2, guidance: 3, implementation: 4 };

// Return `focusId` plus its top `limit` meaningful neighbors, keeping disputed/policy edges first.
export function focusNeighborhood(graph, focusId, limit = FOCUS_NEIGHBOR_LIMIT, includeMeta = false, allowedIds = null) {
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const focusNode = byId.get(focusId);
  if (!focusNode) return { nodes: [], totalNeighbors: 0 };
  const rankedNeighbors = new Map();
  graph.edges.forEach((e) => {
    const s = byId.get(e.source);
    const t = byId.get(e.target);
    if (!s || !t || (!includeMeta && (META_TYPES.has(s.type) || META_TYPES.has(t.type)))) return;
    const other = e.source === focusId ? t : (e.target === focusId ? s : null);
    if (!other || other.id === focusId || (allowedIds && !allowedIds.has(other.id))) return;
    const disputed = e.disputed ? 1 : 0;
    const rolePri = ROLE_WEIGHT[e.authority_role] ?? 9;
    const prev = rankedNeighbors.get(other.id);
    if (!prev || disputed > prev.disputed || (disputed === prev.disputed && rolePri < prev.rolePri)) {
      rankedNeighbors.set(other.id, { node: other, disputed, rolePri });
    }
  });
  const sorted = [...rankedNeighbors.values()].sort(
    (a, b) => b.disputed - a.disputed || a.rolePri - b.rolePri || (b.node.concept_degree || 0) - (a.node.concept_degree || 0) || a.node.id.localeCompare(b.node.id)
  );
  return {
    nodes: [focusNode, ...sorted.slice(0, limit).map((r) => r.node)],
    totalNeighbors: sorted.length,
  };
}

const byDegree = (a, b) => (b.concept_degree || 0) - (a.concept_degree || 0) || a.id.localeCompare(b.id);

// Take up to `count` nodes, one type at a time, most connected first, so no type is crowded out.
function mixOfTypes(nodes, count) {
  const queues = new Map();
  [...nodes].sort(byDegree).forEach((n) => queues.set(n.type, [...(queues.get(n.type) || []), n]));
  const picked = [];
  for (let i = 0; picked.length < count && picked.length < nodes.length; i += 1) {
    queues.forEach((queue) => { if (i < queue.length && picked.length < count) picked.push(queue[i]); });
  }
  return picked;
}

// Reduce a large view to a readable sample (plus the selection and its neighbours). With a perspective
// selected, two thirds are its own types and the rest are the concepts most linked to those.
export function limitToTop(graph, nodes, topN, keepId, primary = null) {
  if (nodes.length <= topN) return nodes;
  const own = primary ? nodes.filter((n) => primary.has(familyOf(n))) : [];
  const seeds = mixOfTypes(own.length ? own : nodes, own.length ? Math.ceil((topN * 2) / 3) : topN);
  const keep = new Set(seeds.map((n) => n.id));
  if (own.length) {
    const links = new Map();
    graph.edges.forEach((e) => {
      if (keep.has(e.source)) links.set(e.target, (links.get(e.target) || 0) + 1);
      if (keep.has(e.target)) links.set(e.source, (links.get(e.source) || 0) + 1);
    });
    nodes.filter((n) => !keep.has(n.id) && !primary.has(familyOf(n)) && links.has(n.id))
      .sort((a, b) => links.get(b.id) - links.get(a.id) || byDegree(a, b))
      .slice(0, topN - keep.size)
      .forEach((n) => keep.add(n.id));
  }
  if (keepId) {
    keep.add(keepId);
    graph.edges.forEach((e) => {
      if (e.source === keepId) keep.add(e.target);
      if (e.target === keepId) keep.add(e.source);
    });
  }
  return nodes.filter((n) => keep.has(n.id));
}

// Steps and manual topics are detail; they appear only when their chip is switched on.
export const DETAIL_FAMILIES = new Set(["step", "topic"]);

// Keep only the chosen type families; an empty set keeps everything except detail families.
export function keepFamilies(nodes, chosen) {
  return chosen.size ? nodes.filter((n) => chosen.has(familyOf(n))) : nodes.filter((n) => !DETAIL_FAMILIES.has(familyOf(n)));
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
