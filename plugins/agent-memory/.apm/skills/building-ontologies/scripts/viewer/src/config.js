// Shared constants for the report viewer. No colours here: colours come from CSS tokens (palette.js).
export const META_TYPES = new Set(["competency_question", "assertion", "source"]);

export const LENSES = [
  { key: "concepts", label: "All concepts" },
  { key: "technologies", label: "Technologies and resources", types: ["resource"] },
  { key: "capabilities", label: "Capabilities and actions", types: ["capability", "action"] },
  { key: "policies", label: "Policies and constraints", types: ["policy", "guard"] },
  { key: "initiatives", label: "Initiatives and domains", types: ["initiative", "domain"] },
  { key: "provenance", label: "Sources and claims" },
];

export const TYPE_FAMILY = {
  resource: "resource", capability: "capability", action: "capability",
  policy: "policy", guard: "policy", initiative: "initiative", domain: "initiative",
  external_subject: "initiative", entity: "schema", attribute: "schema", relationship: "schema",
  metric: "schema", axiom: "schema", source: "source", assertion: "assertion",
};

// Fill and stroke are CSS custom property names; shape is a d3-shape symbol key.
export const FAMILY_STYLE = {
  resource: { fill: "--theme-blue-100", stroke: "--theme-gray-white", shape: "circle", label: "Resource" },
  capability: { fill: "--theme-blue-80", stroke: "--theme-gray-white", shape: "square", label: "Capability or action" },
  policy: { fill: "--theme-gold-100", stroke: "--theme-gray-110", shape: "diamond", label: "Policy or guard" },
  initiative: { fill: "--theme-gray-80", stroke: "--theme-gray-white", shape: "triangle", label: "Initiative or domain" },
  schema: { fill: "--theme-gray-white", stroke: "--theme-blue-100", shape: "circle", label: "Schema element" },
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

export const DEFAULT_TOP_N = 40;
export const LARGE_GRAPH = 300;
export const HUB_LABELS = 15;
export const LABEL_ZOOM = 1.6;
export const LIST_GROUP_PAGE = 50;
export const REVIEW_PAGE = 50;
