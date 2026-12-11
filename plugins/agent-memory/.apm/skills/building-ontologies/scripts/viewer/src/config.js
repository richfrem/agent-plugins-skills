// Shared constants for the report viewer. No colours here: colours come from CSS tokens (palette.js).
export const META_TYPES = new Set(["competency_question", "assertion", "source"]);

// Perspectives are presets for "Types shown". These defaults are domain-neutral. An area replaces them through
// `viewer.perspectives` and `viewer.family_labels` in ontology-area.yaml (see applyViewerConfig below), and a
// perspective with no concepts in the loaded area is hidden, so each ontology shows only what its content has.
export const LENSES = [
  { key: "concepts", label: "All concepts" },
  { key: "systems", label: "Systems and tools", families: ["resource", "application", "platform", "interface"] },
  { key: "work", label: "Workflows and steps", families: ["capability", "workflow", "step", "function", "topic"] },
  { key: "rules", label: "Rules and policies", families: ["policy", "rule", "legal", "access"] },
  { key: "people", label: "People and organizations", families: ["actor"] },
  { key: "records", label: "Data and records", families: ["schema"] },
  { key: "goals", label: "Goals and initiatives", families: ["initiative"] },
  { key: "areas", label: "Domains and areas", families: ["area"] },
  { key: "provenance", label: "Sources and claims" },
];

export const TYPE_FAMILY = {
  resource: "resource", capability: "capability", action: "capability",
  policy: "policy", guard: "policy", initiative: "initiative", domain: "area",
  external_subject: "initiative", entity: "schema", attribute: "schema", relationship: "schema",
  organization: "actor", role: "actor",
  metric: "schema", axiom: "schema", source: "source", assertion: "assertion",
};

// A node's `kind` (from node-kinds.json) refines its type into a plain-language family.
export const KIND_FAMILY = {
  application: "application", platform: "platform", interface: "interface",
  workflow: "workflow", step: "step", function: "function", manual_topic: "topic",
  rule: "rule", legal: "legal", access: "access",
};

// Fill and stroke are CSS custom property names; shape is a d3-shape symbol key.
export const FAMILY_STYLE = {
  application: { fill: "--viz-resource", stroke: "--theme-gray-white", shape: "circle", label: "Application" },
  platform: { fill: "--viz-resource", stroke: "--theme-gray-white", shape: "cross", label: "Tool or platform" },
  interface: { fill: "--viz-resource", stroke: "--theme-gray-white", shape: "wye", label: "Interface between systems" },
  resource: { fill: "--viz-resource", stroke: "--theme-gray-white", shape: "circle", label: "System or tool" },
  workflow: { fill: "--viz-capability", stroke: "--theme-gray-white", shape: "square", label: "Workflow" },
  step: { fill: "--viz-step", stroke: "--theme-gray-110", shape: "square", label: "Workflow step" },
  function: { fill: "--viz-capability", stroke: "--theme-gray-white", shape: "diamond", label: "Function or capability" },
  topic: { fill: "--viz-step", stroke: "--theme-gray-white", shape: "circle", label: "Manual topic" },
  capability: { fill: "--viz-capability", stroke: "--theme-gray-white", shape: "square", label: "Capability or action" },
  rule: { fill: "--viz-policy", stroke: "--theme-gray-110", shape: "diamond", label: "Business rule" },
  legal: { fill: "--viz-policy", stroke: "--theme-gray-white", shape: "square", label: "Authoritative source" },
  access: { fill: "--viz-policy", stroke: "--theme-gray-white", shape: "cross", label: "Access rule" },
  policy: { fill: "--viz-policy", stroke: "--theme-gray-110", shape: "diamond", label: "Policy or guard" },
  initiative: { fill: "--viz-initiative", stroke: "--theme-gray-white", shape: "triangle", label: "Goal or initiative" },
  area: { fill: "--viz-initiative", stroke: "--theme-gray-110", shape: "diamond", label: "Domain or area" },
  actor: { fill: "--viz-actor", stroke: "--theme-gray-white", shape: "star", label: "Person or organization" },
  schema: { fill: "--viz-entity", stroke: "--theme-gray-white", shape: "wye", label: "Data or record" },
  source: { fill: "--theme-gray-110", stroke: "--theme-gray-white", shape: "square", label: "Source" },
  assertion: { fill: "--theme-gray-70", stroke: "--theme-gray-white", shape: "circle", label: "Claim" },
};

const HUMAN = {
  needs_re_review: "Needs re-review", unreviewed: "Unreviewed", validated: "Validated",
  corrected: "Corrected", rejected: "Rejected", disputed: "Disputed", external_subject: "External subject",
  competency_question: "Question", eligible: "Eligible", blocked: "Blocked", excluded: "Excluded",
  assertion: "Claim", code_symbol: "Code", microsoft_learn: "Microsoft Learn",
};

export const humanize = (key) => HUMAN[key] || String(key).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

export const DEFAULT_TOP_N = 60;
export const LARGE_GRAPH = 300;
export const HUB_LABELS = 15;
export const LABEL_ZOOM = 1.6;
export const EDGE_LABEL_ZOOM = 1.3;
export const LIST_GROUP_PAGE = 50;
export const REVIEW_PAGE = 50;

// Apply an area's `viewer.perspectives` ([{key, label, families}]) and `viewer.family_labels` ({family: label}).
// Unknown families and malformed entries are ignored, so a bad manifest can never blank the explorer.
// LENSES is edited in place because other modules import it by reference.
export function applyViewerConfig(viewer) {
  if (!viewer || typeof viewer !== "object") return;
  const labels = viewer.family_labels;
  if (labels && typeof labels === "object") {
    Object.entries(labels).forEach(([fam, label]) => {
      if (FAMILY_STYLE[fam] && typeof label === "string" && label.trim()) FAMILY_STYLE[fam].label = label.trim();
    });
  }
  if (!Array.isArray(viewer.perspectives)) return;
  const seen = new Set(["concepts", "provenance"]);
  const custom = [];
  viewer.perspectives.forEach((p) => {
    if (!p || typeof p.key !== "string" || typeof p.label !== "string" || seen.has(p.key)) return;
    const families = (Array.isArray(p.families) ? p.families : []).filter((f) => FAMILY_STYLE[f] && f !== "source" && f !== "assertion");
    if (!families.length) return;
    seen.add(p.key);
    custom.push({ key: p.key, label: p.label.trim(), families });
  });
  if (!custom.length) return;
  const provenance = LENSES.find((l) => l.key === "provenance");
  const provLabel = typeof viewer.provenance_label === "string" && viewer.provenance_label.trim();
  LENSES.splice(0, LENSES.length, { key: "concepts", label: "All concepts" }, ...custom,
    { ...provenance, label: provLabel || provenance.label });
}
