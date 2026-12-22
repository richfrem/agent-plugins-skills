import { humanize } from "./config.js";
import { state, writeHash } from "./state.js";
import { el, safeHref, announce } from "./util.js";
import { svgEl, introText, exampleBlock, howBlock } from "./intro.js";
import { LEARN } from "./intro_text.js";
import { analogyBlock } from "./analogy.js";
import { parseFlowchart, layoutFlowchart, mediaKey, textLines } from "./flowchart.js";
import { forceSimulation, forceLink, forceManyBody, forceCollide, forceX, forceY } from "d3-force";
import { select as d3select } from "d3-selection";
import { drag } from "d3-drag";

// "Learn ontologies" view: a rail of sub-menus on the left, one learning node at a time on the right, and a
// clickable map of how the nodes relate. Nodes come from `overview.learning` (the skill's bundled seed plus
// any area override); the area proof node also shows this report's own worked example.

const AREA_PROOF_MENU = "area-proof";

function learning(graph) {
  const doc = (graph.overview && graph.overview.learning) || {};
  return { menus: doc.menus || [], nodes: doc.nodes || [], edges: doc.meta_edges || [] };
}

function firstNodeId(doc) {
  return (doc.nodes.find((n) => n.id === "ontology") || doc.nodes[0] || {}).id || null;
}

// ---- Rail: menus (top level, with children) holding node buttons --------------------------------------
function rail(doc, select) {
  const nav = el("nav", { class: "lx-rail", "aria-label": LEARN.railLabel });
  const byParent = new Map();
  [...doc.menus].sort((a, b) => (a.order || 0) - (b.order || 0)).forEach((m) => {
    const k = m.parent_id || "";
    if (!byParent.has(k)) byParent.set(k, []);
    byParent.get(k).push(m);
  });
  const nodesIn = (menuId) => doc.nodes.filter((n) => n.menu_id === menuId);
  const menuBlock = (m, depth, grp) => {
    const li = el("li", { class: `lx-menu lx-depth-${depth}${depth === 0 ? ` lx-grp-${grp}` : ""}` });
    const listId = `lx-menu-${m.id}`;
    // Top-level groups start closed (an accordion); sub-menus inside a group start open.
    const startOpen = depth > 0;
    const btn = el("button", { type: "button", class: "lx-menu-toggle", "aria-expanded": String(startOpen), "aria-controls": listId });
    btn.appendChild(el("span", { class: "lx-caret", "aria-hidden": "true" }));
    if (depth === 0) btn.appendChild(el("span", { class: "lx-legend-swatch", "aria-hidden": "true" }));
    btn.appendChild(document.createTextNode(m.label));
    li.appendChild(btn);
    const ul = el("ul", { id: listId, class: "lx-menu-items", hidden: !startOpen });
    (byParent.get(m.id) || []).forEach((child) => ul.appendChild(menuBlock(child, depth + 1, grp)));
    nodesIn(m.id).forEach((n) => {
      const item = el("li");
      const b = el("button", { type: "button", class: "lx-node-btn", "data-learn-node": n.id }, n.title);
      b.addEventListener("click", () => select(n.id, { focusMain: true }));
      item.appendChild(b);
      ul.appendChild(item);
    });
    li.appendChild(ul);
    btn.addEventListener("click", () => {
      const open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", open ? "false" : "true");
      ul.hidden = open;
    });
    return li;
  };
  const top = el("ul", { class: "lx-menus" });
  (byParent.get("") || []).forEach((m, i) => top.appendChild(menuBlock(m, 0, i % 6)));
  nav.appendChild(top);
  return nav;
}

