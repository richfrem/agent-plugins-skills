import { META_TYPES, REVIEW_PAGE, humanize } from "./config.js";
import { state } from "./state.js";
import { el, tag, csvCell, plural } from "./util.js";
import { inspectNode } from "./inspector.js";

// Claims named in summary.conflicts, so the first page's conflict count matches the queue.
const conflictIds = () => new Set((state.graph.summary.conflicts || []).flatMap((c) => [c.assertion_id, c.target_id])
  .map((id) => (String(id).startsWith("assertion:") ? id : `assertion:${id}`)));

// Risk order for the "riskiest first" hand-off: disputed, blocked, needs re-review, then unreviewed by reach.
export function riskScore(node, cqCount) {
  let score = 0;
  if (node.type !== "assertion" && node.promotion_status && node.promotion_status !== "eligible") score += 200;
  if (node.disputed) score += 100;
  if (node.promotion_status === "blocked") score += 80;
  if (node.needs_re_review) score += 60;
  if (node.review_state === "unreviewed") score += 40;
  return score + Math.min(node.concept_degree || 0, 30) + 5 * cqCount;
}

function buildRows() {
  const cqByNode = new Map();
  state.graph.edges.forEach((e) => {
    if (typeof e.target === "string" && e.target.startsWith("cq:")) {
      cqByNode.set(e.source, [...(cqByNode.get(e.source) || []), e.target.slice(3)]);
    }
  });
  return state.graph.nodes
    .filter((n) => n.review_state && n.review_state !== "n/a" && n.type !== "competency_question" && !(META_TYPES.has(n.type) && n.type === "source"))
    .map((n) => {
      const cqs = cqByNode.get(n.id) || [];
      return { node: n, cqs, risk: riskScore(n, cqs.length), evidence: (n.evidence_refs || []).length };
    });
}

function matches(row, f) {
  const n = row.node;
  if (f.type !== "ALL" && n.type !== f.type) return false;
  if (f.cq !== "ALL" && !row.cqs.includes(f.cq.replace(/^cq:/, ""))) return false;
  if (f.status === "ALL") return true;
  if (f.status === "actionable") return Boolean(n.disputed || n.needs_re_review || n.promotion_status === "blocked");
  if (f.status === "needs_re_review") return Boolean(n.needs_re_review);
  if (f.status === "disputed") return Boolean(n.disputed);
  if (f.status === "gating") return n.type !== "assertion" && n.type !== "competency_question" && Boolean(n.promotion_status) && n.promotion_status !== "eligible";
  if (f.status === "blocked") return n.promotion_status === "blocked";
  if (f.status === "conflict") return conflictIds().has(n.id);
  return n.review_state === f.status;
}

const SORTERS = {
  risk: (a, b) => a.risk - b.risk,
  item: (a, b) => String(a.node.label).localeCompare(String(b.node.label)),
  type: (a, b) => a.node.type.localeCompare(b.node.type),
  status: (a, b) => String(a.node.review_state).localeCompare(String(b.node.review_state)),
  evidence: (a, b) => a.evidence - b.evidence,
};

export function filteredRows() {
  const f = state.review;
  const dir = f.dir === "asc" ? 1 : -1;
  return buildRows().filter((r) => matches(r, f)).sort((a, b) => dir * SORTERS[f.sort](a, b) || String(a.node.id).localeCompare(String(b.node.id)));
}

function select(id, label, options, value, onChange) {
  const field = el("div", { class: "field" });
  field.appendChild(el("label", { for: id }, label));
  const sel = el("select", { id });
  options.forEach(([v, t]) => sel.appendChild(el("option", { value: v }, t)));
  sel.value = value;
  sel.addEventListener("change", () => onChange(sel.value));
  field.appendChild(sel);
  return field;
}

