import { META_TYPES, humanize } from "./config.js";
import { state, call } from "./state.js";
import { el, plural, copyAnalysisRequest, shortLabel, displayLabel } from "./util.js";
import { switchTab } from "./tabs.js";
import { inspectNode } from "./inspector.js";
import { renderLearn } from "./learn.js";

// First page. Order: what this report is (hero), where this one stands and key findings. The learning
// material and the worked example live in the "Learn ontologies" view (learn.js). Counts come from `summary.counts`.

const pct = (n, d) => (d ? Math.round((1000 * n) / d) / 10 : 0);
const num = (n) => Number(n || 0).toLocaleString("en-CA");

function toReview(status) {
  Object.assign(state.review, { status, cq: "ALL", type: "ALL", page: 0, sort: "risk", dir: "desc" });
  call("review-filters-changed");
  switchTab("review");
}

function openInGraph(nodeId) {
  const node = state.nodeById.get(nodeId);
  Object.assign(state.explore, { search: node ? displayLabel(node) : "", showAll: false });
  state.selectedId = nodeId;
  call("filters-changed");
  switchTab("explore");
  inspectNode(nodeId, false);
}

function conflictTargetId(id) {
  if (state.nodeById.has(id)) return id;
  if (state.nodeById.has(`assertion:${id}`)) return `assertion:${id}`;
  return id;
}

// Hero: what this report is, in one breath. When narrative sections are supplied, metrics sit below in standing().
function hero(graph) {
  const o = graph.ontology || {};
  const ov = graph.overview || {};
  const c = graph.summary.counts || {};
  const hasNarrative = Array.isArray(ov.sections) && ov.sections.length > 0;
  const sec = el("section", { class: "ix-hero", "aria-labelledby": "page-title" });
  sec.appendChild(el("p", { class: "ix-eyebrow" }, ov.eyebrow || `Ontology review · ${humanize(o.status || "draft")} · Version ${o.version || "0"}`));
  sec.appendChild(el("h1", { id: "page-title" }, ov.title || o.name || "Knowledge area"));
  sec.appendChild(el("p", { class: "ix-lead" }, ov.decisions || "A map of what is known about this subject, built from its sources."));
  sec.appendChild(el("p", null, ov.intro_note || "Every statement in this report links back to the source and the quote it came from, so you can check it."));
  if (!hasNarrative) {
    const stats = el("ul", { class: "ix-stats", "aria-label": "Size of this ontology" });
    [["concepts", "concepts"], ["links", "links between them"], ["claims", "source-cited claims"], ["sources", "sources"]].forEach(([k, label]) => {
      const li = el("li");
      li.appendChild(el("span", { class: "ix-stat-num" }, num(c[k])));
      li.appendChild(el("span", { class: "ix-stat-label" }, label));
      stats.appendChild(li);
    });
    sec.appendChild(stats);
  }
  const acts = el("div", { class: "actions" });
  const start = el("button", { class: "btn btn-primary", type: "button" }, "What is an ontology?");
  start.addEventListener("click", () => { state.learnNode = "ontology"; renderLearn(graph, { openInGraph }); switchTab("learn"); });
  const explore = el("button", { class: "btn btn-outline", type: "button" }, "Explore the graph");
  explore.addEventListener("click", () => switchTab("explore"));
  const qs = el("button", { class: "btn btn-outline", type: "button" }, "Questions & coverage");
  qs.addEventListener("click", () => switchTab("questions"));
  const review = el("button", { class: "btn btn-outline", type: "button" }, "Open the review queue");
  review.addEventListener("click", () => toReview("actionable"));
  acts.append(start, explore, qs, review);
  sec.appendChild(acts);
  return sec;
}

