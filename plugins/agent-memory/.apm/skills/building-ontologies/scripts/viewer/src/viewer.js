import { select } from "d3-selection";
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from "d3-force";
import { zoom, zoomIdentity } from "d3-zoom";
import { drag } from "d3-drag";
import { scaleSqrt } from "d3-scale";

const TYPE_COLORS = {
  competency_question: "#0f4c81",
  entity: "#1b6e3c",
  attribute: "#2b8a6e",
  guard: "#9a5b00",
  action: "#b42318",
  assertion: "#6d28d9",
  source: "#334155",
  relationship: "#0284c7",
  metric: "#0d9488",
  axiom: "#64748b",
  external_subject: "#2563eb",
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
  if (node.type === "competency_question") return node.id.replace(/^cq:/, "");
  if (node.type === "assertion") return node.id.replace(/^assertion:/, "");
  const raw = String(node.label || node.id);
  const cleaned = raw.replace(/^\[[^\]]+\]\s*/, "");
  return cleaned.length > 26 ? `${cleaned.slice(0, 24)}…` : cleaned;
}

function hashPos(id, idx) {
  let h = 2166136261 ^ idx;
  for (let i = 0; i < id.length; i += 1) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const angle = ((h >>> 0) % 360) * (Math.PI / 180);
  const radius = 100 + ((h >>> 8) % 220);
  return { x: 420 + Math.cos(angle) * radius, y: 300 + Math.sin(angle) * radius };
}

function badgeClass(state) {
  if (state === "validated" || state === "corrected" || state === "eligible") return "ok";
  if (state === "rejected" || state === "blocked" || state === "disputed" || state === "excluded") return "err";
  return "warn";
}

function loadGraphData() {
  const raw = document.getElementById("ontology-graph-data");
  if (!raw) throw new Error("Missing #ontology-graph-data element");
  return JSON.parse(raw.textContent);
}

function computeSubgraph(graph, cqId, typeFilter, reviewFilter) {
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  let allowedIds = new Set(graph.nodes.map((n) => n.id));
  if (cqId && cqId !== "ALL") {
    allowedIds = new Set([cqId]);
    let changed = true;
    while (changed) {
      changed = false;
      for (const edge of graph.edges) {
        const srcNode = nodeById.get(edge.source);
        const dstNode = nodeById.get(edge.target);
        if (allowedIds.has(edge.source) && !allowedIds.has(edge.target)) {
          if (!dstNode || dstNode.type !== "competency_question") {
            allowedIds.add(edge.target);
            changed = true;
          }
        }
        if (allowedIds.has(edge.target) && !allowedIds.has(edge.source)) {
          if (!srcNode || srcNode.type !== "competency_question") {
            allowedIds.add(edge.source);
            changed = true;
          }
        }
      }
    }
  }
  const nodes = graph.nodes.filter((n) => {
    if (!allowedIds.has(n.id)) return false;
    if (typeFilter !== "ALL" && n.type !== typeFilter) return false;
    if (reviewFilter !== "ALL") {
      if (reviewFilter === "needs_re_review" && !n.needs_re_review) return false;
      if (reviewFilter === "disputed" && !n.disputed) return false;
      if (reviewFilter !== "needs_re_review" && reviewFilter !== "disputed" && n.review_state !== reviewFilter) return false;
    }
    return true;
  });
  const kept = new Set(nodes.map((n) => n.id));
  const edges = graph.edges.filter((e) => kept.has(e.source) && kept.has(e.target));
  return { nodes, edges };
}