// ---- Mini meta-ontology map (SVG) plus an accessible list of the same links -----------------------------
function metaMap(doc, select) {
  const fig = el("figure", { class: "lx-map" });
  // Header row: title plus a fixed toggle for the text list, so the control never moves with the drawing.
  const mapHead = el("div", { class: "lx-map-head" });
  // The map is an accordion item: its header collapses the drawing to give the topic text more room.
  const mapToggle = el("button", { type: "button", class: "lx-menu-toggle lx-map-toggle", "aria-expanded": "true", "aria-controls": "lx-map-body" });
  mapToggle.appendChild(el("span", { class: "lx-caret", "aria-hidden": "true" }));
  mapToggle.appendChild(el("span", { id: "lx-map-h" }, LEARN.mapTitle));
  mapHead.appendChild(mapToggle);
  const body = el("div", { id: "lx-map-body", class: "lx-map-body" });
  mapToggle.addEventListener("click", () => {
    const open = mapToggle.getAttribute("aria-expanded") !== "true";
    mapToggle.setAttribute("aria-expanded", String(open));
    body.hidden = !open;
    listToggle.hidden = !open;
  });
  const listToggle = el("button", { type: "button", class: "btn-link lx-map-list-toggle", "aria-expanded": "false", "aria-controls": "lx-map-list" }, LEARN.mapList);
  mapHead.appendChild(listToggle);
  fig.appendChild(mapHead);
  fig.appendChild(body);
  // Start from the layered layout (readable, deterministic), then let a light force pass untangle it.
  // Boxes can be dragged; links and their labels follow. Colour = top-level topic group (see legend).
  const lay = layoutFlowchart({
    dir: "LR",
    autoFlip: false,
    nodes: doc.nodes.map((n) => ({ id: n.id, label: n.title })),
    edges: doc.edges.map((e) => ({ id: e.id, source: e.source, target: e.target, label: humanize(e.relation).toLowerCase(), note: e.note })),
  });
  const groupOf = topGroups(doc);
  const nodes = lay.boxes.map((b) => ({ ...b, cx: b.x + b.w / 2, cy: b.y + b.h / 2, x: b.x + b.w / 2, y: b.y + b.h / 2 }));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = doc.edges.filter((e) => byId.has(e.source) && byId.has(e.target))
    .map((e) => ({ id: e.id, source: e.source, target: e.target, label: humanize(e.relation).toLowerCase(), note: e.note }));
  const sim = forceSimulation(nodes)
    .force("link", forceLink(links.map((l) => ({ ...l }))).id((d) => d.id).distance(200).strength(0.1))
    .force("charge", forceManyBody().strength(-520))
    .force("x", forceX((d) => d.cx * 1.25).strength(0.3))
    .force("y", forceY((d) => d.cy * 1.15).strength(0.3))
    .force("collide", forceCollide((d) => Math.hypot(d.w, d.h) / 2 + 26).iterations(3))
    .stop();
  for (let i = 0; i < 200; i += 1) sim.tick();
  const xs = nodes.flatMap((n) => [n.x - n.w / 2, n.x + n.w / 2]);
  const ys = nodes.flatMap((n) => [n.y - n.h / 2, n.y + n.h / 2]);
  const vb = [Math.min(...xs) - 40, Math.min(...ys) - 40, Math.max(...xs) - Math.min(...xs) + 80, Math.max(...ys) - Math.min(...ys) + 80];
  const svg = svgEl("svg", { viewBox: vb.join(" "), class: "lx-map-svg", role: "group", "aria-labelledby": "lx-map-h" });
  const defs = svgEl("defs");
  const marker = svgEl("marker", { id: "lx-map-arrow", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 8, markerHeight: 8, orient: "auto-start-reverse" });
  marker.appendChild(svgEl("path", { d: "M0,0 L10,5 L0,10 z", class: "ix-arrowhead" }));
  defs.appendChild(marker);
  svg.appendChild(defs);
  const name = new Map(nodes.map((n) => [n.id, n.label]));
  const edgeEls = links.map((l) => {
    const g = svgEl("g", { class: "lx-map-edge", "data-source": l.source, "data-target": l.target });
    const tip = svgEl("title");
    tip.textContent = `${name.get(l.source)} ${l.label} ${name.get(l.target)}${l.note ? `. ${l.note}` : ""}`;
    g.appendChild(tip);
    const path = svgEl("path", { fill: "none", class: "ix-edge", "marker-end": "url(#lx-map-arrow)" });
    g.appendChild(path);
    svg.appendChild(g);
    return { l, path };
  });
  const nodeEls = nodes.map((n) => {
    const g = svgEl("g", { class: `lx-map-node lx-grp-${groupOf.get(n.id) ?? 0}`, tabindex: 0, role: "button", "data-learn-node": n.id, "aria-label": `${LEARN.open} ${n.label}` });
    const t = svgEl("title");
    t.textContent = n.label;
    g.appendChild(t);
    g.appendChild(svgEl("rect", { x: -n.w / 2, y: -n.h / 2, width: n.w, height: n.h, rx: 6, class: "lx-map-box" }));
    g.appendChild(svgEl("rect", { x: -n.w / 2, y: -n.h / 2, width: 6, height: n.h, class: "lx-map-swatch" }));
    g.appendChild(boxText({ ...n, x: -n.w / 2, y: -n.h / 2 }));
    g.addEventListener("click", (ev) => { if (!g.dataset.dragged) select(n.id, { focusMain: false }); delete g.dataset.dragged; ev.stopPropagation(); });
    g.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(n.id, { focusMain: true }); } });
    svg.appendChild(g);
    return { n, g };
  });
  // Labels last, so boxes never hide them. Only the active topic's links show a label (tooltips name all).
  const labelEls = links.map((l) => {
    const t = svgEl("text", { "text-anchor": "middle", class: "ix-edge-label lx-map-label", "data-source": l.source, "data-target": l.target }, l.label);
    svg.appendChild(t);
    return { l, t };
  });
  const edgeEnds = (l) => {
    const a = byId.get(l.source);
    const b = byId.get(l.target);
    const clip = (box, to) => {
      const dx = to.x - box.x;
      const dy = to.y - box.y;
      const k = 1 / Math.max(Math.abs(dx) / (box.w / 2 + 2) || 0, Math.abs(dy) / (box.h / 2 + 2) || 0, 1e-6);
      return { x: box.x + dx * k, y: box.y + dy * k };
    };
    return [clip(a, b), clip(b, a)];
  };
  const place = () => {
    nodeEls.forEach(({ n, g }) => g.setAttribute("transform", `translate(${n.x},${n.y})`));
    edgeEls.forEach(({ l, path }) => { const [p, q] = edgeEnds(l); path.setAttribute("d", `M${p.x},${p.y} L${q.x},${q.y}`); });
    const used = [];
    labelEls.forEach(({ l, t }) => {
      const [p, q] = edgeEnds(l);
      let best = null;
      const len = Math.hypot(q.x - p.x, q.y - p.y) || 1;
      const nx = -(q.y - p.y) / len;
      const ny = (q.x - p.x) / len;
      const tries = [];
      [0, 12, -12, 22, -22].forEach((o) => [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8].forEach((f) => tries.push([f, o])));
      for (const [f, o] of tries) {
        const c = { x: p.x + (q.x - p.x) * f + nx * o, y: p.y + (q.y - p.y) * f + ny * o };
        const w = l.label.length * 6.6 + 8;
        const clear = !nodes.some((n) => Math.abs(n.x - c.x) < n.w / 2 + w / 2 && Math.abs(n.y - c.y) < n.h / 2 + 9)
          && !used.some((u) => Math.abs(u.x - c.x) < (u.w + w) / 2 && Math.abs(u.y - c.y) < 16);
        if (clear) { best = { ...c, w }; break; }
      }
      if (!best) { const f = 0.5; best = { x: p.x + (q.x - p.x) * f, y: p.y + (q.y - p.y) * f, w: 0 }; }
      used.push(best);
      t.setAttribute("x", best.x);
      t.setAttribute("y", best.y + 4);
    });
  };
  place();
  nodeEls.forEach(({ n, g }) => {
    d3select(g).datum(n).call(drag()
      .container(svg)
      .on("drag", (ev) => { n.x = ev.x; n.y = ev.y; g.dataset.dragged = "1"; place(); }));
  });
  body.appendChild(legend(doc));
  body.appendChild(svg);
  body.appendChild(el("p", { class: "hint" }, LEARN.mapCaption));
  // Text alternative: every link as a sentence, each end a button.
  const details = el("div", { class: "lx-map-list", id: "lx-map-list", hidden: "" });
  listToggle.addEventListener("click", () => {
    const open = listToggle.getAttribute("aria-expanded") !== "true";
    listToggle.setAttribute("aria-expanded", String(open));
    details.hidden = !open;
  });
  const ul = el("ul");
  const title = new Map(doc.nodes.map((n) => [n.id, n.title]));
  doc.edges.forEach((e) => {
    const li = el("li");
    const a = el("button", { type: "button", class: "btn-link" }, title.get(e.source) || e.source);
    a.addEventListener("click", () => select(e.source, { focusMain: true }));
    const b = el("button", { type: "button", class: "btn-link" }, title.get(e.target) || e.target);
    b.addEventListener("click", () => select(e.target, { focusMain: true }));
    li.append(a, el("span", { class: "ix-rel" }, humanize(e.relation).toLowerCase()), b);
    if (e.note) li.appendChild(el("span", { class: "hint" }, ` ${e.note}`));
    ul.appendChild(li);
  });
  details.appendChild(ul);
  body.appendChild(details);
  return fig;
}