// Compact contextual prompt generator at the top of Ask & explore (offline, domain-neutral).
function askThisOntology(graph) {
  const o = graph.ontology || {};
  const ov = graph.overview || {};
  const fp = (graph.summary && graph.summary.export_fingerprint) || "unknown";
  const areaId = (graph.summary && graph.summary.area_id) || o.name || "ontology-area";
  const areaTitle = ov.title || o.name || areaId;
  const cachedIds = new Set((graph.answers || []).filter((a) => a && a.cq_id && a.summary).map((a) => a.cq_id));

  const sec = el("section", { class: "ask-box", "aria-labelledby": "ask-heading" });
  sec.appendChild(el("h1", { id: "ask-heading" }, "Ask & explore"));
  sec.appendChild(el("p", { class: "ix-lead" }, "Explore existing knowledge or investigate a new question about this subject using your preferred AI agent (offline—no backend or API keys)."));

  const input = el("textarea", {
    rows: "3",
    class: "ask-input",
    placeholder: "Ask a question about this domain, system, policy, or workflow…",
    "aria-label": "Question for this ontology",
  });

  // Suggest only unanswered/unexplored questions (never suggest already-answered CQs as "new").
  const unansweredCqs = (graph.summary.cq_coverage || [])
    .filter((c) => !cachedIds.has(c.id))
    .map((c) => c.question);
  const suggestions = Array.isArray(ov.suggested_questions) && ov.suggested_questions.length
    ? ov.suggested_questions.slice(0, 3)
    : unansweredCqs.slice(0, 3);
  if (suggestions.length) {
    const sugBox = el("div", { class: "ask-suggestions" });
    sugBox.appendChild(el("span", { class: "hint" }, "Explore further:"));
    const sugList = el("div", { class: "ask-suggestions-list" });
    suggestions.forEach((q) => {
      const link = el("button", { class: "btn-link", type: "button" }, q);
      link.addEventListener("click", () => { input.value = q; buildPrompt(); });
      sugList.appendChild(link);
    });
    sugBox.appendChild(sugList);
    sec.appendChild(sugBox);
  }

  const modeRow = el("div", { class: "ask-modes", role: "radiogroup", "aria-label": "Investigation mode" });
  const rOnly = el("input", { type: "radio", name: "ask-mode", id: "ask-mode-only", value: "readonly", checked: "checked" });
  const rExtend = el("input", { type: "radio", name: "ask-mode", id: "ask-mode-extend", value: "extend" });
  const lOnly = el("label", { for: "ask-mode-only" });
  lOnly.append(rOnly, " Answer and save new Q&A to answers.json (keeps canonical ontology read-only)");
  const lExtend = el("label", { for: "ask-mode-extend" });
  lExtend.append(rExtend, " Answer and extend the canonical ontology (updates sources/claims)");
  modeRow.append(lOnly, lExtend);

  const preview = el("textarea", {
    class: "ask-preview",
    rows: "8",
    readonly: "readonly",
    hidden: "hidden",
    "aria-label": "Generated agent prompt",
  });
  const reloadHint = el("p", { class: "hint", hidden: "hidden" }, "After your external agent completes authorized updates and regenerates this HTML file, click \"↻ Reload report\" in the header to re-read it from disk. Reloading does not refresh the underlying ontology knowledge.");

  const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button", hidden: "hidden" }, "Copy prompt");

  function buildPrompt() {
    const question = (input.value || "").trim() || "<Enter your question>";
    const extend = rExtend.checked;
    const lines = [
      `Ontology area: ${areaTitle} (${areaId})`,
      `Export fingerprint: ${fp} | Version: ${o.version || "0"} | Classification: ${(graph.summary && graph.summary.max_classification) || "internal"}`,
      `Question: ${question}`,
      "",
      extend
        ? "Mode: Answer and extend canonical ontology (use querying-ontologies, then building-ontologies if new evidence is authorized)."
        : "Mode: Answer and cache unique Q&A (use querying-ontologies; keep ontology.yaml/sources.yaml/assertions.json read-only, save new unique Q&A to answers.json).",
      "",
      "Instructions:",
      "1. Locate the active ontology-area.yaml manifest and verify export_fingerprint.",
      "2. Check answers.json first (CAG-first) for a current matching answer before deep re-synthesis.",
      "3. Check whether this question matches an existing competency question (CQ), then run query_ontology.py deterministically.",
      "4. Separate established facts, inference, contradictions, and missing evidence. Cite source_id@revision, locator, and claim IDs.",
      "5. Never answer solely from general model knowledge while implying it came from the ontology. Do not include restricted text beyond the ceiling.",
    ];
    if (extend) {
      lines.push(
        "6. If authorized to extend: reuse an overlapping CQ or add a new CQ; add evidenced claims via building-ontologies preserving provenance, stable IDs, human overrides, and unreviewed status.",
        `7. Save the cited article in answers.json (per publishing-ontologies/assets/answers.schema.json: concise summary plus optional table/bullets/sections and gap_note, plain text only, status: "llm_generated"; never overwrite a validated entry), validate, and regenerate the same HTML output the user is viewing (current report: ${window.location.href.split("#")[0]}) or explicitly report if written to a different path.`
      );
    } else {
      lines.push(
        `6. If this is a unique question not yet in answers.json, append it per publishing-ontologies/assets/answers.schema.json (id, question, concise summary, optional table/bullets/sections, claim_ids, gap_note, export_fingerprint, generated_on, generated_by: "llm", status: "llm_generated" — plain text only, never overwriting a validated entry), and regenerate the same HTML output (${window.location.href.split("#")[0]}) so Reload report displays it.`
      );
    }
    preview.value = lines.join("\n");
    preview.hidden = false;
    reloadHint.hidden = false;
    copyBtn.hidden = false;
    return preview.value;
  }

  const acts = el("div", { class: "actions" });
  const genBtn = el("button", { class: "btn btn-primary", type: "button" }, "Generate prompt");
  genBtn.addEventListener("click", () => { buildPrompt(); preview.select(); });
  copyBtn.addEventListener("click", async () => {
    const text = buildPrompt();
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch (_e) {
      preview.select();
      ok = document.execCommand("copy");
    }
    copyBtn.textContent = ok ? "Copied prompt" : "Select text below to copy";
    setTimeout(() => { copyBtn.textContent = "Copy prompt"; }, 2000);
  });
  acts.append(genBtn, copyBtn);

  sec.append(input, modeRow, acts, preview, reloadHint);
  return sec;
}

// Optional data-driven narrative sections from ontology-area.yaml (`overview.sections`).
function narrativeSections(graph) {
  const ov = graph.overview || {};
  const list = Array.isArray(ov.sections) ? ov.sections : [];
  if (!list.length) return [];
  return list.map((s) => {
    const sec = el("section", { class: "brief-section" });
    if (s.heading) sec.appendChild(el("h2", null, s.heading));
    if (s.lead) sec.appendChild(el("p", null, s.lead));
    if (Array.isArray(s.steps) && s.steps.length) {
      const flow = el("div", { class: "cq-flow" });
      s.steps.forEach((step, idx) => {
        if (idx > 0) flow.appendChild(el("span", { class: "hint", "aria-hidden": "true" }, "→"));
        flow.appendChild(el("span", { class: "tag tag-blue" }, step));
      });
      sec.appendChild(flow);
    }
    if (Array.isArray(s.items) && s.items.length) {
      const grid = el("div", { class: "brief-grid" });
      s.items.forEach((item) => {
        const card = el("div", { class: "card brief-card" });
        if (item.tag) card.appendChild(el("span", { class: `tag ${FINDING_BADGE[item.kind] || "tag-blue"}` }, item.tag));
        if (item.label) card.appendChild(el("h3", null, item.label));
        if (item.text) card.appendChild(el("p", { class: "brief-card-text" }, item.text));
        grid.appendChild(card);
      });
      sec.appendChild(grid);
    }
    if (s.note) {
      const box = el("div", { class: "callout" });
      box.appendChild(el("p", null, s.note));
      sec.appendChild(box);
    }
    if (s.link && s.link.tab) {
      const btn = el("button", { class: "btn-link", type: "button" }, s.link.label || "Explore further");
      btn.addEventListener("click", () => switchTab(s.link.tab));
      sec.appendChild(btn);
    }
    return sec;
  });
}

