import { humanize } from "./config.js";

// Create an element with attributes and optional text (always via textContent, never innerHTML).
export function el(tag, attrs, text) {
  const node = document.createElement(tag);
  if (attrs) {
    Object.entries(attrs).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : String(v));
    });
  }
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

export function safeHref(raw) {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  return /^https?:\/\//i.test(trimmed) ? trimmed : null;
}

export function shortLabel(node, max = 26) {
  const raw = String(node.label || node.id).replace(/^\[[^\]]+\]\s*/, "");
  return raw.length > max ? `${raw.slice(0, max - 2)}…` : raw;
}

const compact = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");

// Split CamelCase names into words, but keep mixed-case acronyms such as eCatalog or eServices whole.
export function spaceName(raw) {
  return String(raw).split(/(\s+)/).map((tok) => (/^[A-Z]+[a-z]{1,2}[A-Z]+$/.test(tok) ? tok
    : tok.replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2"))).join("");
}
const STOP_WORDS = new Set(["of", "and", "the", "for", "with"]);
const initials = (s) => s.split(/[\s-]+/).filter((w) => w && !STOP_WORDS.has(w.toLowerCase())).map((w) => w[0]).join("").toUpperCase();

// Expansions hidden inside an alias: "OMS (Order Management ...)", "OMS-Returns ...", "Returns ... (OMS)".
function aliasExpansions(alias, short) {
  const out = [];
  const paren = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(alias);
  const base = paren && compact(paren[1]) === compact(short) ? paren[2] : paren ? paren[1] : alias;
  const stripped = base.replace(new RegExp(`^${short.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*[-:]\\s*`, "i"), "");
  out.push(stripped.trim());
  return out.filter((s) => s && compact(s) !== compact(short));
}

// Best human-readable full name for a node from its exact aliases, or null.
// Prefers an expansion whose initials spell the acronym, then the most repeated one.
export function fullName(node) {
  const short = String(node.label || node.id).replace(/^\[[^\]]+\]\s*/, "");
  const counts = new Map();
  (node.aliases || []).forEach((a) => aliasExpansions(String(a), short).forEach((e) => {
    const key = e.toLowerCase();
    const cur = counts.get(key) || { text: e, n: 0 };
    cur.n += 1;
    counts.set(key, cur);
  }));
  const spaced = [...counts.values()].filter((c) => /\s/.test(c.text) && c.text.length > short.length + 3 && c.text.length <= 64
    && !/[/+:()]/.test(c.text) && !STOP_WORDS.has(c.text.split(/\s+/).pop().toLowerCase()));
  const spelled = spaced.filter((c) => initials(c.text) === short.toUpperCase());
  const pool = spelled.length ? spelled : spaced.filter((c) => compact(c.text).includes(compact(short)));
  pool.sort((a, b) => b.n - a.n);
  return pool.length ? pool[0].text : null;
}

// One-line summary for a list row: the first sentence of the definition or description, trimmed.
export function blurb(node, max = 90) {
  const text = String(node.definition || node.description || "").replace(/\s+/g, " ").trim();
  if (!text) return null;
  const first = text.split(/(?<=[.!?])\s/)[0].replace(/[.!?]$/, "");
  return first.length > max ? `${first.slice(0, max - 1).trimEnd()}…` : first;
}

export function hashPos(id, idx) {
  let h = 2166136261 ^ idx;
  for (let i = 0; i < id.length; i += 1) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const angle = ((h >>> 0) % 360) * (Math.PI / 180);
  const radius = 110 + ((h >>> 8) % 210);
  return { x: 420 + Math.cos(angle) * radius, y: 300 + Math.sin(angle) * radius };
}

// Review and promotion states shown as BC tags (sentence case, no brackets).
export function tagClass(state) {
  if (["validated", "corrected", "eligible"].includes(state)) return "tag-green";
  if (["rejected", "blocked", "disputed", "excluded"].includes(state)) return "tag-red";
  if (state === "needs_re_review") return "tag-yellow";
  return "tag-gray";
}

export function tag(state, text) {
  return el("span", { class: `tag ${tagClass(state)}` }, text || humanize(state));
}

export const plural = (n, one, many) => `${n.toLocaleString("en-CA")} ${n === 1 ? one : many || `${one}s`}`;

// Spreadsheet formula characters at the start of a cell are neutralised before CSV export.
export function csvCell(value) {
  let s = String(value ?? "");
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return `"${s.replace(/"/g, '""')}"`;
}

export function announce(message) {
  const box = document.getElementById("announce");
  if (box) box.textContent = message;
}

// Citations for an edge: its own, or (in the slim HTML payload) those held once on the assertion node.
export function edgeRefs(graphNodes, edge) {
  if (edge.evidence_refs) return edge.evidence_refs;
  const holder = edge.assertion_id && graphNodes.get(`assertion:${edge.assertion_id}`);
  return (holder && holder.evidence_refs) || [];
}

export function copyAnalysisRequest(req, btn) {
  const payload = JSON.stringify(req);
  const done = () => {
    const orig = btn.textContent;
    btn.textContent = "Copied";
    announce(`Copied analysis request for ${req.concept_id || req.op}`);
    setTimeout(() => { btn.textContent = orig; }, 1400);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(payload).then(done).catch(() => done());
  } else {
    done();
  }
}

// The name shown to people. IDs appear only in the "ID" fact row and the CSV ID column.
export function displayLabel(node, max) {
  const raw = String((node && (node.display_label || node.label)) || (node && node.id) || "").replace(/^\[[^\]]+\]\s*/, "");
  return max && raw.length > max ? `${raw.slice(0, max - 1)}…` : raw;
}