// Each node's top-level menu (a child menu counts as its parent), numbered in menu order for the colour class.
function topGroups(doc) {
  const top = (m) => { let cur = m; while (cur && cur.parent_id) cur = doc.menus.find((x) => x.id === cur.parent_id) || null; return cur || m; };
  const order = [...doc.menus].filter((m) => !m.parent_id).sort((a, b) => (a.order || 0) - (b.order || 0)).map((m) => m.id);
  const out = new Map();
  doc.nodes.forEach((n) => { const m = doc.menus.find((x) => x.id === n.menu_id); out.set(n.id, Math.max(0, order.indexOf(m ? top(m).id : "")) % 6); });
  return out;
}

function legend(doc) {
  const ul = el("ul", { class: "lx-legend", "aria-label": LEARN.legend });
  [...doc.menus].filter((m) => !m.parent_id).sort((a, b) => (a.order || 0) - (b.order || 0)).forEach((m, i) => {
    if (!doc.nodes.some((n) => n.menu_id === m.id || doc.menus.some((c) => c.parent_id === m.id && c.id === n.menu_id))) return;
    const li = el("li", { class: `lx-grp-${i % 6}` });
    li.appendChild(el("span", { class: "lx-legend-swatch", "aria-hidden": "true" }));
    li.appendChild(el("span", null, m.label));
    ul.appendChild(li);
  });
  return ul;
}