// Where it stands: what gates promotion (model elements) kept apart from the claims backlog.
function standing(graph) {
  const c = graph.summary.counts || {};
  const ov = graph.overview || {};
  const hasNarrative = Array.isArray(ov.sections) && ov.sections.length > 0;
  const ready = Boolean(graph.summary.promotion_ready);
  const sec = el("section", { class: "brief-section", "aria-labelledby": "ix-standing-h" });
  sec.appendChild(el("h2", { id: "ix-standing-h" }, hasNarrative ? "Knowledge quality and review status" : "Where this ontology stands"));
  if (hasNarrative) {
    const stats = el("ul", { class: "ix-stats", "aria-label": "Size of this ontology" });
    [["concepts", "concepts"], ["links", "links between them"], ["claims", "source-cited claims"], ["sources", "sources"]].forEach(([k, label]) => {
      const li = el("li");
      li.appendChild(el("span", { class: "ix-stat-num" }, num(c[k])));
      li.appendChild(el("span", { class: "ix-stat-label" }, label));
      stats.appendChild(li);
    });
    sec.appendChild(stats);
  }
  const box = el("div", { class: `alert ${ready ? "alert-success" : "alert-warning"}`, role: "status" });
  box.appendChild(el("h3", null, ready ? "Ready to promote" : "Draft knowledge model · Expert review pending"));
  const level = graph.summary.readiness;
  if (level === "schema_valid") {
    box.appendChild(el("p", null, "The structure checks out. This draft is ready for learning, querying, and graph exploration. Some model elements still need expert review (or executable action details) before formal promotion or automated execution."));
  } else if (level === "invalid") {
    box.appendChild(el("p", null, "The model itself has errors. Fix those first; the validator lists them."));
  }
  if (!ready) {
    const list = el("ul");
    [
      [c.gating_elements, (n) => `${plural(n, "model element")} need an expert decision before promotion`, "gating"],
      [c.conflicts, (n) => `${plural(n, "conflict")} between sources`, "conflict"],
      [c.stale_claims, (n) => `${plural(n, "claim")} cite a source that has changed`, "needs_re_review"],
      [c.blocked, (n) => `${plural(n, "item")} blocked`, "blocked"],
    ].forEach(([n, text, status]) => {
      if (!n) return;
      const li = el("li");
      const b = el("button", { class: "btn-link", type: "button" }, text(n));
      b.addEventListener("click", () => toReview(status));
      li.appendChild(b);
      list.appendChild(li);
    });
    box.appendChild(list);
  }
  sec.appendChild(box);
  const label = `${num(c.claims_validated)} of ${num(c.claims)} claims validated by an expert (${pct(c.claims_validated, c.claims)}%)`;
  const bar = el("div", { class: "progress-bar", role: "progressbar", "aria-label": "Claims validated", "aria-valuemin": 0, "aria-valuemax": c.claims || 0, "aria-valuenow": c.claims_validated || 0, "aria-valuetext": label });
  const fill = el("div", { class: "progress-fill" });
  fill.style.setProperty("--pct", `${Math.max(pct(c.claims_validated, c.claims), c.claims_validated ? 0.5 : 0)}%`);
  bar.appendChild(fill);
  sec.appendChild(bar);
  sec.appendChild(el("p", { class: "hint" }, `${label}. Claims are the review backlog; they do not block promotion.`));
  return sec;
}

const FINDING_BADGE = {
  scope: "tag-blue",
  documented: "tag-blue",
  configured: "tag-green",
  observed: "tag-green",
  human_reviewed: "tag-green",
  unresolved: "tag-red",
};

function defaultFindings(graph) {
  const concepts = graph.nodes.filter((n) => !META_TYPES.has(n.type));
  const sources = graph.nodes.filter((n) => n.type === "source");
  const assertions = graph.nodes.filter((n) => n.type === "assertion");
  const topConcept = [...concepts].sort((a, b) => (b.concept_degree || 0) - (a.concept_degree || 0))[0];
  const firstConflict = (graph.summary.conflicts || [])[0];
  const out = [{
    kind: "scope",
    label: "Scope",
    text: `Covers ${sources.length.toLocaleString("en-CA")} sources, ${concepts.length.toLocaleString("en-CA")} concepts, and ${assertions.length.toLocaleString("en-CA")} source-cited claims.`,
    target_id: topConcept ? topConcept.id : null,
    link_label: topConcept ? `Inspect ${shortLabel(topConcept, 28)}` : null,
  }];
  if (topConcept) {
    out.push({
      kind: "documented",
      label: "Most connected concept",
      text: `${shortLabel(topConcept, 40)} is the most connected concept (${topConcept.concept_degree || 0} linked concepts).`,
      target_id: topConcept.id,
      link_label: "View concept evidence",
    });
  }
  if (firstConflict) {
    out.push({
      kind: "unresolved",
      label: "Unresolved question",
      text: firstConflict.message,
      target_id: conflictTargetId(firstConflict.assertion_id),
      link_label: "Inspect conflict",
    });
  }
  return out;
}

function executiveSummarySection(graph) {
  const sec = el("section", { class: "brief-section" });
  sec.appendChild(el("h2", null, "Key findings"));
  const findings = (graph.overview && Array.isArray(graph.overview.findings) && graph.overview.findings.length)
    ? graph.overview.findings
    : defaultFindings(graph);
  const grid = el("div", { class: "brief-grid" });
  findings.forEach((f) => {
    const card = el("div", { class: "card brief-card" });
    card.appendChild(el("span", { class: `tag ${FINDING_BADGE[f.kind] || "tag-blue"}` }, f.label || humanize(f.kind || "finding")));
    card.appendChild(el("p", { class: "brief-card-text" }, f.text));
    if (f.target_id && state.nodeById.has(conflictTargetId(f.target_id))) {
      const btn = el("button", { class: "btn-link", type: "button" }, f.link_label || "View evidence");
      btn.addEventListener("click", () => inspectNode(conflictTargetId(f.target_id), true));
      card.appendChild(btn);
    }
    grid.appendChild(card);
  });
  sec.appendChild(grid);
  return sec;
}