function downloadCsv(rows) {
  const lines = [["Item", "ID", "Type", "Status", "Questions served", "Evidence count", "Risk score"].map(csvCell).join(",")];
  rows.forEach((r) => lines.push([r.node.label, r.node.id, humanize(r.node.type), humanize(r.node.review_state), r.cqs.join(" "), r.evidence, r.risk].map(csvCell).join(",")));
  const url = URL.createObjectURL(new Blob([`${lines.join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  const a = el("a", { href: url, download: "review-queue.csv" });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function headerCell(key, text, f, rerender) {
  const th = el("th", { scope: "col", "aria-sort": f.sort === key ? (f.dir === "asc" ? "ascending" : "descending") : "none" });
  const b = el("button", { class: "btn-link sort", type: "button" }, text);
  b.addEventListener("click", () => {
    f.dir = f.sort === key && f.dir === "desc" ? "asc" : "desc";
    f.sort = key;
    f.page = 0;
    rerender();
  });
  th.appendChild(b);
  return th;
}

export function renderReview() {
  const root = document.getElementById("view-review");
  const f = state.review;
  const rerender = () => renderReview();
  root.textContent = "";
  root.appendChild(el("h2", null, "Review queue"));
  root.appendChild(el("p", { class: "hint" }, "Focused on items needing a decision (open conflicts, stale sources, or blocked items). Switch Status to All statuses or Unreviewed to browse all repo-cited claims."));
  const cqs = (state.graph.summary.cq_coverage || []).map((c) => [`cq:${c.id}`, c.id]);
  const types = [...new Set(buildRows().map((r) => r.node.type))].sort().map((t) => [t, humanize(t)]);
  const bar = el("div", { class: "filter-bar inline" });
  bar.appendChild(select("rq-status", "Status", [["actionable", "Needs attention (conflicts, stale, blocked)"], ["gating", "Blocks promotion"], ["conflict", "Conflicts between sources"], ["blocked", "Blocked"], ["disputed", "Disputed / conflicts"], ["needs_re_review", "Needs re-review"], ["ALL", "All statuses"], ["unreviewed", "Unreviewed"], ["validated", "Validated"], ["corrected", "Corrected"], ["rejected", "Rejected"]], f.status, (v) => { f.status = v; f.page = 0; rerender(); }));
  bar.appendChild(select("rq-cq", "Question", [["ALL", "All questions"], ...cqs], f.cq, (v) => { f.cq = v; f.page = 0; rerender(); }));
  bar.appendChild(select("rq-type", "Type", [["ALL", "All types"], ...types], f.type, (v) => { f.type = v; f.page = 0; rerender(); }));
  const rows = filteredRows();
  const csv = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Download CSV");
  csv.addEventListener("click", () => downloadCsv(rows));
  bar.appendChild(csv);
  root.appendChild(bar);
  root.appendChild(el("p", { class: "result-count", "aria-live": "polite" }, `${plural(rows.length, "item")} match`));
  const table = el("table", { class: "data-table" });
  const head = el("tr");
  head.appendChild(headerCell("item", "Item", f, rerender));
  head.appendChild(headerCell("type", "Type", f, rerender));
  head.appendChild(headerCell("status", "Status", f, rerender));
  head.appendChild(el("th", { scope: "col" }, "Questions served"));
  head.appendChild(headerCell("evidence", "Evidence", f, rerender));
  head.appendChild(headerCell("risk", "Risk", f, rerender));
  head.appendChild(el("th", { scope: "col" }, "Action"));
  table.appendChild(el("thead")).appendChild(head);
  const body = el("tbody");
  rows.slice(f.page * REVIEW_PAGE, (f.page + 1) * REVIEW_PAGE).forEach((r) => {
    const tr = el("tr");
    tr.appendChild(el("td", { class: "code" }, r.node.label));
    tr.appendChild(el("td", null, humanize(r.node.type)));
    const st = el("td");
    st.appendChild(tag(r.node.disputed ? "disputed" : r.node.needs_re_review ? "needs_re_review" : r.node.review_state));
    tr.appendChild(st);
    tr.appendChild(el("td", null, r.cqs.join(", ") || "None"));
    tr.appendChild(el("td", null, String(r.evidence)));
    tr.appendChild(el("td", null, String(r.risk)));
    const act = el("td");
    const b = el("button", { class: "btn btn-outline btn-sm", type: "button", "aria-label": `Inspect ${r.node.label}` }, "Inspect");
    b.addEventListener("click", () => inspectNode(r.node.id, true));
    act.appendChild(b);
    tr.appendChild(act);
    body.appendChild(tr);
  });
  table.appendChild(body);
  root.appendChild(table);
  const pages = Math.max(1, Math.ceil(rows.length / REVIEW_PAGE));
  const pager = el("div", { class: "pager" });
  const prev = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Previous");
  const next = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Next");
  prev.disabled = f.page === 0;
  next.disabled = f.page >= pages - 1;
  prev.addEventListener("click", () => { f.page -= 1; rerender(); });
  next.addEventListener("click", () => { f.page += 1; rerender(); });
  pager.append(prev, el("span", null, ` Page ${f.page + 1} of ${pages} `), next);
  root.appendChild(pager);
}
