import { select } from "d3-selection";
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from "d3-force";
import { zoom, zoomIdentity } from "d3-zoom";
import { drag } from "d3-drag";
import { scaleSqrt } from "d3-scale";

const META_TYPES = new Set(["competency_question", "assertion", "source"]);
const TYPE_COLORS = {
  resource: "#0284c7",
  policy: "#d97706",
  guard: "#d97706",
  capability: "#e11d48",
  action: "#e11d48",
  initiative: "#7c3aed",
  domain: "#6d28d9",
  entity: "#059669",
  attribute: "#0d9488",
  relationship: "#0ea5e9",
  metric: "#14b8a6",
  axiom: "#64748b",
  assertion: "#9333ea",
  source: "#334155",
  external_subject: "#475569",
};

const LENS_PRIMARY_TYPES = {
  technologies: new Set(["resource"]),
  capabilities: new Set(["capability", "action"]),
  policies: new Set(["policy", "guard"]),
  initiatives: new Set(["initiative", "domain"]),
};

function el(tag, attrs, text) {
  const node = document.createElement(tag);
  if (attrs) {
    Object.entries(attrs).forEach(([k, v]) => {
      if (v !== undefined && v !== null) node.setAttribute(k, String(v));
    });
  }
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function safeHref(raw) {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  return /^https?:\/\//i.test(trimmed) ? trimmed : null;
}

function shortLabel(node) {
  const raw = String(node.label || node.id).replace(/^\[[^\]]+\]\s*/, "");
  return raw.length > 26 ? `${raw.slice(0, 24)}…` : raw;
}

function hashPos(id, idx) {
  let h = 2166136261 ^ idx;
  for (let i = 0; i < id.length; i += 1) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const angle = ((h >>> 0) % 360) * (Math.PI / 180);
  const radius = 110 + ((h >>> 8) % 210);
  return { x: 420 + Math.cos(angle) * radius, y: 300 + Math.sin(angle) * radius };
}

function badgeClass(state) {
  if (state === "validated" || state === "corrected" || state === "eligible") return "ok";
  if (state === "rejected" || state === "blocked" || state === "disputed" || state === "excluded") return "err";
  return "warn";
}

function isMicrosoftLearnUrl(raw) {
  if (typeof raw !== "string") return false;
  try {
    const parsed = new URL(raw.trim());
    return (parsed.protocol === "https:" || parsed.protocol === "http:") && parsed.hostname.toLowerCase() === "learn.microsoft.com";
  } catch {
    return false;
  }
}

function classifySourceBucket(srcNode) {
  if (!srcNode) return "other";
  const loc = String(srcNode.locator || "").toLowerCase();
  const title = String(srcNode.label || "").toLowerCase();
  if (srcNode.kind === "microsoft_learn" || isMicrosoftLearnUrl(srcNode.locator)) return "ms_learn";
  if (srcNode.kind === "skill") return "skills";
  if (
    loc.includes("public-cloud-techdocs") ||
    loc.includes("azure-lz-terraform-modules") ||
    loc.includes("action-deployer-vm-bastion-alz") ||
    loc.includes("guardrails") ||
    title.includes("bc gov")
  ) return "bcgov";
  return "other";
}