// Safe DOM-only helpers for structured answers (never innerHTML / arbitrary LLM HTML).
function renderStructuredTable(tblData) {
  if (!tblData || !Array.isArray(tblData.headers) || !Array.isArray(tblData.rows)) return null;
  const wrap = el("div", { class: "cq-table-wrap" });
  const tbl = el("table", { class: "data-table" });
  const head = el("tr");
  tblData.headers.forEach((h) => head.appendChild(el("th", { scope: "col" }, String(h))));
  tbl.appendChild(el("thead")).appendChild(head);
  const tbody = el("tbody");
  tblData.rows.forEach((row) => {
    if (!Array.isArray(row)) return;
    const tr = el("tr");
    row.forEach((cell) => tr.appendChild(el("td", null, String(cell ?? ""))));
    tbody.appendChild(tr);
  });
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  return wrap;
}

function renderStructuredAnswer(cached) {
  const article = el("div", { class: "cq-article" });
  article.appendChild(el("h3", { class: "cq-section-heading" }, "Answer summary"));
  if (Array.isArray(cached.summary)) {
    cached.summary.forEach((p) => { if (p) article.appendChild(el("p", { class: "cq-answer-text" }, String(p))); });
  } else {
    article.appendChild(el("p", { class: "cq-answer-text" }, String(cached.summary)));
  }
  if (cached.table) {
    const t = renderStructuredTable(cached.table);
    if (t) article.appendChild(t);
  }
  if (Array.isArray(cached.bullets) && cached.bullets.length) {
    const ul = el("ul", { class: "cq-bullets" });
    cached.bullets.forEach((item) => ul.appendChild(el("li", null, String(item))));
    article.appendChild(ul);
  }
  if (Array.isArray(cached.sections)) {
    cached.sections.forEach((sec) => {
      if (!sec) return;
      if (sec.heading) article.appendChild(el("h3", { class: "cq-section-heading" }, String(sec.heading)));
      if (sec.text) article.appendChild(el("p", { class: "cq-answer-text" }, String(sec.text)));
      if (Array.isArray(sec.paragraphs)) {
        sec.paragraphs.forEach((p) => { if (p) article.appendChild(el("p", { class: "cq-answer-text" }, String(p))); });
      }
      if (sec.table) {
        const t = renderStructuredTable(sec.table);
        if (t) article.appendChild(t);
      }
      if (Array.isArray(sec.bullets) && sec.bullets.length) {
        const ul = el("ul", { class: "cq-bullets" });
        sec.bullets.forEach((item) => ul.appendChild(el("li", null, String(item))));
        article.appendChild(ul);
      }
    });
  }
  return article;
}

function claimDisplayLabel(cid) {
  const node = state.nodeById.get(`assertion:${cid}`);
  if (!node) return cid;
  if (node.subject_label && node.object_label) return `${node.subject_label} → ${node.object_label}`;
  const lbl = displayLabel(node, 64);
  return lbl && lbl !== cid ? lbl : cid;
}

async function copyPromptText(text, btn, defaultLabel) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (_e) {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    ok = document.execCommand("copy");
    ta.remove();
  }
  btn.textContent = ok ? "Copied prompt" : "Copy failed";
  setTimeout(() => { btn.textContent = defaultLabel; }, 1800);
}