function initApp() {
  const graph = loadGraphData();
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  let selectedId = null;

  document.getElementById("hdr-title").textContent = `${graph.ontology.name} — Ontology Review Report`;
  document.getElementById("hdr-meta").textContent =
    `Schema v${graph.schema_version} | Ontology v${graph.ontology.version} | Mode: ${graph.mode}`;

  const cqSelect = document.getElementById("cq-select");
  cqSelect.appendChild(el("option", { value: "ALL" }, "All competency questions (full landscape)"));
  graph.nodes.filter((n) => n.type === "competency_question").forEach((cq) => {
    cqSelect.appendChild(el("option", { value: cq.id }, cq.label));
  });
  cqSelect.value = "ALL";

  const typeSelect = document.getElementById("type-filter");
  typeSelect.appendChild(el("option", { value: "ALL" }, "All node types"));
  [...new Set(graph.nodes.map((n) => n.type))].sort().forEach((t) => {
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

  function inspectNode(nodeId, jumpToInspector) {
    selectedId = nodeId;
    renderInspector(nodeById.get(nodeId));
    document.querySelectorAll(".node-btn").forEach((b) => {
      b.classList.toggle("selected", b.dataset.id === nodeId);
    });
    applyHighlight(nodeId);
    if (jumpToInspector) switchTab("inspector");
  }

  function renderInspector(node) {
    ["explorer-inspector", "full-inspector"].forEach((containerId) => {
      const box = document.getElementById(containerId);
      box.textContent = "";
      if (!node) {
        box.appendChild(el("p", null, "Select a node, assertion, or claim to inspect its evidence."));
        return;
      }
      box.appendChild(el("h3", null, node.label || node.id));
      const badges = el("div", { class: "kv" });
      badges.appendChild(el("span", { class: "badge" }, node.type));
      if (node.review_state) badges.appendChild(el("span", { class: `badge ${badgeClass(node.review_state)}` }, `[${node.review_state.toUpperCase()}]`));
      if (node.promotion_status) badges.appendChild(el("span", { class: `badge ${badgeClass(node.promotion_status)}` }, `[${node.promotion_status.toUpperCase()}]`));
      if (node.needs_re_review) badges.appendChild(el("span", { class: "badge warn" }, "[NEEDS RE-REVIEW]"));
      if (node.disputed) badges.appendChild(el("span", { class: "badge err" }, "[DISPUTED]"));
      box.appendChild(badges);

      const fields = [
        ["ID", node.id],
        ["Layer", node.layer],
        ["Definition", node.definition],
        ["Decision", node.decision],
        ["Tool", node.tool],
        ["Risk", node.risk],
        ["Transition", node.transition ? `${node.transition.from} -> ${node.transition.to}` : null],
        ["Locator", node.locator],
        ["Revision", node.revision],
        ["Classification", node.export_classification],
        ["Established By", node.established_by],
        ["Authority Role", node.authority_role],
        ["Relationship", node.relationship],
        ["Object / Value", node.object !== undefined ? node.object : node.value],
        ["Unresolved Note", node.unresolved_note],
      ];
      fields.forEach(([label, val]) => {
        if (val === undefined || val === null || val === "") return;
        const row = el("div", { class: "kv" });
        row.appendChild(el("strong", null, `${label}: `));
        const href = label === "Locator" ? safeHref(val) : null;
        if (href) {
          row.appendChild(el("a", { href, target: "_blank", rel: "noopener noreferrer" }, val));
        } else {
          row.appendChild(el("span", { class: label === "Locator" || label === "ID" ? "code" : null }, String(val)));
        }
        box.appendChild(row);
      });

      if (node.review) {
        const revRow = el("div", { class: "kv" });
        revRow.appendChild(el("strong", null, "Review: "));
        revRow.appendChild(el("span", null, `${node.review.outcome} by ${node.review.by} on ${node.review.on}${node.review.note ? ` (${node.review.note})` : ""}`));
        box.appendChild(revRow);
      }
      if (Array.isArray(node.stale_evidence_refs) && node.stale_evidence_refs.length) {
        const warnBox = el("div", { class: "card" });
        warnBox.appendChild(el("h3", null, "Stale Evidence (Needs Re-Review)"));
        node.stale_evidence_refs.forEach((s) => {
          warnBox.appendChild(el("div", { class: "kv" }, `${s.source_id}: reviewed at ${s.reviewed_revision}, current is ${s.current_revision}`));
        });
        box.appendChild(warnBox);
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
    const cards = el("div", { class: "grid-summary" });
    [
      ["Nodes", graph.nodes.length],
      ["Edges", graph.edges.length],
      ["Unreviewed", s.review.unreviewed],
      ["Disputed Claims", (s.conflicts || []).length],
      ["Needs Re-Review", s.stale_assertions_count || 0],
      ["Promotion Ready", s.promotion_ready ? "YES" : "NO"],
    ].forEach(([label, val]) => {
      const c = el("div", { class: "card" });
      c.appendChild(el("h3", null, label));
      c.appendChild(el("div", { class: "num" }, String(val)));
      cards.appendChild(c);
    });
    root.appendChild(cards);

    if (s.filtered && (s.filtered.omitted_sources || s.filtered.omitted_assertions)) {
      root.appendChild(el("p", null,
        `Export filter applied (max classification: ${s.filtered.max_classification}): ` +
        `${s.filtered.omitted_sources} source(s) and ${s.filtered.omitted_assertions} assertion(s) omitted.`));
    }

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

    if (Array.isArray(graph.diagnostics.blocked) && graph.diagnostics.blocked.length) {
      root.appendChild(el("h3", null, "Promotion Blockers"));
      const bt = el("table");
      bt.appendChild(el("thead")).appendChild(el("tr"));
      ["Element", "Reasons"].forEach((h) => bt.querySelector("tr").appendChild(el("th", null, h)));
      const bb = bt.appendChild(el("tbody"));
      graph.diagnostics.blocked.forEach((b) => {
        const tr = el("tr");
        const btn = el("button", { class: "link-btn", type: "button" }, b.id);
        btn.addEventListener("click", () => inspectNode(b.id, true));
        tr.appendChild(el("td")).appendChild(btn);
        tr.appendChild(el("td", null, (b.reasons || []).join("; ")));
        bb.appendChild(tr);
      });
      root.appendChild(bt);
    }
  }

  function renderExplorer() {
    const sub = computeSubgraph(graph, cqSelect.value, typeSelect.value, document.getElementById("review-filter").value);
    const degree = new Map(sub.nodes.map((n) => [n.id, 0]));
    const neighbors = new Map(sub.nodes.map((n) => [n.id, new Set([n.id])]));
    sub.edges.forEach((e) => {
      degree.set(e.source, (degree.get(e.source) || 0) + 1);
      degree.set(e.target, (degree.get(e.target) || 0) + 1);
      if (neighbors.has(e.source)) neighbors.get(e.source).add(e.target);
      if (neighbors.has(e.target)) neighbors.get(e.target).add(e.source);
    });
    const maxDeg = Math.max(1, ...degree.values());
    const radiusScale = scaleSqrt().domain([0, maxDeg]).range([7, 26]);

    // Sort left list by connection count descending so key hub nodes appear first.
    const sortedForList = [...sub.nodes].sort((a, b) => (degree.get(b.id) || 0) - (degree.get(a.id) || 0) || a.id.localeCompare(b.id));
    const listBox = document.getElementById("node-list");
    listBox.textContent = "";
    sortedForList.forEach((n) => {
      const btn = el("button", { class: "node-btn", type: "button", "data-id": n.id });
      btn.appendChild(el("span", { class: "badge" }, `${n.type} (${degree.get(n.id) || 0})`));
      if (n.needs_re_review) btn.appendChild(el("span", { class: "badge warn" }, "RE-REVIEW"));
      if (n.disputed) btn.appendChild(el("span", { class: "badge err" }, "DISPUTED"));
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

    const simNodes = sub.nodes.map((n, idx) => ({
      ...n,
      degree: degree.get(n.id) || 0,
      r: radiusScale(degree.get(n.id) || 0),
      ...hashPos(n.id, idx),
    }));
    const simEdges = sub.edges.map((e) => ({ ...e }));

    const sim = forceSimulation(simNodes)
      .force("link", forceLink(simEdges).id((d) => d.id).distance((d) => 95 + (d.source.r || 10) + (d.target.r || 10)))
      .force("charge", forceManyBody().strength(-420))
      .force("center", forceCenter(width / 2, height / 2))
      .force("collide", forceCollide((d) => d.r + 28))
      .stop();
    for (let i = 0; i < 160; i += 1) sim.tick();

    const link = g.append("g").selectAll("line").data(simEdges).join("line")
      .attr("stroke", (d) => (d.type === "contradicts" ? "#b42318" : "#94a3b8"))
      .attr("stroke-width", (d) => (d.type === "contradicts" ? 2.5 : 1.4))
      .attr("stroke-opacity", 0.7)
      .attr("stroke-dasharray", (d) => (d.type === "contradicts" ? "5,3" : null));

    const edgeLabels = g.append("g").selectAll("text").data(simEdges).join("text")
      .attr("font-size", "9px")
      .attr("fill", "#475569")
      .attr("text-anchor", "middle")
      .attr("opacity", 0)
      .text((d) => d.type);

    const nodeG = g.append("g").selectAll("g").data(simNodes).join("g")
      .style("cursor", "pointer")
      .on("mouseenter", (_, d) => applyHighlight(d.id))
      .on("mouseleave", () => applyHighlight(selectedId))
      .on("click", (_, d) => inspectNode(d.id, false))
      .call(drag()
        .on("drag", (ev, d) => { d.x = ev.x; d.y = ev.y; updatePositions(); }));

    nodeG.append("title").text((d) => `${d.label || d.id} (${d.type}, ${d.degree} connections)`);

    nodeG.append("circle")
      .attr("r", (d) => d.r)
      .attr("fill", (d) => TYPE_COLORS[d.type] || "#475569")
      .attr("stroke", (d) => (d.disputed || d.promotion_status === "blocked" ? "#b42318" : "#ffffff"))
      .attr("stroke-width", (d) => (d.disputed || d.promotion_status === "blocked" ? 3 : 2));

    nodeG.append("text")
      .attr("y", (d) => d.r + 13)
      .attr("text-anchor", "middle")
      .attr("font-size", (d) => (d.degree >= Math.max(3, maxDeg * 0.5) ? "12px" : "10px"))
      .attr("font-weight", (d) => (d.degree >= Math.max(3, maxDeg * 0.5) ? "700" : "500"))
      .attr("fill", "#1c2430")
      .attr("paint-order", "stroke")
      .attr("stroke", "#ffffff")
      .attr("stroke-width", "3px")
      .text((d) => shortLabel(d));

    applyHighlight = (focusId) => {
      if (!focusId || !neighbors.has(focusId)) {
        nodeG.attr("opacity", 1);
        link.attr("stroke-opacity", 0.65);
        edgeLabels.attr("opacity", 0);
        return;
      }
      const active = neighbors.get(focusId);
      nodeG.attr("opacity", (d) => (active.has(d.id) ? 1 : 0.16));
      link.attr("stroke-opacity", (d) => (d.source.id === focusId || d.target.id === focusId ? 0.95 : 0.08));
      edgeLabels.attr("opacity", (d) => (d.source.id === focusId || d.target.id === focusId ? 0.95 : 0));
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

    // Auto-fit entire graph cleanly inside the SVG viewport with padding.
    if (simNodes.length) {
      const pad = 55;
      const xs = simNodes.map((n) => n.x);
      const ys = simNodes.map((n) => n.y);
      const minX = Math.min(...xs) - pad;
      const maxX = Math.max(...xs) + pad;
      const minY = Math.min(...ys) - pad;
      const maxY = Math.max(...ys) + pad;
      const bw = Math.max(1, maxX - minX);
      const bh = Math.max(1, maxY - minY);
      const k = Math.min(1.2, Math.min(width / bw, height / bh));
      const tx = (width - bw * k) / 2 - minX * k;
      const ty = (height - bh * k) / 2 - minY * k;
      svg.call(zoomBehavior.transform, zoomIdentity.translate(tx, ty).scale(k));
    }

    if (selectedId && nodeById.has(selectedId)) {
      applyHighlight(selectedId);
    } else if (sortedForList.length) {
      inspectNode(sortedForList[0].id, false);
    }
  }

  document.querySelectorAll(".tabs button[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
      if (btn.dataset.tab === "explorer") renderExplorer();
    });
  });
  cqSelect.addEventListener("change", () => { selectedId = null; renderExplorer(); });
  typeSelect.addEventListener("change", () => { selectedId = null; renderExplorer(); });
  document.getElementById("review-filter").addEventListener("change", () => { selectedId = null; renderExplorer(); });

  renderSummary();
  renderExplorer();
}

window.addEventListener("DOMContentLoaded", initApp);