// A box label as one <text> with a <tspan> per wrapped line.
function boxText(b) {
  const t = svgEl("text", { "text-anchor": "middle", class: "lx-box-text" });
  textLines(b).forEach((ln) => t.appendChild(svgEl("tspan", { x: ln.x, y: ln.y }, ln.text)));
  return t;
}

// ---- Media: pre-rendered SVG from the build, else laid out here; images need alt text --------------------
function mediaFigure(m) {
  const fig = el("figure", { class: "ix-figure lx-media" });
  if (m.kind === "mermaid" && m.mermaid) {
    const tpl = document.getElementById("learning-media");
    const pre = tpl && tpl.content ? tpl.content.querySelector(`svg[data-media-key="${mediaKey(m.mermaid)}"]`) : null;
    if (pre) fig.appendChild(pre.cloneNode(true));
    else fig.appendChild(runtimeFlowchart(m));
  } else if ((m.kind === "image" || m.kind === "svg") && m.alt && m.src && /^(data:image\/|\.{0,2}\/?[A-Za-z0-9_./-]+$)/.test(m.src) && !/^\/\//.test(m.src)) {
    fig.appendChild(el("img", { src: m.src, alt: m.alt || "", class: "lx-media-img" }));
  } else {
    return null;
  }
  if (m.caption) fig.appendChild(el("figcaption", { class: "hint" }, m.caption));
  fig.appendChild(mediaText(m));
  if (m.repaired_from) fig.appendChild(el("p", { class: "hint lx-repaired" }, `${LEARN.repaired}: ${m.repaired_from}`));
  return fig;
}

// Text alternative under every diagram: the flowchart's links as sentences, or an image's description.
function mediaText(m) {
  const det = el("details", { class: "lx-media-text" });
  det.appendChild(el("summary", null, LEARN.mediaText));
  if (m.kind === "mermaid") {
    const fc = parseFlowchart(m.mermaid);
    const name = new Map(fc.nodes.map((n) => [n.id, n.label]));
    const ul = el("ul");
    fc.edges.forEach((e) => ul.appendChild(el("li", null, `${name.get(e.source)} ${e.label || "→"} ${name.get(e.target)}`)));
    if (!fc.edges.length) fc.nodes.forEach((n) => ul.appendChild(el("li", null, n.label)));
    det.appendChild(ul);
  } else {
    det.appendChild(el("p", null, m.alt));
  }
  return det;
}