function cqCards(graph) {
  const outer = el("div");
  const fp = (graph.summary && graph.summary.export_fingerprint) || null;
  const cachedByCq = new Map();
  const adhocAnswers = [];
  (graph.answers || []).forEach((a) => {
    if (!a) return;
    if (a.cq_id) cachedByCq.set(a.cq_id, a);
    else if (a.question) adhocAnswers.push(a);
  });

  const enriched = (graph.summary.cq_coverage || []).map((row, orderIdx) => {
    const ids = row.assertion_ids || [];
    const disputed = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).disputed).length;
    const validated = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).review_state === "validated").length;
    const cached = cachedByCq.get(row.id);
    const covStatus = disputed ? "disputed" : (cached && cached.summary ? "answered" : (ids.length ? "partial" : "unanswered"));
    const dateKey = (cached && cached.generated_on) || "";
    const category = row.category || (cached && cached.category) || "";
    const priorQuestion = row.previous_question || (cached && cached.previous_question) || "";
    return { row, ids, disputed, validated, cached, covStatus, dateKey, orderIdx, isAdhoc: false, category, priorQuestion };
  });
  adhocAnswers.forEach((a, i) => {
    const cids = Array.isArray(a.claim_ids) ? a.claim_ids : [];
    const row = { id: a.id || `QA-${i + 1}`, question: a.question, assertion_ids: cids, element_count: 0 };
    enriched.push({
      row, ids: cids, disputed: 0, validated: a.status === "validated" ? 1 : 0,
      cached: a, covStatus: a.summary ? "answered" : "unanswered",
      dateKey: a.generated_on || "", orderIdx: 1000 + i, isAdhoc: true,
      category: a.category || "", priorQuestion: a.previous_question || "",
    });
  });

  // Reusable, data-driven category discovery (zero hardcoded categories in the viewer).
  const categories = [];
  enriched.forEach((e) => { if (e.category && !categories.includes(e.category)) categories.push(e.category); });
  const hasCategories = categories.length > 0;

  const counts = { all: enriched.length, answered: 0, partial: 0, unanswered: 0, disputed: 0 };
  enriched.forEach((e) => { counts[e.covStatus] += 1; });

  const toolbar = el("div", { class: "cq-toolbar" });
  const toolbarTop = el("div", { class: "cq-toolbar-top" });
  const toolbarFilters = el("div", { class: "cq-toolbar-filters" });
  const search = el("input", { type: "search", class: "cq-search", placeholder: "Search questions and answers…", "aria-label": "Search knowledge questions" });
  const catSel = hasCategories ? el("select", { class: "cq-sort", "aria-label": "Filter by subject category" }) : null;
  if (catSel) {
    catSel.appendChild(el("option", { value: "all" }, "All categories"));
    categories.forEach((cat) => catSel.appendChild(el("option", { value: cat }, cat)));
  }
  const sortSel = el("select", { class: "cq-sort", "aria-label": "Sort knowledge questions" });
  const sortOptions = hasCategories
    ? [["category", "By subject category"], ["newest", "Newest first"], ["order", "Question order"], ["attention", "Needs attention first"]]
    : [["newest", "Newest first"], ["order", "Question order"], ["attention", "Needs attention first"]];
  sortOptions.forEach(([v, label]) => {
    sortSel.appendChild(el("option", { value: v }, label));
  });
  const chipRow = el("div", { class: "multi-chips", role: "group", "aria-label": "Filter by coverage status" });
  const toggleAll = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Expand all");
  let activeFilter = "all";

  const wrap = el("div");
  const emptyMsg = el("p", { class: "hint", hidden: "hidden" }, "No questions match your current search or filter.");
  const rows = [];

  const filterBtns = {};
  [["all", `All (${counts.all})`], ["answered", `Answered (${counts.answered})`], ["partial", `Partial (${counts.partial})`], ["unanswered", `Unanswered (${counts.unanswered})`], ["disputed", `Disputed (${counts.disputed})`]].forEach(([key, label]) => {
    const b = el("button", { class: `chip${key === "all" ? " active" : ""}`, type: "button" }, label);
    b.addEventListener("click", () => {
      activeFilter = key;
      Object.entries(filterBtns).forEach(([k, btn]) => btn.classList.toggle("active", k === key));
      applyFilter();
    });
    filterBtns[key] = b;
    chipRow.appendChild(b);
  });

  enriched.forEach(({ row, ids, disputed, validated, cached, covStatus, dateKey, orderIdx, isAdhoc, category, priorQuestion }) => {
    const hasGaps = Boolean(cached && cached.gap_note);
    const covLabel = covStatus === "answered" && hasGaps
      ? "Answered (gaps noted)"
      : { answered: "Answered", partial: "Partial", unanswered: "Unanswered", disputed: "Disputed" }[covStatus];
    const revLabel = cached
      ? (cached.status === "validated" ? "Human validated" : "Expert review pending")
      : (validated === ids.length && ids.length ? "Human validated" : "Expert review pending");
    const freshLabel = cached && fp && cached.export_fingerprint
      ? (cached.export_fingerprint === fp ? "Current" : "Stale")
      : "";
    const answerAvail = cached && cached.summary ? "Saved answer" : "No answer yet";
    const modelCov = isAdhoc ? "Not yet a canonical CQ" : "In canonical model (CQ)";
    const evComplete = disputed
      ? `${plural(disputed, "conflict")} open`
      : (hasGaps ? "Supplementary refs · gaps open" : (ids.length ? `${plural(ids.length, "cited claim")}` : "No claims cited"));
    const displayTitle = (cached && cached.title) ? cached.title : row.question;
    const showFullQuestion = Boolean(cached && cached.title && cached.title.trim() !== row.question.trim());

    const details = el("details", { class: "lx-block lx-gov cq-row" });
    const summary = el("summary", { class: "cq-summary" });
    const head = el("div", { class: "cq-summary-head" });
    head.appendChild(el("span", { class: "cq-title" }, displayTitle));
    const meta = el("span", { class: "cq-meta" });
    const metaParts = [isAdhoc ? "Ad-hoc Q&A" : row.id, category, covLabel, freshLabel, dateKey, revLabel].filter(Boolean);
    metaParts.forEach((part, idx) => {
      if (idx > 0) meta.appendChild(el("span", { class: "cq-meta-sep", "aria-hidden": "true" }, "·"));
      meta.appendChild(el("span", null, part));
    });
    head.appendChild(meta);
    summary.appendChild(head);
    details.appendChild(summary);

    const body = el("div", { class: "cq-body" });

    if (showFullQuestion) {
      const fq = el("p", { class: "cq-full-question" });
      fq.appendChild(el("strong", null, "Full question: "));
      fq.appendChild(document.createTextNode(row.question));
      body.appendChild(fq);
    }

    if (priorQuestion) {
      const pw = el("details", { class: "cq-prior-wording" });
      pw.appendChild(el("summary", null, "Prior question wording"));
      pw.appendChild(el("p", null, priorQuestion));
      body.appendChild(pw);
    }

    // Distinguish answer availability, canonical coverage, evidence completeness, and human review.
    const statusStrip = el("div", { class: "cq-status-strip", "aria-label": "Coverage and review details" });
    [
      ["Answer", answerAvail],
      ["Canonical model", modelCov],
      ["Evidence", evComplete],
      ["Review", revLabel],
    ].forEach(([k, v]) => {
      const item = el("span", { class: "cq-status-item" });
      item.appendChild(el("strong", null, `${k}: `));
      item.appendChild(document.createTextNode(v));
      statusStrip.appendChild(item);
    });
    body.appendChild(statusStrip);

    if (cached && cached.summary) {
      body.appendChild(renderStructuredAnswer(cached));
      const claimList = Array.isArray(cached.claim_ids) && cached.claim_ids.length ? cached.claim_ids : ids;
      if (claimList.length) {
        const evSec = el("div", { class: "cq-evidence-section" });
        evSec.appendChild(el("h3", { class: "cq-section-heading" }, `Supporting evidence (${plural(claimList.length, "cited claim")})`));
        const pills = el("div", { class: "cq-evidence-labels" });
        claimList.slice(0, 10).forEach((cid) => {
          const aid = `assertion:${cid}`;
          const btn = el("button", { class: "cq-evidence-pill", type: "button", title: cid }, claimDisplayLabel(cid));
          btn.addEventListener("click", () => inspectNode(aid, true));
          pills.appendChild(btn);
        });
        evSec.appendChild(pills);

        const prov = el("details", { class: "cq-provenance" });
        prov.appendChild(el("summary", null, "View claim IDs and source locators"));
        const provList = el("ul", { class: "cq-provenance-list" });
        claimList.forEach((cid) => {
          const aid = `assertion:${cid}`;
          const node = state.nodeById.get(aid);
          const li = el("li");
          const idBtn = el("button", { class: "btn-link code", type: "button" }, cid);
          idBtn.addEventListener("click", () => inspectNode(aid, true));
          li.appendChild(idBtn);
          if (node && Array.isArray(node.evidence_refs) && node.evidence_refs.length) {
            const locText = node.evidence_refs.map((r) => [r.source_id, r.revision ? `@${r.revision}` : "", r.locator ? ` (${r.locator})` : ""].join("")).join("; ");
            li.appendChild(el("span", { class: "hint" }, locText));
          }
          provList.appendChild(li);
        });
        prov.appendChild(provList);
        evSec.appendChild(prov);
        body.appendChild(evSec);
      }
      if (cached.gap_note) {
        const gapBox = el("div", { class: "cq-gap-box", role: "note" });
        gapBox.appendChild(el("h3", { class: "cq-section-heading" }, "Remaining knowledge gaps"));
        gapBox.appendChild(el("p", null, cached.gap_note));
        const gapActs = el("div", { class: "actions" });
        const gapBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Investigate knowledge gaps");
        gapBtn.addEventListener("click", () => {
          const prompt = [
            `Using building-ontologies (graph fingerprint: ${fp || "unknown"}), resolve the knowledge gaps noted for ${row.id}: "${row.question}"`,
            `Gaps to address: ${cached.gap_note}`,
            "1. Locate the active ontology-area.yaml manifest and verify export_fingerprint.",
            "2. Register any missing authorized sources in sources.yaml with revisions and classification ceilings.",
            "3. Extract evidenced claims into assertions.json (preserving unreviewed status and existing human overrides).",
            "4. Update answers.json if needed (never overwrite a human-validated entry), run validation, and regenerate this HTML report.",
            `Current report: ${window.location.href.split("#")[0]}`,
          ].join("\n");
          copyPromptText(prompt, gapBtn, "Investigate knowledge gaps");
        });
        gapActs.appendChild(gapBtn);
        gapBox.appendChild(gapActs);
        body.appendChild(gapBox);
      }
      if (Array.isArray(cached.improvements) && cached.improvements.length) {
        const impBox = el("div", { class: "cq-improve-box", role: "note" });
        impBox.appendChild(el("h3", { class: "cq-section-heading" }, "Suggested future improvements"));
        const ul = el("ul", { class: "cq-bullets" });
        cached.improvements.forEach((item) => ul.appendChild(el("li", null, String(item))));
        impBox.appendChild(ul);
        body.appendChild(impBox);
      }
    } else {
      body.appendChild(el("p", { class: "hint" }, "No cached answer summary yet. Use Investigate further to generate a prompt for an AI agent."));
    }

    const actions = el("div", { class: "actions" });
    if (!isAdhoc) {
      const explore = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Explore in graph");
      explore.addEventListener("click", () => {
        state.explore.cq = `cq:${row.id}`;
        call("filters-changed");
        switchTab("explore");
      });
      const review = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Review items");
      review.addEventListener("click", () => {
        state.review.cq = `cq:${row.id}`;
        state.review.page = 0;
        call("review-filters-changed");
        switchTab("review");
      });
      actions.append(explore, review);
    }
    const copyPrompt = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Investigate further");
    copyPrompt.addEventListener("click", () => {
      const prompt = [
        `Using querying-ontologies (graph fingerprint: ${fp || "unknown"}), investigate ${row.id}: "${row.question}"`,
        "Cite exact claim IDs and source revisions from query_ontology.py.",
        "If no current cached answer exists in answers.json, append/update it with status: \"llm_generated\" (never overwrite a human-validated entry).",
      ].join("\n");
      copyPromptText(prompt, copyPrompt, "Investigate further");
    });
    actions.append(copyPrompt);
    body.appendChild(actions);
    details.appendChild(body);
    const haystack = `${row.id} ${category} ${(cached && cached.title) || ""} ${row.question} ${priorQuestion} ${JSON.stringify((cached && cached.summary) || "")} ${(cached && cached.gap_note) || ""}`.toLowerCase();
    const attRank = { disputed: 0, unanswered: 1, partial: 2, answered: 3 }[covStatus];
    rows.push({ details, covStatus, haystack, dateKey, orderIdx, attRank, isAdhoc, category: category || "Other questions" });
  });

  function renderSorted() {
    const mode = sortSel.value;
    const activeCat = catSel ? catSel.value : "all";
    const q = (search.value || "").trim().toLowerCase();
    const visible = rows.filter((r) => (activeFilter === "all" || r.covStatus === activeFilter) && (activeCat === "all" || r.category === activeCat) && (!q || r.haystack.includes(q)));
    wrap.textContent = "";

    if (mode === "category" && hasCategories) {
      const grouped = new Map();
      visible.forEach((r) => {
        if (!grouped.has(r.category)) grouped.set(r.category, []);
        grouped.get(r.category).push(r);
      });
      let firstOpened = false;
      categories.concat(["Other questions"]).forEach((cat) => {
        const items = grouped.get(cat);
        if (!items || !items.length) return;
        items.sort((a, b) => a.orderIdx - b.orderIdx);
        const group = el("div", { class: "cq-cat-group" });
        const h = el("h3", { class: "cq-cat-heading" }, cat);
        h.appendChild(el("span", { class: "cq-cat-count" }, `(${items.length})`));
        group.appendChild(h);
        const acc = el("div", { class: "cq-accordion" });
        items.forEach((r) => {
          r.details.hidden = false;
          if (!firstOpened) { r.details.open = true; firstOpened = true; } else { r.details.open = false; }
          acc.appendChild(r.details);
        });
        group.appendChild(acc);
        wrap.appendChild(group);
      });
    } else {
      const sorted = [...visible].sort((a, b) => {
        if (mode === "newest") {
          if (a.dateKey !== b.dateKey) return b.dateKey.localeCompare(a.dateKey);
          if (a.isAdhoc !== b.isAdhoc) return a.isAdhoc ? -1 : 1;
          return b.orderIdx - a.orderIdx;
        }
        if (mode === "attention") {
          if (a.attRank !== b.attRank) return a.attRank - b.attRank;
          return a.orderIdx - b.orderIdx;
        }
        return a.orderIdx - b.orderIdx;
      });
      const acc = el("div", { class: "cq-accordion" });
      sorted.forEach((r, i) => {
        r.details.hidden = false;
        r.details.open = i === 0;
        acc.appendChild(r.details);
      });
      if (sorted.length) wrap.appendChild(acc);
    }
    emptyMsg.hidden = visible.length > 0;
  }

  function applyFilter() {
    renderSorted();
  }

  renderSorted();
  search.addEventListener("input", applyFilter);
  if (catSel) catSel.addEventListener("change", applyFilter);
  sortSel.addEventListener("change", renderSorted);
  toggleAll.addEventListener("click", () => {
    const visibleRows = rows.filter((r) => wrap.contains(r.details));
    const anyClosed = visibleRows.some((r) => !r.details.open);
    visibleRows.forEach((r) => { r.details.open = anyClosed; });
    toggleAll.textContent = anyClosed ? "Collapse all" : "Expand all";
  });

  if (catSel) toolbarTop.append(search, catSel, sortSel, toggleAll);
  else toolbarTop.append(search, sortSel, toggleAll);
  toolbarFilters.append(chipRow);
  toolbar.append(toolbarTop, toolbarFilters);
  outer.append(toolbar, wrap, emptyMsg);
  return outer;
}