function normalizeSearchText(raw) {
  return String(raw || "")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function queryTokens(query) {
  const stop = new Set(["what", "do", "we", "know", "about", "the", "a", "an", "for", "of", "in", "on", "to", "is", "are", "how", "where"]);
  return normalizeSearchText(query).split(/\s+/).filter((t) => t && !stop.has(t));
}

function searchConcepts(graph, query, allowedIds) {
  const tokens = queryTokens(query);
  if (!tokens.length) return [];
  const phrase = tokens.join(" ");
  const compactPhrase = tokens.join("");

  // Index connected direct-edge relationship & excerpt text per concept.
  const edgeTextByNode = new Map();
  graph.edges.forEach((e) => {
    if (!e.direct_concept_edge) return;
    const parts = [e.type || ""];
    (e.evidence_refs || []).forEach((ref) => {
      if (ref.excerpt) parts.push(ref.excerpt);
      if (ref.source_id) parts.push(ref.source_id);
    });
    const snippet = parts.join(" ");
    [e.source, e.target].forEach((nid) => {
      const prev = edgeTextByNode.get(nid) || "";
      edgeTextByNode.set(nid, `${prev} ${snippet}`);
    });
  });

  const allTokenHits = [];
  const partialHits = [];
  graph.nodes.filter((n) => !META_TYPES.has(n.type) && (!allowedIds || allowedIds.has(n.id))).forEach((n) => {
    const primaryRaw = `${n.id} ${n.label || ""} ${n.definition || ""} ${n.tool || ""} ${n.locator || ""}`;
    const primaryNorm = normalizeSearchText(primaryRaw);
    const primaryCompact = primaryNorm.replace(/\s+/g, "");
    const fullNorm = `${primaryNorm} ${normalizeSearchText(edgeTextByNode.get(n.id) || "")}`;
    const fullCompact = fullNorm.replace(/\s+/g, "");

    let matchedCount = 0;
    let score = 0;
    if (primaryNorm.includes(phrase) || primaryCompact.includes(compactPhrase)) score += 10;
    else if (fullNorm.includes(phrase) || fullCompact.includes(compactPhrase)) score += 5;

    tokens.forEach((t) => {
      if (primaryNorm.includes(t) || primaryCompact.includes(t)) {
        matchedCount += 1;
        score += 4;
      } else if (fullNorm.includes(t) || fullCompact.includes(t)) {
        matchedCount += 1;
        score += 1;
      }
    });
    if (matchedCount === tokens.length) allTokenHits.push({ node: n, score });
    else if (matchedCount > 0) partialHits.push({ node: n, score });
  });

  const pool = allTokenHits.length ? allTokenHits : partialHits;
  pool.sort((a, b) => b.score - a.score || (b.node.concept_degree || 0) - (a.node.concept_degree || 0));
  return pool.map((s) => s.node);
}

function loadGraphData() {
  const raw = document.getElementById("ontology-graph-data");
  if (!raw) throw new Error("Missing #ontology-graph-data element");
  return JSON.parse(raw.textContent);
}

// Compute the concepts that answer `cqId` without placing the CQ node on the canvas.
function conceptsForCq(graph, cqId) {
  const cqShort = cqId.replace(/^cq:/, "");
  const ids = new Set();
  for (const edge of graph.edges) {
    if (edge.target === cqId && edge.type === "serves") ids.add(edge.source);
    if (edge.direct_concept_edge && Array.isArray(edge.cq_ids) && edge.cq_ids.includes(cqShort)) {
      ids.add(edge.source);
      ids.add(edge.target);
    }
  }
  return ids;
}

function computeSubgraph(graph, lens, cqId, typeFilter, reviewFilter, searchQuery) {
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  const includeMeta = lens === "provenance";

  let candidateNodes = graph.nodes.filter((n) => {
    if (n.type === "competency_question") return false;
    if (!includeMeta && META_TYPES.has(n.type)) return false;
    return true;
  });

  if (cqId && cqId !== "ALL") {
    const cqSet = conceptsForCq(graph, cqId);
    candidateNodes = candidateNodes.filter((n) => {
      if (cqSet.has(n.id)) return true;
      if (includeMeta && n.type === "assertion") {
        return graph.edges.some((e) => e.source === n.id && e.target === cqId);
      }
      return false;
    });
  }

  let kept = new Set(candidateNodes.map((n) => n.id));
  if (LENS_PRIMARY_TYPES[lens]) {
    const primary = LENS_PRIMARY_TYPES[lens];
    const seeds = new Set(candidateNodes.filter((n) => primary.has(n.type)).map((n) => n.id));
    const expanded = new Set(seeds);
    graph.edges.forEach((e) => {
      if (!kept.has(e.source) || !kept.has(e.target)) return;
      if (seeds.has(e.source)) expanded.add(e.target);
      if (seeds.has(e.target)) expanded.add(e.source);
    });
    kept = expanded;
  }

  let nodes = candidateNodes.filter((n) => {
    if (!kept.has(n.id)) return false;
    if (typeFilter !== "ALL" && n.type !== typeFilter) return false;
    if (reviewFilter !== "ALL") {
      if (reviewFilter === "needs_re_review" && !n.needs_re_review) return false;
      if (reviewFilter === "disputed" && !n.disputed) return false;
      if (reviewFilter !== "needs_re_review" && reviewFilter !== "disputed" && n.review_state !== reviewFilter) return false;
    }
    return true;
  });

  const hasQuery = queryTokens(searchQuery).length > 0;
  let matchIds = new Set();
  if (hasQuery) {
    const allowedInLens = new Set(nodes.map((n) => n.id));
    let hits = searchConcepts(graph, searchQuery, allowedInLens);
    // If current lens/filter hides every match, broaden across all non-meta concepts so search always finds them.
    if (!hits.length) {
      hits = searchConcepts(graph, searchQuery, null);
    }
    matchIds = new Set(hits.map((n) => n.id));
    const withNeighbors = new Set(matchIds);
    graph.edges.forEach((e) => {
      const s = nodeById.get(e.source);
      const t = nodeById.get(e.target);
      if (!s || !t) return;
      if (!includeMeta && (META_TYPES.has(s.type) || META_TYPES.has(t.type))) return;
      if (matchIds.has(e.source)) withNeighbors.add(e.target);
      if (matchIds.has(e.target)) withNeighbors.add(e.source);
    });
    nodes = graph.nodes.filter((n) => withNeighbors.has(n.id));
  }

  const finalIds = new Set(nodes.map((n) => n.id));
  const edges = graph.edges.filter((e) => {
    if (!finalIds.has(e.source) || !finalIds.has(e.target)) return false;
    if (!includeMeta) {
      const s = nodeById.get(e.source);
      const t = nodeById.get(e.target);
      if (!s || !t || META_TYPES.has(s.type) || META_TYPES.has(t.type)) return false;
    }
    return true;
  });
  return { nodes, edges, matchIds, queryActive: hasQuery };
}

function initApp() {
  const graph = loadGraphData();
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  let selectedId = null;

  document.getElementById("hdr-title").textContent = `${graph.ontology.name} — Ontology Review Report`;
  document.getElementById("hdr-meta").textContent =
    `Schema v${graph.schema_version} | Ontology v${graph.ontology.version} | Mode: ${graph.mode}`;

  const lensSelect = document.getElementById("lens-select");
  const cqSelect = document.getElementById("cq-select");
  cqSelect.appendChild(el("option", { value: "ALL" }, "All questions"));
  graph.nodes.filter((n) => n.type === "competency_question").forEach((cq) => {
    cqSelect.appendChild(el("option", { value: cq.id }, cq.label));
  });
  cqSelect.value = "ALL";

  const typeSelect = document.getElementById("type-filter");
  typeSelect.appendChild(el("option", { value: "ALL" }, "All types"));
  [...new Set(graph.nodes.filter((n) => n.type !== "competency_question").map((n) => n.type))].sort().forEach((t) => {
    typeSelect.appendChild(el("option", { value: t }, t));
  });

  function switchTab(tabId) {
    document.querySelectorAll(".tabs button[data-tab]").forEach((b) => {
      b.setAttribute("aria-selected", b.dataset.tab === tabId ? "true" : "false");
    });
    document.querySelectorAll(".view").forEach((v) => {
      v.classList.toggle("active", v.id === `view-${tabId}`);
    });
  }

  let applyHighlight = () => {};

  function inspectEdge(edge, jumpToInspector) {
    selectedId = null;
    applyHighlight(null);
    if (edge.assertion_id && nodeById.has(`assertion:${edge.assertion_id}`)) {
      renderInspector(nodeById.get(`assertion:${edge.assertion_id}`), edge);
    } else {
      renderInspector({
        id: edge.id,
        type: "relationship",
        label: `${edge.source.id || edge.source} —${edge.type}→ ${edge.target.id || edge.target}`,
        relationship: edge.type,
        evidence_refs: edge.evidence_refs || [],
        established_by: edge.established_by,
        authority_role: edge.authority_role,
        unresolved_note: edge.unresolved_note,
      }, edge);
    }
    if (jumpToInspector) switchTab("inspector");
  }

  function inspectNode(nodeId, jumpToInspector) {
    selectedId = nodeId;
    renderInspector(nodeById.get(nodeId), null);
    document.querySelectorAll(".node-btn").forEach((b) => {
      b.classList.toggle("selected", b.dataset.id === nodeId);
    });
    applyHighlight(nodeId);
    if (jumpToInspector) switchTab("inspector");
  }

  function renderInspector(node, edgeContext) {
    ["explorer-inspector", "full-inspector"].forEach((containerId) => {
      const box = document.getElementById(containerId);
      box.textContent = "";
      if (!node) {
        box.appendChild(el("p", null, "Click any concept circle or relationship line to inspect its connections, underlying assertions, and supporting source citations."));
        return;
      }
      box.appendChild(el("h3", null, node.label || node.id));
      const badges = el("div", { class: "kv" });
      badges.appendChild(el("span", { class: "badge" }, node.type));
      if (typeof node.concept_degree === "number" && !META_TYPES.has(node.type)) {
        badges.appendChild(el("span", { class: "badge" }, `${node.concept_degree} concept neighbor(s)`));
      }
      if (node.review_state && node.review_state !== "n/a") {
        badges.appendChild(el("span", { class: `badge ${badgeClass(node.review_state)}` }, `[${node.review_state.toUpperCase()}]`));
      }
      if (node.promotion_status) badges.appendChild(el("span", { class: `badge ${badgeClass(node.promotion_status)}` }, `[${node.promotion_status.toUpperCase()}]`));
      if (node.needs_re_review) badges.appendChild(el("span", { class: "badge warn" }, "[NEEDS RE-REVIEW]"));
      if (node.disputed) badges.appendChild(el("span", { class: "badge err" }, "[DISPUTED]"));
      if (node.has_human_override) badges.appendChild(el("span", { class: "badge ok" }, "[BAE OVERRIDE — AUTHORITATIVE]"));
      box.appendChild(badges);

      // Human / BAE overrides ALWAYS appear first as authoritative truth.
      if (Array.isArray(node.human_overrides) && node.human_overrides.length) {
        const ovrBox = el("div", { class: "card" });
        ovrBox.style.borderColor = "#1b6e3c";
        ovrBox.style.background = "#eaf7ee";
        ovrBox.appendChild(el("h3", null, "Authoritative Human / BAE Override (Precedence #1)"));
        node.human_overrides.forEach((ovr) => {
          ovrBox.appendChild(el("div", { class: "kv" }, `${ovr.id}: ${ovr.statement}`));
          ovrBox.appendChild(el("div", { class: "kv" }, `Rationale: ${ovr.rationale}`));
          ovrBox.appendChild(el("div", { class: "kv code" },
            `Decided by ${ovr.decided_by} on ${ovr.decided_on}` +
            (ovr.supersedes_assertion_ids && ovr.supersedes_assertion_ids.length
              ? ` | Supersedes: ${ovr.supersedes_assertion_ids.join(", ")}` : "")));
        });
        box.appendChild(ovrBox);
      }

      if (edgeContext) {
        const sId = edgeContext.source.id || edgeContext.source;
        const tId = edgeContext.target.id || edgeContext.target;
        box.appendChild(el("div", { class: "kv code" }, `${sId} —${edgeContext.type}→ ${tId}`));
      }

      const fields = [
        ["ID", node.id],
        ["Definition", node.definition],
        ["Tool", node.tool],
        ["Risk", node.risk],
        ["Transition", node.transition ? `${node.transition.from} -> ${node.transition.to}` : null],
        ["Locator", node.locator],
        ["Source Summary", node.summary],
        ["Revision", node.revision],
        ["Classification", node.export_classification],
        ["Established By", node.established_by],
        ["Authority Role", node.authority_role],
        ["Relationship", node.relationship],
        ["Unresolved Note", node.unresolved_note],
      ];
      fields.forEach(([label, val]) => {
        if (val === undefined || val === null || val === "") return;
        const row = el("div", { class: "kv" });
        row.appendChild(el("strong", null, `${label}: `));
        const href = label === "Locator" ? safeHref(val) : null;
        if (href) row.appendChild(el("a", { href, target: "_blank", rel: "noopener noreferrer" }, val));
        else row.appendChild(el("span", { class: label === "Locator" || label === "ID" ? "code" : null }, String(val)));
        box.appendChild(row);
      });

      if (node.review) {
        const revRow = el("div", { class: "kv" });
        revRow.appendChild(el("strong", null, "Review: "));
        revRow.appendChild(el("span", null, `${node.review.outcome} by ${node.review.by} on ${node.review.on}${node.review.note ? ` (${node.review.note})` : ""}`));
        box.appendChild(revRow);
      }

      // Pivot bar keeping this concept selected across perspectives.
      if (!META_TYPES.has(node.type)) {
        const pivotBar = el("div", { class: "kv" });
        pivotBar.appendChild(el("strong", null, "Pivot view: "));
        [
          ["concepts", "All"],
          ["technologies", "Technologies"],
          ["capabilities", "Capabilities"],
          ["policies", "Policies"],
          ["initiatives", "Workloads/Initiatives"],
          ["provenance", "Sources"],
        ].forEach(([lensKey, label]) => {
          const pb = el("button", { class: "badge", type: "button" }, label);
          pb.style.cursor = "pointer";
          pb.addEventListener("click", () => {
            lensSelect.value = lensKey;
            selectedId = node.id;
            renderExplorer();
            switchTab("explorer");
            applyHighlight(node.id);
          });
          pivotBar.appendChild(pb);
        });
        box.appendChild(pivotBar);
      }

      // Show connected assertions & evidence grouped into 4 explicit source buckets (with gaps).
      const relatedDirectEdges = graph.edges.filter(
        (e) => e.direct_concept_edge && (e.source === node.id || e.target === node.id)
      );
      if (relatedDirectEdges.length || !META_TYPES.has(node.type)) {
        const buckets = { ms_learn: [], bcgov: [], skills: [], other: [] };
        relatedDirectEdges.forEach((re) => {
          (re.evidence_refs || []).forEach((ref) => {
            const srcNode = nodeById.get(`source:${ref.source_id}`);
            buckets[classifySourceBucket(srcNode)].push({ edge: re, ref, srcNode });
          });
        });
        box.appendChild(el("h4", null, "Evidence by Source Category"));
        [
          ["ms_learn", "Microsoft Learn"],
          ["bcgov", "BC Gov Guidance"],
          ["skills", "Our Skills"],
          ["other", "Other Repos"],
        ].forEach(([key, title]) => {
          const det = el("details", buckets[key].length ? { open: "open" } : null);
          det.style.marginBottom = "8px";
          const sum = el("summary", null, `${title} (${buckets[key].length})`);
          sum.style.cursor = "pointer";
          sum.style.fontWeight = "600";
          det.appendChild(sum);
          if (!buckets[key].length) {
            det.appendChild(el("div", { class: "kv" }, `Gap: No ${title} evidence recorded yet for ${node.label || node.id}.`));
          } else {
            buckets[key].forEach(({ edge, ref, srcNode }) => {
              const card = el("div", { class: "card" });
              const other = edge.source === node.id ? edge.target : edge.source;
              const dir = edge.source === node.id ? `—${edge.type}→ ${other}` : `←${edge.type}— ${other}`;
              const btn = el("button", { class: "link-btn", type: "button" }, `${edge.assertion_id}: ${dir}`);
              btn.addEventListener("click", () => inspectEdge(edge, false));
              card.appendChild(btn);
              card.appendChild(el("div", { class: "kv code" },
                `${ref.source_id}@${ref.revision}${srcNode && srcNode.locator ? ` (${srcNode.locator})` : ""}`));
              if (ref.excerpt) card.appendChild(el("div", { class: "kv" }, `"${ref.excerpt}"`));
              if (srcNode && srcNode.summary) card.appendChild(el("div", { class: "kv" }, `Source summary: ${srcNode.summary}`));
              det.appendChild(card);
            });
          }
          box.appendChild(det);
        });
      }

      if (Array.isArray(node.evidence_refs) && node.evidence_refs.length) {
        box.appendChild(el("h4", null, "Supporting Sources"));
        node.evidence_refs.forEach((ref) => {
          const srcNode = nodeById.get(`source:${ref.source_id}`);
          const p = el("div", { class: "kv" });
          const btn = el("button", { class: "link-btn", type: "button" }, `${ref.source_id} (${ref.revision})`);
          btn.addEventListener("click", () => inspectNode(`source:${ref.source_id}`, false));
          p.appendChild(btn);
          if (srcNode && srcNode.locator) p.appendChild(el("span", { class: "code" }, ` ${srcNode.locator}`));
          if (ref.excerpt) p.appendChild(el("div", null, `"${ref.excerpt}"`));
          if (srcNode && srcNode.summary) p.appendChild(el("div", { class: "kv" }, `Source summary: ${srcNode.summary}`));
          box.appendChild(p);
        });
      }
      if (Array.isArray(node.evidence) && node.evidence.length) {
        box.appendChild(el("h4", null, "Evidence Citations"));
        node.evidence.forEach((c) => box.appendChild(el("div", { class: "kv code" }, c)));
      }
      if (Array.isArray(node.blocked_reasons) && node.blocked_reasons.length) {
        box.appendChild(el("h4", null, "Blocked Reasons"));
        node.blocked_reasons.forEach((r) => box.appendChild(el("div", { class: "kv" }, r)));
      }
    });
  }

  function renderSummary() {
    const root = document.getElementById("summary-content");
    root.textContent = "";
    const s = graph.summary;
    const conceptCount = graph.nodes.filter((n) => !META_TYPES.has(n.type)).length;
    const cards = el("div", { class: "grid-summary" });
    [
      ["Concepts", conceptCount],
      ["Direct Links", graph.edges.filter((e) => e.direct_concept_edge).length],
      ["BAE Overrides", s.human_overrides_count || 0],
      ["Sources", graph.nodes.filter((n) => n.type === "source").length],
      ["Open Conflicts", (s.conflicts || []).length],
      ["Promotion Ready", s.promotion_ready ? "YES" : "NO"],
    ].forEach(([label, val]) => {
      const c = el("div", { class: "card" });
      c.appendChild(el("h3", null, label));
      c.appendChild(el("div", { class: "num" }, String(val)));
      cards.appendChild(c);
    });
    root.appendChild(cards);

    root.appendChild(el("h3", null, "Competency Question Coverage & Claims"));
    const cqTbl = el("table");
    cqTbl.appendChild(el("thead")).appendChild(el("tr"));
    ["Question", "Linked Elements", "Linked Assertions", "Status"].forEach((h) =>
      cqTbl.querySelector("tr").appendChild(el("th", null, h)));
    const cqBody = cqTbl.appendChild(el("tbody"));
    (s.cq_coverage || []).forEach((row) => {
      const tr = el("tr");
      const btn = el("button", { class: "link-btn", type: "button" }, `${row.id}: ${row.question}`);
      btn.addEventListener("click", () => { cqSelect.value = `cq:${row.id}`; renderExplorer(); switchTab("explorer"); });
      tr.appendChild(el("td")).appendChild(btn);
      tr.appendChild(el("td", null, String(row.element_count)));
      const aCell = el("td");
      (row.assertion_ids || []).forEach((aid) => {
        const ab = el("button", { class: "link-btn", type: "button" }, aid);
        ab.style.marginRight = "8px";
        ab.addEventListener("click", () => inspectNode(`assertion:${aid}`, true));
        aCell.appendChild(ab);
      });
      tr.appendChild(aCell);
      tr.appendChild(el("td", null, row.summary_note || "Covered"));
      cqBody.appendChild(tr);
    });
    root.appendChild(cqTbl);

    if (Array.isArray(s.conflicts) && s.conflicts.length) {
      root.appendChild(el("h3", null, "Source Disagreements"));
      const ct = el("table");
      ct.appendChild(el("thead")).appendChild(el("tr"));
      ["Disputing Assertion", "Target Assertion", "Summary"].forEach((h) =>
        ct.querySelector("tr").appendChild(el("th", null, h)));
      const cb = ct.appendChild(el("tbody"));
      s.conflicts.forEach((c) => {
        const tr = el("tr");
        const b1 = el("button", { class: "link-btn", type: "button" }, c.assertion_id);
        b1.addEventListener("click", () => inspectNode(`assertion:${c.assertion_id}`, true));
        tr.appendChild(el("td")).appendChild(b1);
        const b2 = el("button", { class: "link-btn", type: "button" }, c.target_id);
        b2.addEventListener("click", () => inspectNode(`assertion:${c.target_id}`, true));
        tr.appendChild(el("td")).appendChild(b2);
        tr.appendChild(el("td", null, c.message));
        cb.appendChild(tr);
      });
      root.appendChild(ct);
    }
  }

  function renderExplorer() {
    const searchVal = document.getElementById("concept-search").value;
    const sub = computeSubgraph(
      graph, lensSelect.value, cqSelect.value, typeSelect.value, document.getElementById("review-filter").value, searchVal
    );
    const searchStatusEl = document.getElementById("search-status");
    if (searchStatusEl) {
      if (!sub.queryActive) {
        searchStatusEl.textContent = "";
      } else if (!sub.matchIds.size) {
        searchStatusEl.textContent = `No matches for "${searchVal.trim()}"`;
      } else {
        const neighborCount = Math.max(0, sub.nodes.length - sub.matchIds.size);
        searchStatusEl.textContent = `${sub.matchIds.size} match(es)` + (neighborCount ? ` (+${neighborCount} neighbors)` : "");
      }
    }
    const neighbors = new Map(sub.nodes.map((n) => [n.id, new Set([n.id])]));
    sub.edges.forEach((e) => {
      if (neighbors.has(e.source)) neighbors.get(e.source).add(e.target);
      if (neighbors.has(e.target)) neighbors.get(e.target).add(e.source);
    });

    // Size circles strictly by distinct meaningful concept neighbors (immune to CQs/citations).
    const maxConceptDeg = Math.max(1, ...sub.nodes.map((n) => n.concept_degree || 0));
    const radiusScale = scaleSqrt().domain([0, maxConceptDeg]).range([8, 28]);

    const sortedForList = [...sub.nodes].sort((a, b) => {
      if (sub.queryActive) {
        const am = sub.matchIds.has(a.id) ? 1 : 0;
        const bm = sub.matchIds.has(b.id) ? 1 : 0;
        if (am !== bm) return bm - am;
      }
      return (b.concept_degree || 0) - (a.concept_degree || 0) || a.id.localeCompare(b.id);
    });
    const listBox = document.getElementById("node-list");
    listBox.textContent = "";
    if (sub.queryActive && !sortedForList.length) {
      listBox.appendChild(el("p", { class: "kv" }, `No concepts matched "${searchVal.trim()}". Click Clear to show all.`));
    }
    sortedForList.forEach((n) => {
      const btn = el("button", { class: "node-btn", type: "button", "data-id": n.id });
      const dot = el("span", { class: "dot" });
      dot.style.background = TYPE_COLORS[n.type] || "#475569";
      btn.appendChild(dot);
      if (sub.queryActive && sub.matchIds.has(n.id)) {
        btn.appendChild(el("span", { class: "badge match" }, "match"));
      }
      btn.appendChild(el("span", { class: "badge" }, `${n.type} (${n.concept_degree || 0})`));
      btn.appendChild(document.createTextNode(` ${shortLabel(n)}`));
      btn.addEventListener("click", () => inspectNode(n.id, false));
      listBox.appendChild(btn);
    });

    const svg = select("#graph-svg");
    svg.selectAll("*").remove();
    const svgEl = document.getElementById("graph-svg");
    const width = svgEl.clientWidth || 760;
    const height = svgEl.clientHeight || 600;
    const g = svg.append("g");
    const zoomBehavior = zoom().scaleExtent([0.2, 4]).on("zoom", (ev) => g.attr("transform", ev.transform));
    svg.call(zoomBehavior);
    svg.on("click", (ev) => {
      if (ev.target === svgEl) {
        selectedId = null;
        applyHighlight(null);
        renderInspector(null, null);
      }
    });

    const simNodes = sub.nodes.map((n, idx) => ({
      ...n,
      r: radiusScale(n.concept_degree || 0),
      ...hashPos(n.id, idx),
    }));
    const simEdges = sub.edges.map((e) => ({ ...e }));

    const sim = forceSimulation(simNodes)
      .force("link", forceLink(simEdges).id((d) => d.id).distance((d) => 110 + (d.source.r || 10) + (d.target.r || 10)))
      .force("charge", forceManyBody().strength(-460))
      .force("center", forceCenter(width / 2, height / 2))
      .force("collide", forceCollide((d) => d.r + 32))
      .stop();
    for (let i = 0; i < 180; i += 1) sim.tick();

    const link = g.append("g").selectAll("line").data(simEdges).join("line")
      .style("cursor", "pointer")
      .attr("stroke", (d) => (d.disputed || d.type === "contradicts" ? "#b42318" : "#94a3b8"))
      .attr("stroke-width", (d) => (d.direct_concept_edge ? 2.2 : 1.4))
      .attr("stroke-opacity", 0.75)
      .attr("stroke-dasharray", (d) => (d.disputed || d.type === "contradicts" ? "5,3" : null))
      .on("click", (ev, d) => { ev.stopPropagation(); inspectEdge(d, false); });

    const edgeLabels = g.append("g").selectAll("text").data(simEdges).join("text")
      .attr("font-size", "9.5px")
      .attr("fill", "#334155")
      .attr("text-anchor", "middle")
      .attr("paint-order", "stroke")
      .attr("stroke", "#ffffff")
      .attr("stroke-width", "3px")
      .attr("opacity", (d) => (d.direct_concept_edge ? 0.85 : 0))
      .text((d) => d.type);

    const nodeG = g.append("g").selectAll("g").data(simNodes).join("g")
      .style("cursor", "pointer")
      .on("mouseenter", (_, d) => applyHighlight(d.id))
      .on("mouseleave", () => applyHighlight(selectedId))
      .on("click", (ev, d) => { ev.stopPropagation(); inspectNode(d.id, false); })
      .call(drag().on("drag", (ev, d) => { d.x = ev.x; d.y = ev.y; updatePositions(); }));

    nodeG.append("title").text((d) => `${d.label || d.id} (${d.type}, ${d.concept_degree || 0} concept neighbors)`);

    nodeG.append("circle")
      .attr("r", (d) => d.r)
      .attr("fill", (d) => TYPE_COLORS[d.type] || "#475569")
      .attr("stroke", (d) => {
        if (sub.queryActive && sub.matchIds.has(d.id)) return "#0f4c81";
        if (d.has_human_override) return "#1b6e3c";
        if (d.disputed || d.promotion_status === "blocked") return "#b42318";
        return "#ffffff";
      })
      .attr("stroke-width", (d) => (
        (sub.queryActive && sub.matchIds.has(d.id)) || d.has_human_override || d.disputed || d.promotion_status === "blocked" ? 3.5 : 2
      ));

    nodeG.append("text")
      .attr("y", (d) => d.r + 14)
      .attr("text-anchor", "middle")
      .attr("font-size", (d) => ((d.concept_degree || 0) >= Math.max(3, maxConceptDeg * 0.5) ? "12px" : "10.5px"))
      .attr("font-weight", (d) => ((d.concept_degree || 0) >= Math.max(3, maxConceptDeg * 0.5) ? "700" : "500"))
      .attr("fill", "#1c2430")
      .attr("paint-order", "stroke")
      .attr("stroke", "#ffffff")
      .attr("stroke-width", "3px")
      .text((d) => shortLabel(d));

    applyHighlight = (focusId) => {
      if (!focusId || !neighbors.has(focusId)) {
        nodeG.attr("opacity", 1);
        link.attr("stroke-opacity", 0.75);
        edgeLabels.attr("opacity", (d) => (d.direct_concept_edge ? 0.85 : 0));
        return;
      }
      const active = neighbors.get(focusId);
      nodeG.attr("opacity", (d) => (active.has(d.id) ? 1 : 0.16));
      link.attr("stroke-opacity", (d) => (d.source.id === focusId || d.target.id === focusId ? 0.95 : 0.1));
      edgeLabels.attr("opacity", (d) => (d.source.id === focusId || d.target.id === focusId ? 1 : 0));
    };

    function updatePositions() {
      link.attr("x1", (d) => d.source.x).attr("y1", (d) => d.source.y)
        .attr("x2", (d) => d.target.x).attr("y2", (d) => d.target.y);
      edgeLabels
        .attr("x", (d) => (d.source.x + d.target.x) / 2)
        .attr("y", (d) => (d.source.y + d.target.y) / 2 - 4);
      nodeG.attr("transform", (d) => `translate(${d.x},${d.y})`);
    }
    updatePositions();

    if (simNodes.length) {
      const pad = 65;
      const xs = simNodes.map((n) => n.x);
      const ys = simNodes.map((n) => n.y);
      const minX = Math.min(...xs) - pad;
      const maxX = Math.max(...xs) + pad;
      const minY = Math.min(...ys) - pad;
      const maxY = Math.max(...ys) + pad;
      const bw = Math.max(1, maxX - minX);
      const bh = Math.max(1, maxY - minY);
      const k = Math.min(1.15, Math.min(width / bw, height / bh));
      const tx = (width - bw * k) / 2 - minX * k;
      const ty = (height - bh * k) / 2 - minY * k;
      svg.call(zoomBehavior.transform, zoomIdentity.translate(tx, ty).scale(k));
    }

    // Start with NO node selected and NO fading on opening view.
    applyHighlight(selectedId);
    if (!selectedId) renderInspector(null, null);
  }

  document.querySelectorAll(".tabs button[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
      if (btn.dataset.tab === "explorer") renderExplorer();
    });
  });
  const searchInput = document.getElementById("concept-search");
  let searchTimer = null;
  const runSearch = (selectTop) => {
    switchTab("explorer");
    renderExplorer();
    if (selectTop) {
      const hits = searchConcepts(graph, searchInput.value, null);
      if (hits.length) inspectNode(hits[0].id, false);
    }
  };
  searchInput.addEventListener("input", () => {
    if (searchTimer) clearTimeout(searchTimer);
    searchTimer = setTimeout(() => runSearch(false), 120);
  });
  document.getElementById("search-go").addEventListener("click", () => runSearch(true));
  document.getElementById("search-clear").addEventListener("click", () => {
    searchInput.value = "";
    selectedId = null;
    renderExplorer();
    searchInput.focus();
  });
  searchInput.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") runSearch(true);
    if (ev.key === "Escape") {
      searchInput.value = "";
      selectedId = null;
      renderExplorer();
    }
  });

  lensSelect.addEventListener("change", () => { renderExplorer(); });
  cqSelect.addEventListener("change", () => { renderExplorer(); });
  typeSelect.addEventListener("change", () => { renderExplorer(); });
  document.getElementById("review-filter").addEventListener("change", () => { renderExplorer(); });

  renderSummary();
  switchTab("explorer");
  renderExplorer();
}

window.addEventListener("DOMContentLoaded", initApp);
