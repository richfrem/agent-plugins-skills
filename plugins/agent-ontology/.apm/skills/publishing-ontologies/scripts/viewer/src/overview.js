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

// Compact contextual prompt generator at the top of Overview (offline, domain-neutral).
function askThisOntology(graph) {
  const o = graph.ontology || {};
  const ov = graph.overview || {};
  const fp = (graph.summary && graph.summary.export_fingerprint) || "unknown";
  const areaId = (graph.summary && graph.summary.area_id) || o.name || "ontology-area";
  const areaTitle = ov.title || o.name || areaId;
  const sec = el("section", { class: "brief-section ask-box", "aria-labelledby": "ask-heading" });
  sec.appendChild(el("h2", { id: "ask-heading" }, "Ask this ontology"));
  sec.appendChild(el("p", { class: "hint" }, "Explore something not already answered in this report. Generates a contextual prompt for your preferred external AI agent (offline—no backend or API keys)."));

  const input = el("input", {
    type: "text",
    class: "ask-input",
    placeholder: "Ask a question about this domain, system, policy, or workflow…",
    "aria-label": "Question for this ontology",
  });

  const suggestions = Array.isArray(ov.suggested_questions) && ov.suggested_questions.length
    ? ov.suggested_questions.slice(0, 4)
    : (graph.summary.cq_coverage || []).slice(0, 3).map((c) => c.question);
  if (suggestions.length) {
    const sugRow = el("div", { class: "ask-suggestions" });
    sugRow.appendChild(el("span", { class: "hint" }, "Suggested:"));
    suggestions.forEach((q) => {
      const chip = el("button", { class: "chip", type: "button" }, q);
      chip.addEventListener("click", () => { input.value = q; buildPrompt(); });
      sugRow.appendChild(chip);
    });
    sec.appendChild(sugRow);
  }

  const modeRow = el("div", { class: "ask-modes", role: "radiogroup", "aria-label": "Investigation mode" });
  const rOnly = el("input", { type: "radio", name: "ask-mode", id: "ask-mode-only", value: "readonly", checked: "checked" });
  const rExtend = el("input", { type: "radio", name: "ask-mode", id: "ask-mode-extend", value: "extend" });
  const lOnly = el("label", { for: "ask-mode-only" });
  lOnly.append(rOnly, " Answer my question only (read-only)");
  const lExtend = el("label", { for: "ask-mode-extend" });
  lExtend.append(rExtend, " Answer and extend the ontology's knowledge");
  modeRow.append(lOnly, lExtend);

  const preview = el("textarea", {
    class: "ask-preview",
    rows: "7",
    readonly: "readonly",
    hidden: "hidden",
    "aria-label": "Generated agent prompt",
  });

  function buildPrompt() {
    const question = (input.value || "").trim() || "<Enter your question>";
    const extend = rExtend.checked;
    const lines = [
      `Ontology area: ${areaTitle} (${areaId})`,
      `Export fingerprint: ${fp} | Version: ${o.version || "0"} | Classification: ${(graph.summary && graph.summary.max_classification) || "internal"}`,
      `Question: ${question}`,
      "",
      extend
        ? "Mode: Answer and extend knowledge (use querying-ontologies, then building-ontologies if new evidence is authorized)."
        : "Mode: Read-only investigation (use querying-ontologies only; do NOT modify canonical ontology files).",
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
        "7. Cache the cited summary in answers.json with status: \"llm_generated\" (never overwrite a human-validated entry), validate, and regenerate ontology.html with publishing-ontologies."
      );
    } else {
      lines.push(
        "6. If knowledge is missing, list the exact gap and suggested sources. Optionally cache the cited summary in answers.json with status: \"llm_generated\"."
      );
    }
    preview.value = lines.join("\n");
    preview.hidden = false;
    return preview.value;
  }

  const acts = el("div", { class: "actions" });
  const genBtn = el("button", { class: "btn btn-primary btn-sm", type: "button" }, "Generate prompt");
  genBtn.addEventListener("click", () => { buildPrompt(); preview.select(); });
  const copyBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy prompt");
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
  const prevLink = el("button", { class: "btn-link", type: "button" }, "Previously investigated questions");
  prevLink.addEventListener("click", () => switchTab("questions"));
  acts.append(genBtn, copyBtn, prevLink);

  sec.append(input, modeRow, acts, preview);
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

