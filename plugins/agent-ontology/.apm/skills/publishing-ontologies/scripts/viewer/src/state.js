// Shared mutable state plus URL-hash sync so a reviewer can send a colleague a link to a view.
export const state = {
  graph: null,
  nodeById: new Map(),
  selectedId: null,
  tab: "overview",
  learnNode: null,
  explore: { lenses: new Set(), cq: "ALL", type: "ALL", review: "ALL", search: "", showAll: false, sample: false, listAll: false, families: new Set() },
  review: { status: "actionable", cq: "ALL", type: "ALL", sort: "risk", dir: "desc", page: 0 },
  listeners: {},
};

export const on = (name, fn) => { state.listeners[name] = fn; };
export const call = (name, ...args) => (state.listeners[name] ? state.listeners[name](...args) : undefined);

export function writeHash() {
  const e = state.explore;
  const p = new URLSearchParams();
  p.set("view", state.tab);
  if (state.tab === "learn" && state.learnNode) p.set("node", state.learnNode);
  if (state.selectedId) p.set("concept", state.selectedId);
  if (e.lenses.size) p.set("lens", [...e.lenses].join(","));
  if (e.families.size) p.set("types", [...e.families].join(","));
  if (e.cq !== "ALL") p.set("cq", e.cq);
  if (e.type !== "ALL") p.set("type", e.type);
  if (e.review !== "ALL") p.set("review", e.review);
  if (e.search) p.set("q", e.search);
  history.replaceState(null, "", `#${p.toString()}`);
}

export function readHash() {
  const p = new URLSearchParams(location.hash.replace(/^#/, ""));
  const e = state.explore;
  if (p.get("lens")) e.lenses = new Set(p.get("lens").split(","));
  if (p.get("types")) e.families = new Set(p.get("types").split(","));
  if (p.get("cq")) e.cq = p.get("cq");
  if (p.get("type")) e.type = p.get("type");
  if (p.get("review")) e.review = p.get("review");
  if (p.get("q")) e.search = p.get("q");
  if (p.get("node")) state.learnNode = p.get("node");
  if (p.get("concept") && state.nodeById.has(p.get("concept"))) state.selectedId = p.get("concept");
  return p.get("view");
}