function runtimeFlowchart(m) {
  const lay = layoutFlowchart(parseFlowchart(m.mermaid));
  const id = `lx-arrow-${mediaKey(m.mermaid)}`;
  const svg = svgEl("svg", { width: lay.width, height: lay.height, viewBox: `0 0 ${lay.width} ${lay.height}`, class: "lx-media-svg", role: "img", "aria-label": m.alt || "" });
  const defs = svgEl("defs");
  const marker = svgEl("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 8, markerHeight: 8, orient: "auto-start-reverse" });
  marker.appendChild(svgEl("path", { d: "M0,0 L10,5 L0,10 z", class: "ix-arrowhead" }));
  defs.appendChild(marker);
  svg.appendChild(defs);
  lay.lines.forEach((l) => svg.appendChild(svgEl("path", { d: l.d, fill: "none", class: "ix-edge", "marker-end": `url(#${id})` })));
  lay.boxes.forEach((b) => {
    svg.appendChild(svgEl("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 4, class: "ix-box" }));
    svg.appendChild(boxText(b));
  });
  lay.lines.forEach((l) => {
    if (l.label) svg.appendChild(svgEl("text", { x: l.lx, y: l.ly + 4, "text-anchor": "middle", class: "ix-edge-label" }, l.label));
  });
  return svg;
}

// ---- Detail pane: one node -----------------------------------------------------------------------------
function listBlock(title, items, cls = "") {
  if (!items || !items.length) return null;
  const sec = el("div", { class: `lx-block ${cls}` });
  sec.appendChild(el("h3", null, title));
  const ul = el("ul");
  items.forEach((i) => ul.appendChild(el("li", null, i)));
  sec.appendChild(ul);
  return sec;
}

function epistemic(p) {
  if (!p) return null;
  const sec = el("div", { class: "lx-block" });
  sec.appendChild(el("h3", null, LEARN.epistemicTitle));
  sec.appendChild(el("p", null, p.supports_partial_completeness ? LEARN.partialYes : LEARN.partialNo));
  // Compact two-row header: tags on the first row, the norm spectrum on the second.
  const grid = el("dl", { class: "lx-epi-grid" });
  if (p.epistemic_tags && p.epistemic_tags.length) {
    grid.appendChild(el("dt", null, LEARN.tagsTitle));
    const dd = el("dd", { class: "tag-row" });
    p.epistemic_tags.forEach((t) => dd.appendChild(el("span", { class: "tag tag-blue" }, humanize(t))));
    grid.appendChild(dd);
  }
  if (p.norm_spectrum && p.norm_spectrum.length) {
    grid.appendChild(el("dt", null, LEARN.spectrumTitle));
    const dd = el("dd");
    const ol = el("ol", { class: "lx-spectrum", "aria-label": LEARN.spectrumTitle });
    LEARN.spectrum.forEach((level, i) => {
      const on = p.norm_spectrum.includes(level);
      const li = el("li", { class: `lx-spec lx-spec-${i}${on ? " lx-spec-on" : ""}` });
      li.appendChild(el("span", { class: "lx-spec-mark", "aria-hidden": "true" }, on ? "●" : "○"));
      li.appendChild(el("span", null, humanize(level)));
      if (!on) li.appendChild(el("span", { class: "visually-hidden" }, ` (${LEARN.notCovered})`));
      ol.appendChild(li);
    });
    dd.appendChild(ol);
    grid.appendChild(dd);
  }
  if (grid.childNodes.length) sec.appendChild(grid);
  if (p.variance_notes) sec.appendChild(el("p", { class: "hint" }, p.variance_notes));
  return sec;
}

// Common questions: each question bold, its answer below; one card per question.
function faqBlock(items) {
  if (!Array.isArray(items) || !items.length) return null;
  const sec = el("div", { class: "lx-block lx-faq" });
  sec.appendChild(el("h3", null, LEARN.faq));
  items.forEach((qa) => {
    const card = el("div", { class: "lx-faq-item" });
    card.appendChild(el("p", { class: "lx-faq-q" }, qa.q));
    card.appendChild(el("p", null, qa.a));
    sec.appendChild(card);
  });
  return sec;
}

// Failure modes as cards: number and name on top, then "how you'll notice" and "what to do" side by side.
function antiPatterns(items) {
  if (!Array.isArray(items) || !items.length) return null;
  const sec = el("div", { class: "lx-block lx-anti" });
  sec.appendChild(el("h3", null, LEARN.antiPatterns));
  const ol = el("ol", { class: "lx-anti-list" });
  items.forEach((a, i) => {
    const li = el("li", { class: "lx-anti-card" });
    const head = el("p", { class: "lx-anti-name" });
    head.appendChild(el("span", { class: "lx-anti-num", "aria-hidden": "true" }, String(i + 1)));
    head.appendChild(document.createTextNode(a.name));
    li.appendChild(head);
    const row = el("div", { class: "lx-anti-row" });
    [["lx-anti-symptom", LEARN.symptom, a.symptom], ["lx-anti-fix", LEARN.fix, a.fix]].forEach(([cls, label, text]) => {
      if (!text) return;
      const box = el("div", { class: cls });
      box.appendChild(el("p", { class: "lx-anti-label" }, label));
      box.appendChild(el("p", null, text));
      row.appendChild(box);
    });
    li.appendChild(row);
    ol.appendChild(li);
  });
  sec.appendChild(ol);
  return sec;
}

// Owner and change history: background detail, so it starts collapsed at the bottom of the page.
function governance(g) {
  if (!g) return null;
  const sec = el("details", { class: "lx-block lx-gov" });
  sec.appendChild(el("summary", null, LEARN.governanceTitle));
  const dl = el("dl", { class: "lx-dl" });
  [["owner_role", LEARN.owner], ["version", LEARN.version], ["last_changed", LEARN.changed], ["change_summary", LEARN.summary]].forEach(([k, label]) => {
    if (!g[k]) return;
    dl.appendChild(el("dt", null, label));
    dl.appendChild(el("dd", null, g[k]));
  });
  sec.appendChild(dl);
  if (Array.isArray(g.history) && g.history.length) sec.appendChild(el("p", { class: "hint" }, `${LEARN.history}: ${g.history.map((h) => h.version || h.last_changed || "").filter(Boolean).join(", ")}`));
  return sec;
}

function detail(graph, node, ctx) {
  // Every topic page uses the same sections, in the topic's group colour: header, a lead box for the
  // definition, analogy and key terms side by side, diagrams, a three-row worked example, then the rest.
  const doc = learning(graph);
  const grp = topGroups(doc).get(node.id) ?? 0;
  const art = el("article", { class: `lx-detail lx-grp-${grp}`, "aria-labelledby": "lx-node-h" });
  const head = el("header", { class: "lx-head" });
  const menu = doc.menus.find((m) => m.id === node.menu_id);
  if (menu) {
    const eb = el("p", { class: "ix-eyebrow lx-eyebrow" });
    eb.appendChild(el("span", { class: "lx-legend-swatch", "aria-hidden": "true" }));
    eb.appendChild(document.createTextNode(menu.label));
    head.appendChild(eb);
  }
  head.appendChild(el("h2", { id: "lx-node-h" }, node.title));
  head.appendChild(el("p", { class: "ix-short" }, node.question));
  if (node.maturity) head.appendChild(el("span", { class: "tag tag-gray" }, humanize(node.maturity)));
  art.appendChild(head);

  const lead = el("div", { class: "lx-block lx-lead" });
  lead.appendChild(el("h3", null, LEARN.definition));
  lead.appendChild(el("p", null, node.definition));
  art.appendChild(lead);

  const side = el("div", { class: "lx-side" });
  if (node.analogy) {
    const an = el("div", { class: "lx-block lx-panel" });
    an.appendChild(el("h3", null, LEARN.analogy));
    an.appendChild(el("p", { class: "lx-analogy" }, node.analogy));
    side.appendChild(an);
  }
  if (node.key_terms && node.key_terms.length) {
    const kt = el("div", { class: "lx-block lx-panel" });
    kt.appendChild(el("h3", null, LEARN.keyTerms));
    const row = el("div", { class: "tag-row" });
    node.key_terms.forEach((k) => row.appendChild(el("span", { class: "tag tag-gray" }, k)));
    kt.appendChild(row);
    side.appendChild(kt);
  }
  if (side.childNodes.length) art.appendChild(side);

  (node.media || []).forEach((m) => { const f = mediaFigure(m); if (f) art.appendChild(f); });

  const we = node.worked_example;
  if (we) {
    const ex = el("div", { class: "lx-block lx-example" });
    ex.appendChild(el("h3", null, LEARN.example));
    const rows = el("div", { class: "lx-ex-rows" });
    [["lx-ex-case", LEARN.exampleCase, we.scenario], ["lx-ex-take", LEARN.takeaway, we.takeaway], ["lx-ex-miss", LEARN.counterexample, we.counterexample]].forEach(([cls, label, text]) => {
      if (!text) return;
      const r = el("div", { class: cls });
      r.appendChild(el("p", { class: "lx-anti-label" }, label));
      r.appendChild(el("p", null, text));
      rows.appendChild(r);
    });
    ex.appendChild(rows);
    art.appendChild(ex);
  }

  const lc = node.llm_contract;
  if (lc) {
    const grid = el("div", { class: "lx-two" });
    [listBlock(LEARN.prevents, lc.prevents, "lx-good"), listBlock(LEARN.stillFails, lc.still_fails_on, "lx-warn")].forEach((b) => b && grid.appendChild(b));
    art.appendChild(grid);
  }
  [faqBlock(node.faq), antiPatterns(node.anti_patterns), listBlock(LEARN.pitfalls, node.pitfalls, "lx-warn"), epistemic(node.epistemic_profile), governance(node.governance)]
    .forEach((b) => b && art.appendChild(b));

  // The area proof node carries this report's own evidence: the worked example and how it was built.
  if (node.menu_id === AREA_PROOF_MENU) {
    const t = introText(graph);
    const proof = exampleBlock(t, graph, ctx.openInGraph, { numbered: false });
    art.appendChild(proof || el("p", { class: "hint" }, LEARN.noExample));
    art.appendChild(howBlock(t, (graph.summary && graph.summary.counts) || {}, { numbered: false }));
  }
  return art;
}

// Reading list and glossary stay one click away, under the active node.
function furtherReading(graph) {
  const t = introText(graph);
  const det = el("details", { class: "lx-further" });
  det.appendChild(el("summary", null, LEARN.further));
  const ul = el("ul", { class: "ix-links" });
  t.learnMore.forEach((l) => {
    const href = safeHref(l.href);
    if (!href) return;
    const li = el("li");
    const a = el("a", { href, target: "_blank", rel: "noopener noreferrer" }, l.title);
    a.appendChild(el("span", { class: "visually-hidden" }, " (opens in a new tab)"));
    li.append(a, el("span", { class: "ix-link-publisher" }, l.publisher));
    ul.appendChild(li);
  });
  det.appendChild(ul);
  const dl = el("dl", { class: "ix-glossary" });
  t.glossary.forEach(([term, def]) => { dl.appendChild(el("dt", null, term)); dl.appendChild(el("dd", null, def)); });
  det.appendChild(dl);
  return det;
}

// Landing strip: what this is, how to read it, and one entry card per sub-menu.
function landing(doc, select, graph) {
  // Shown in full on first arrival; once the reader picks a topic it folds to a one-line "About this guide" bar.
  const sec = el("section", { class: "lx-landing", "aria-labelledby": "lx-landing-h" });
  const bar = el("button", { type: "button", class: "lx-menu-toggle lx-landing-toggle", "aria-expanded": "true", "aria-controls": "lx-landing-body" });
  bar.appendChild(el("span", { class: "lx-caret", "aria-hidden": "true" }));
  bar.appendChild(el("span", { id: "lx-landing-h" }, LEARN.about));
  sec.appendChild(bar);
  const outer = sec;
  const body = el("div", { id: "lx-landing-body" });
  const setOpen = (open) => { bar.setAttribute("aria-expanded", String(open)); body.hidden = !open; outer.classList.toggle("lx-landing-closed", !open); };
  bar.addEventListener("click", () => setOpen(bar.getAttribute("aria-expanded") !== "true"));
  outer.collapse = () => setOpen(false);
  outer.appendChild(body);
  {
  const sec = body;
  // The defining sentence names the key term in its group colour; selecting it opens that topic.
  const groupOf = topGroups(doc);
  const lead = el("p", { class: "lx-landing-lead" });
  lead.appendChild(document.createTextNode(LEARN.landingPurposeLead));
  const termNode = doc.nodes.find((n) => n.id === "ontology");
  if (termNode) {
    const term = el("button", { type: "button", class: `btn-link lx-term lx-grp-${groupOf.get(termNode.id) ?? 0}` }, LEARN.landingTerm);
    term.addEventListener("click", () => select(termNode.id, { focusMain: true }));
    lead.appendChild(term);
  } else {
    lead.appendChild(document.createTextNode(LEARN.landingTerm));
  }
  lead.appendChild(document.createTextNode(LEARN.landingPurpose));
  sec.appendChild(lead);
  const an = analogyBlock(graph);
  if (an) sec.appendChild(an);
  const ol = el("ol", { class: "lx-steps" });
  LEARN.landingSteps.forEach((t) => ol.appendChild(el("li", null, t)));
  sec.appendChild(ol);
  sec.appendChild(el("p", { class: "ix-kicker" }, LEARN.landingCards));
  const cards = el("div", { class: "lx-cards" });
  const parents = new Set(doc.menus.map((m) => m.parent_id).filter(Boolean));
  [...doc.menus].filter((m) => !parents.has(m.id)).sort((a, b) => (a.order || 0) - (b.order || 0)).forEach((m) => {
    const first = doc.nodes.find((n) => n.menu_id === m.id);
    if (!first) return;
    const b = el("button", { type: "button", class: `lx-card lx-grp-${groupOf.get(first.id) ?? 0}` });
    b.appendChild(el("strong", null, first.title));
    b.appendChild(el("span", null, m.label));
    b.addEventListener("click", () => select(first.id, { focusMain: true }));
    cards.appendChild(b);
  });
  sec.appendChild(cards);
  }
  return outer;
}

export function renderLearn(graph, ctx) {
  const root = document.getElementById("view-learn");
  root.textContent = "";
  const doc = learning(graph);
  if (!doc.nodes.length) { root.appendChild(el("p", { class: "hint" }, LEARN.empty)); return; }
  if (!state.learnNode || !doc.nodes.some((n) => n.id === state.learnNode)) state.learnNode = firstNodeId(doc);

  const layout = el("div", { class: "lx-layout" });
  const main = el("div", { class: "lx-main" });
  let intro = null;
  const select = (id, { focusMain = false } = {}) => {
    state.learnNode = id;
    main.textContent = "";
    const node = doc.nodes.find((n) => n.id === id);
    main.appendChild(detail(graph, node, ctx));
    main.appendChild(furtherReading(graph));
    // Accordion: make sure the open topic's groups are expanded (others keep whatever the reader chose).
    root.querySelectorAll(".lx-node-btn[data-learn-node]").forEach((b) => {
      if (b.getAttribute("data-learn-node") !== id) return;
      for (let ul = b.closest(".lx-menu-items"); ul; ul = ul.parentElement.closest(".lx-menu-items")) {
        ul.hidden = false;
        const t = root.querySelector(`[aria-controls="${ul.id}"]`);
        if (t) t.setAttribute("aria-expanded", "true");
      }
    });
    root.querySelectorAll("[data-learn-node]").forEach((b) => {
      const on = b.getAttribute("data-learn-node") === id;
      if (b.tagName === "BUTTON") b.setAttribute("aria-current", on ? "true" : "false");
      else b.classList.toggle("lx-map-active", on);
    });
    root.querySelectorAll(".lx-map-edge, .lx-map-label").forEach((g) => g.classList.toggle(g.classList.contains("lx-map-label") ? "lx-map-label-active" : "lx-map-edge-active", g.dataset.source === id || g.dataset.target === id));
    if (state.tab === "learn") writeHash();
    if (focusMain) announce(`${LEARN.showing} ${node.title}`);
    // A topic picked from the rail, a card or the link list scrolls into view; a map click stays on the map.
    if (rendered && intro) intro.collapse();
    if (rendered && focusMain) {
      const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      main.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    }
  };
  intro = landing(doc, select, graph);
  root.appendChild(intro);
  if (/[#&]node=/.test(location.hash)) intro.collapse(); // arrived on a specific topic: skip the intro
  layout.appendChild(rail(doc, select));
  const right = el("div", { class: "lx-right" });
  right.appendChild(metaMap(doc, select));
  right.appendChild(main);
  layout.appendChild(right);
  root.appendChild(layout);
  let rendered = false;
  select(state.learnNode);
  rendered = true;
  root.selectLearnNode = select;
}