// Searchable source inventory for the dedicated Sources & evidence tab.
function sourceInventory(graph) {
  const sec = el("section", { class: "brief-section" });
  sec.appendChild(el("h3", null, "Source inventory"));
  const sources = graph.nodes.filter((n) => n.type === "source");
  if (!sources.length) {
    sec.appendChild(el("p", { class: "hint" }, "No sources are present in this ontology export."));
    return sec;
  }
  const claimsBySource = new Map();
  graph.nodes.filter((n) => n.type === "assertion").forEach((a) => {
    (a.evidence_refs || []).forEach((ref) => {
      const sid = ref.source_id || "";
      if (sid) claimsBySource.set(sid, (claimsBySource.get(sid) || 0) + 1);
    });
  });

  const search = el("input", { type: "search", class: "src-search", placeholder: "Search sources by title, type, or locator…", "aria-label": "Search source inventory" });
  const tbl = el("table", { class: "data-table" });
  const head = el("tr");
  ["Source", "Type", "Revision", "Classification", "Citations"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
  tbl.appendChild(el("thead")).appendChild(head);
  const tbody = el("tbody");
  const rowItems = [];

  sources.sort((a, b) => displayLabel(a, 80).localeCompare(displayLabel(b, 80))).forEach((s) => {
    const tr = el("tr");
    const rawId = s.id.replace(/^source:/, "");
    const titleBtn = el("button", { class: "btn-link", type: "button" }, displayLabel(s, 90));
    titleBtn.addEventListener("click", () => inspectNode(s.id, true));
    tr.appendChild(el("td")).appendChild(titleBtn);
    tr.appendChild(el("td", null, humanize(s.kind || s.category || "source")));
    tr.appendChild(el("td", null, s.revision || "—"));
    tr.appendChild(el("td", null, humanize(s.export_classification || "internal")));
    tr.appendChild(el("td", null, String(claimsBySource.get(rawId) || 0)));
    tbody.appendChild(tr);
    rowItems.push({ tr, hay: `${s.id} ${displayLabel(s, 120)} ${s.kind || ""} ${s.locator || ""} ${s.revision || ""}`.toLowerCase() });
  });

  search.addEventListener("input", () => {
    const q = (search.value || "").trim().toLowerCase();
    rowItems.forEach(({ tr, hay }) => { tr.hidden = Boolean(q && !hay.includes(q)); });
  });
  tbl.appendChild(tbody);
  sec.append(search, tbl);
  return sec;
}

function readinessMatrix(graph) {
  const counts = new Map();
  graph.edges.forEach((e) => {
    if (!e.direct_concept_edge) return;
    const role = e.authority_role || "";
    [e.source, e.target].forEach((nid) => {
      if (!counts.has(nid)) counts.set(nid, { policy: 0, configuration: 0, verification: 0, conflicts: 0 });
      const row = counts.get(nid);
      if (role === "policy" || role === "configuration" || role === "verification") row[role] += 1;
      if (e.disputed) row.conflicts += 1;
    });
  });
  const rows = [...counts.entries()]
    .filter(([, r]) => r.policy > 0 || r.conflicts > 0)
    .sort((a, b) => (b[1].conflicts - a[1].conflicts) || (b[1].policy - a[1].policy) || a[0].localeCompare(b[0]))
    .slice(0, 15);
  if (!rows.length) return null;
  const table = el("table", { class: "data-table" });
  const head = el("tr");
  ["Governed concept", "Policy", "Configured", "Observed", "Conflicts", "Agent"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
  table.appendChild(el("thead")).appendChild(head);
  const body = el("tbody");
  rows.forEach(([nid, r]) => {
    const tr = el("tr");
    const node = state.nodeById.get(nid);
    const link = el("button", { class: "btn-link", type: "button" }, (node && displayLabel(node)) || nid);
    link.addEventListener("click", () => inspectNode(nid, true));
    tr.appendChild(el("td")).appendChild(link);
    [r.policy, r.configuration, r.verification, r.conflicts].forEach((v) => tr.appendChild(el("td", null, String(v))));
    const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy request");
    copyBtn.addEventListener("click", () => copyAnalysisRequest({
      op: "compare-control",
      concept_id: nid,
      export_fingerprint: graph.summary.export_fingerprint || null,
    }, copyBtn));
    tr.appendChild(el("td")).appendChild(copyBtn);
    body.appendChild(tr);
  });
  table.appendChild(body);
  return table;
}

function kindBars(graph) {
  const counts = new Map();
  graph.nodes.filter((n) => n.type === "source").forEach((n) => counts.set(n.kind || "other", (counts.get(n.kind || "other") || 0) + 1));
  const max = Math.max(1, ...counts.values());
  const list = el("ul", { class: "bar-list" });
  [...counts.entries()].sort((a, b) => b[1] - a[1]).forEach(([kind, n]) => {
    const li = el("li");
    li.appendChild(el("span", { class: "bar-label" }, humanize(kind)));
    const bar = el("span", { class: "bar" });
    bar.style.setProperty("--pct", `${pct(n, max)}%`);
    li.appendChild(bar);
    li.appendChild(el("span", { class: "bar-count" }, n.toLocaleString("en-CA")));
    list.appendChild(li);
  });
  return list;
}

function userQaSection(graph) {
  const items = graph.qa_catalogue || [];
  if (!items.length) return null;
  const wrap = el("div", { class: "cq-grid" });
  items.forEach((q) => {
    const card = el("div", { class: "card" });
    card.appendChild(el("h4", null, `${q.id}: ${q.question}`));
    if (q.answer) card.appendChild(el("p", null, q.answer));
    if (Array.isArray(q.open_gaps) && q.open_gaps.length) {
      card.appendChild(el("p", { class: "hint" }, `Open gaps: ${q.open_gaps.join(" · ")}`));
    }
    if (Array.isArray(q.citations) && q.citations.length) {
      const citRow = el("div", { class: "kv" });
      citRow.appendChild(el("strong", null, "Citations: "));
      q.citations.forEach((cid, i) => {
        if (i) citRow.appendChild(document.createTextNode(", "));
        const b = el("button", { class: "btn-link code", type: "button" }, cid);
        b.addEventListener("click", () => inspectNode(conflictTargetId(cid), true));
        citRow.appendChild(b);
      });
      card.appendChild(citRow);
    }
    const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy request");
    copyBtn.addEventListener("click", () => copyAnalysisRequest({
      op: q.op || "query",
      concept_id: q.query || "",
      export_fingerprint: graph.summary.export_fingerprint || null,
    }, copyBtn));
    const acts = el("div", { class: "actions" });
    acts.appendChild(copyBtn);
    card.appendChild(acts);
    wrap.appendChild(card);
  });
  return wrap;
}

export function renderOverview() {
  const graph = state.graph;
  const overviewRoot = document.getElementById("view-overview");
  const questionsRoot = document.getElementById("view-questions");
  const sourcesRoot = document.getElementById("view-sources");
  overviewRoot.textContent = "";
  questionsRoot.textContent = "";
  if (sourcesRoot) sourcesRoot.textContent = "";

  overviewRoot.appendChild(hero(graph));
  narrativeSections(graph).forEach((sec) => overviewRoot.appendChild(sec));
  overviewRoot.appendChild(standing(graph));
  overviewRoot.appendChild(executiveSummarySection(graph));

  renderLearn(graph, { openInGraph });

  // Ask & explore: asking + reading answers (no audit tables here).
  questionsRoot.appendChild(askThisOntology(graph));
  const qa = userQaSection(graph);
  if (qa) {
    questionsRoot.appendChild(el("h2", null, "Questions people have asked"));
    questionsRoot.appendChild(qa);
  }
  const totalQ = (graph.summary.cq_coverage || []).length + (graph.answers || []).filter((a) => a && !a.cq_id && a.question).length;
  questionsRoot.appendChild(el("h2", null, `Knowledge questions (${totalQ})`));
  questionsRoot.appendChild(cqCards(graph));

  // Sources & evidence: dedicated provenance, distribution, inventory, coverage, and conflicts tab.
  if (sourcesRoot) {
    const c = graph.summary.counts || {};
    const srcKinds = new Set(graph.nodes.filter((n) => n.type === "source").map((n) => n.kind || n.category || "source")).size;
    sourcesRoot.appendChild(el("h1", null, "Sources & evidence"));
    sourcesRoot.appendChild(el("p", { class: "ix-lead" }, "Understand the origins, authority, and evidence coverage of the knowledge in this ontology. Missing observed evidence does not prove a capability does not exist."));
    const stats = el("ul", { class: "ix-stats", "aria-label": "Source and evidence summary" });
    [[c.sources, "knowledge sources"], [srcKinds, "source types"], [c.claims, "source-cited claims"]].forEach(([val, label]) => {
      const li = el("li");
      li.appendChild(el("span", { class: "ix-stat-num" }, num(val)));
      li.appendChild(el("span", { class: "ix-stat-label" }, label));
      stats.appendChild(li);
    });
    sourcesRoot.appendChild(stats);
    sourcesRoot.appendChild(el("h2", null, "Source distribution"));
    sourcesRoot.appendChild(kindBars(graph));
    sourcesRoot.appendChild(sourceInventory(graph));
    const readyTable = readinessMatrix(graph);
    if (readyTable) {
      sourcesRoot.appendChild(el("h2", null, "Evidence coverage by concept"));
      sourcesRoot.appendChild(el("p", { class: "hint" }, "Compares documented requirements (policy), configured/implemented behavior, observed verification evidence, and open conflicts."));
      sourcesRoot.appendChild(readyTable);
    }
    if ((graph.summary.conflicts || []).length) {
      sourcesRoot.appendChild(el("h2", null, `Open conflicts (${graph.summary.conflicts.length})`));
      const tbl = el("table", { class: "data-table" });
      const head = el("tr");
      ["What disagrees", "Claim A", "Claim B"].forEach((h) => head.appendChild(el("th", { scope: "col" }, h)));
      tbl.appendChild(el("thead")).appendChild(head);
      const body = el("tbody");
      graph.summary.conflicts.forEach((cf) => {
        const tr = el("tr");
        tr.appendChild(el("td", null, cf.message));
        [cf.assertion_id, cf.target_id].forEach((id) => {
          const node = state.nodeById.get(conflictTargetId(id));
          const b = el("button", { class: "btn-link", type: "button", title: id }, node ? displayLabel(node, 80) : id);
          b.addEventListener("click", () => inspectNode(conflictTargetId(id), true));
          tr.appendChild(el("td")).appendChild(b);
        });
        body.appendChild(tr);
      });
      tbl.appendChild(body);
      sourcesRoot.appendChild(tbl);
    }
  }
}