function cqCards(graph) {
  const outer = el("div");
  const controls = el("div", { class: "cq-accordion-controls" });
  const toggleAll = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Expand all");
  controls.appendChild(toggleAll);
  const wrap = el("div", { class: "cq-accordion" });
  const rows = [];
  const fp = (graph.summary && graph.summary.export_fingerprint) || null;
  const cachedByCq = new Map();
  (graph.answers || []).forEach((a) => {
    if (a && a.cq_id) cachedByCq.set(a.cq_id, a);
  });
  (graph.summary.cq_coverage || []).forEach((row, idx) => {
    const ids = row.assertion_ids || [];
    const done = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).review_state === "validated").length;
    const disputed = ids.filter((id) => (state.nodeById.get(`assertion:${id}`) || {}).disputed).length;
    const cached = cachedByCq.get(row.id);
    const statusLabel = cached ? (cached.status === "validated" ? "Human validated" : "LLM generated") : "No cached answer";
    const freshLabel = cached && fp && cached.export_fingerprint
      ? (cached.export_fingerprint === fp ? "Current" : "Stale")
      : "";
    const metaParts = [`${plural(ids.length, "claim")}`, `${plural(row.element_count, "element")}`];
    if (disputed) metaParts.push(plural(disputed, "conflict"));
    if (done) metaParts.push(`${done.toLocaleString("en-CA")} validated`);
    metaParts.push(freshLabel ? `${statusLabel} · ${freshLabel}` : statusLabel);

    const details = el("details", { class: "lx-block lx-gov cq-row" });
    if (idx === 0) details.open = true;
    const summary = el("summary", { class: "cq-summary" });
    summary.appendChild(el("span", { class: "cq-title" }, `${row.id}: ${row.question}`));
    summary.appendChild(el("span", { class: "hint cq-meta" }, metaParts.join(" · ")));
    details.appendChild(summary);

    const body = el("div", { class: "cq-body" });
    if (cached && cached.summary) {
      const ansBox = el("div", { class: "callout" });
      ansBox.appendChild(el("p", { class: "hint" }, `${cached.status === "validated" ? "Human validated" : "LLM generated (unreviewed)"}${freshLabel ? ` · ${freshLabel}` : ""}${cached.generated_on ? ` · ${cached.generated_on}` : ""}`));
      ansBox.appendChild(el("p", null, cached.summary));
      if (Array.isArray(cached.claim_ids) && cached.claim_ids.length) {
        ansBox.appendChild(el("p", { class: "hint" }, `Cited claims: ${cached.claim_ids.join(", ")}`));
      }
      body.appendChild(ansBox);
    } else {
      body.appendChild(el("p", { class: "hint" }, "No cached answer summary yet. Use Copy prompt to ask an agent and cache the cited summary in answers.json."));
    }
    const actions = el("div", { class: "actions" });
    const explore = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Explore this question");
    explore.addEventListener("click", () => {
      state.explore.cq = `cq:${row.id}`;
      call("filters-changed");
      switchTab("explore");
    });
    const review = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Review this question's items");
    review.addEventListener("click", () => {
      state.review.cq = `cq:${row.id}`;
      state.review.page = 0;
      call("review-filters-changed");
      switchTab("review");
    });
    const copyPrompt = el("button", { class: "btn btn-outline btn-sm", type: "button" }, "Copy prompt");
    copyPrompt.addEventListener("click", async () => {
      const prompt = [
        `Using querying-ontologies (graph fingerprint: ${fp || "unknown"}), answer ${row.id}: "${row.question}"`,
        "Cite exact claim IDs and source revisions from query_ontology.py.",
        "If no current cached answer exists in answers.json, append/update it with status: \"llm_generated\" (never overwrite a human-validated entry).",
      ].join("\n");
      let ok = false;
      try {
        await navigator.clipboard.writeText(prompt);
        ok = true;
      } catch (_e) {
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
    actions.append(explore, review, copyPrompt);
    body.appendChild(actions);
    details.appendChild(body);
    rows.push(details);
    wrap.appendChild(details);
  });
  toggleAll.addEventListener("click", () => {
    const anyClosed = rows.some((d) => !d.open);
    rows.forEach((d) => { d.open = anyClosed; });
    toggleAll.textContent = anyClosed ? "Collapse all" : "Expand all";
  });
  outer.append(controls, wrap);
  return outer;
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
  overviewRoot.textContent = "";
  questionsRoot.textContent = "";

  overviewRoot.appendChild(hero(graph));
  narrativeSections(graph).forEach((sec) => overviewRoot.appendChild(sec));
  overviewRoot.appendChild(standing(graph));
  overviewRoot.appendChild(executiveSummarySection(graph));

  renderLearn(graph, { openInGraph });

  questionsRoot.appendChild(askThisOntology(graph));
  questionsRoot.appendChild(el("h2", null, "Questions this ontology answers"));
  const qa = userQaSection(graph);
  if (qa) {
    questionsRoot.appendChild(el("h3", null, "Questions people have asked"));
    questionsRoot.appendChild(qa);
  }
  questionsRoot.appendChild(el("h3", null, "Questions it was built to answer"));
  questionsRoot.appendChild(cqCards(graph));

  questionsRoot.appendChild(el("h2", null, "Sources & evidence coverage"));
  questionsRoot.appendChild(el("h3", null, "Sources by type"));
  questionsRoot.appendChild(kindBars(graph));
  const readyTable = readinessMatrix(graph);
  if (readyTable) {
    questionsRoot.appendChild(el("h3", null, "How each governed concept is evidenced"));
    questionsRoot.appendChild(readyTable);
  }
  if ((graph.summary.conflicts || []).length) {
    questionsRoot.appendChild(el("h3", null, `Open conflicts (${graph.summary.conflicts.length})`));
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
    questionsRoot.appendChild(tbl);
  }
}
