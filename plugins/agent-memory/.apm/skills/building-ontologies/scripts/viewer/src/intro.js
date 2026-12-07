import { FAMILY_STYLE, humanize } from "./config.js";
import { el, plural, tag, safeHref } from "./util.js";
import { familyOf, shapePath, token } from "./palette.js";
import { inspectNode } from "./inspector.js";
import { INTRO, LEARN_MORE } from "./intro_text.js";

// First-page introduction: what an ontology is, why it matters, how this report was built, a real example,
// and where to learn more. All numbers and the example come precomputed from the exporter
// (`summary.counts`, `overview.example`); this module only draws them.

const SVG_NS = "http://www.w3.org/2000/svg";
const HIDE_KEY = "ontology-report-intro";

export function svgEl(tag, attrs = {}, text = null) {
  const node = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([k, v]) => { if (v !== null && v !== undefined) node.setAttribute(k, String(v)); });
  if (text !== null && text !== undefined) node.textContent = String(text);
  return node;
}

// Area overrides from `viewer.intro` in ontology-area.yaml, merged over the defaults.
export function introText(graph) {
  const custom = (graph.viewer && graph.viewer.intro) || {};
  return { ...INTRO, ...custom, learnMore: custom.learn_more || LEARN_MORE };
}

const isHidden = () => { try { return localStorage.getItem(HIDE_KEY) === "hidden"; } catch { return false; } };
const setHidden = (v) => { try { localStorage.setItem(HIDE_KEY, v ? "hidden" : "shown"); } catch { /* file:// in some browsers */ } };

function arrowMarker(svg, id, cls) {
  const defs = svgEl("defs");
  const m = svgEl("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 8, markerHeight: 8, orient: "auto-start-reverse" });
  m.appendChild(svgEl("path", { d: "M0,0 L10,5 L0,10 z", class: cls }));
  defs.appendChild(m);
  svg.appendChild(defs);
}

function edgeLabel(svg, x, y, text, cls = "ix-edge-label") {
  svg.appendChild(svgEl("text", { x, y, "text-anchor": "middle", class: cls }, text));
}

// 1. What: a tiny, domain-neutral library ontology everyone already understands.
function libraryFigure(t) {
  const svg = svgEl("svg", { viewBox: "0 0 620 250", class: "ix-svg", role: "img", "aria-labelledby": "ix-lib-title ix-lib-desc" });
  svg.appendChild(svgEl("title", { id: "ix-lib-title" }, "A tiny ontology for a library"));
  svg.appendChild(svgEl("desc", { id: "ix-lib-desc" }, "Four concepts: Member, Book, Author and Library branch. A member borrows a book. A book is written by an author. A book is held at a library branch."));
  arrowMarker(svg, "ix-arrow-lib", "ix-arrowhead");
  const box = (x, y, label, primary) => {
    svg.appendChild(svgEl("rect", { x, y, width: 150, height: 46, rx: 4, class: primary ? "ix-box ix-box-primary" : "ix-box" }));
    svg.appendChild(svgEl("text", { x: x + 75, y: y + 29, "text-anchor": "middle", class: primary ? "ix-box-text ix-box-text-invert" : "ix-box-text" }, label));
  };
  const line = (x1, y1, x2, y2) => svg.appendChild(svgEl("line", { x1, y1, x2, y2, class: "ix-edge", "marker-end": "url(#ix-arrow-lib)" }));
  line(170, 113, 232, 113); edgeLabel(svg, 201, 102, "borrows");
  line(385, 100, 452, 52); svg.appendChild(svgEl("text", { x: 410, y: 70, "text-anchor": "end", class: "ix-edge-label" }, "written by"));
  line(385, 126, 452, 176); svg.appendChild(svgEl("text", { x: 404, y: 164, "text-anchor": "end", class: "ix-edge-label" }, "held at"));
  box(18, 90, "Member", false);
  box(234, 90, "Book", true);
  box(454, 18, "Author", false);
  box(454, 164, "Library branch", false);
  // The dictionary part: one agreed definition per concept.
  svg.appendChild(svgEl("rect", { x: 18, y: 176, width: 400, height: 56, rx: 4, class: "ix-definition" }));
  svg.appendChild(svgEl("text", { x: 32, y: 200, class: "ix-definition-term" }, "Book"));
  svg.appendChild(svgEl("text", { x: 32, y: 220, class: "ix-definition-text" }, "A published work with a title and one or more authors."));
  svg.appendChild(svgEl("line", { x1: 280, y1: 176, x2: 300, y2: 138, class: "ix-leader" }));
  return svg;
}

function triple(t) {
  const row = el("div", { class: "ix-triple", role: "group", "aria-label": "A claim has three parts" });
  t.tripleLabels.forEach((label, i) => {
    const part = el("div", { class: `ix-triple-part ix-triple-${i}` });
    part.appendChild(el("span", { class: "ix-triple-label" }, label));
    part.appendChild(el("span", { class: "ix-triple-value" }, t.tripleExample[i]));
    row.appendChild(part);
  });
  return row;
}

function whatBlock(t) {
  const sec = el("section", { class: "ix-block", id: "ix-what", "aria-labelledby": "ix-what-h" });
  sec.appendChild(el("h3", { id: "ix-what-h" }, `1. ${t.whatTitle}`));
  const split = el("div", { class: "ix-split" });
  const copy = el("div", { class: "ix-copy" });
  copy.appendChild(el("p", { class: "ix-short" }, t.whatShort));
  t.whatBody.forEach((p) => copy.appendChild(el("p", null, p)));
  copy.appendChild(triple(t));
  split.appendChild(copy);
  const fig = el("figure", { class: "ix-figure" });
  fig.appendChild(libraryFigure(t));
  fig.appendChild(el("figcaption", { class: "hint" }, t.whatFigure));
  split.appendChild(fig);
  sec.appendChild(split);
  return sec;
}

// 2. Why: four benefits, each with a simple line icon.
const ICONS = {
  vocabulary: [["rect", { x: 3, y: 5, width: 17, height: 12, rx: 2 }], ["rect", { x: 12, y: 13, width: 17, height: 12, rx: 2 }], ["line", { x1: 7, y1: 10, x2: 16, y2: 10 }], ["line", { x1: 16, y1: 19, x2: 25, y2: 19 }]],
  trace: [["path", { d: "M8 3h11l6 6v20H8z" }], ["line", { x1: 12, y1: 14, x2: 21, y2: 14 }], ["line", { x1: 12, y1: 19, x2: 21, y2: 19 }], ["path", { d: "M12 24h5" }]],
  conflict: [["path", { d: "M16 4 L29 27 H3 Z" }], ["line", { x1: 16, y1: 12, x2: 16, y2: 19 }], ["circle", { cx: 16, cy: 23, r: 1.2 }]],
  reuse: [["path", { d: "M26 12a10 10 0 0 0-18-3" }], ["path", { d: "M6 20a10 10 0 0 0 18 3" }], ["path", { d: "M8 4v5h5" }], ["path", { d: "M24 28v-5h-5" }]],
};

function icon(name) {
  const svg = svgEl("svg", { viewBox: "0 0 32 32", width: 32, height: 32, class: "ix-icon", "aria-hidden": "true" });
  (ICONS[name] || []).forEach(([tagName, attrs]) => svg.appendChild(svgEl(tagName, attrs)));
  return svg;
}

function whyBlock(t) {
  const sec = el("section", { class: "ix-block", id: "ix-why", "aria-labelledby": "ix-why-h" });
  sec.appendChild(el("h3", { id: "ix-why-h" }, `2. ${t.whyTitle}`));
  sec.appendChild(el("p", { class: "ix-lead-sm" }, t.whyLead));
  const grid = el("ul", { class: "ix-why-grid" });
  t.why.forEach((w) => {
    const li = el("li", { class: "card ix-why-card" });
    li.appendChild(icon(w.icon));
    li.appendChild(el("h4", null, w.title));
    li.appendChild(el("p", null, w.text));
    grid.appendChild(li);
  });
  sec.appendChild(grid);
  return sec;
}

// 3. How: five steps with this report's own numbers.
function howBlock(t, counts) {
  const sec = el("section", { class: "ix-block", id: "ix-how", "aria-labelledby": "ix-how-h" });
  sec.appendChild(el("h3", { id: "ix-how-h" }, `3. ${t.howTitle}`));
  sec.appendChild(el("p", { class: "ix-lead-sm" }, t.howLead));
  const list = el("ol", { class: "ix-steps" });
  t.how.forEach((step, i) => {
    const li = el("li", { class: "ix-step" });
    li.appendChild(el("span", { class: "ix-step-num", "aria-hidden": "true" }, String(i + 1)));
    li.appendChild(el("h4", null, step.title));
    const n = Number(counts[step.count] || 0);
    li.appendChild(el("p", { class: "ix-step-count" }, n.toLocaleString("en-CA")));
    li.appendChild(el("p", { class: "ix-step-unit" }, n === 1 ? step.unit[0] : step.unit[1]));
    li.appendChild(el("p", { class: "ix-step-text" }, step.text));
    list.appendChild(li);
  });
  sec.appendChild(list);
  return sec;
}

// 4. Example: the exporter's chosen concept, its neighbours as a small picture, and three claims as sentences.
function radialFigure(ex) {
  const W = 760; const H = 380; const cx = W / 2; const cy = 186; const RX = 250; const RY = 140;
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "ix-svg", role: "img", "aria-labelledby": "ix-ex-title ix-ex-desc" });
  svg.appendChild(svgEl("title", { id: "ix-ex-title" }, `${ex.name} and the concepts it links to`));
  svg.appendChild(svgEl("desc", { id: "ix-ex-desc" }, ex.neighbours.map((n) => (n.direction === "out" ? `${ex.name} ${humanize(n.relationship).toLowerCase()} ${n.name}` : `${n.name} ${humanize(n.relationship).toLowerCase()} ${ex.name}`)).join(". ")));
  arrowMarker(svg, "ix-arrow-ex", "ix-arrowhead");
  const shape = (x, y, type, area) => {
    const st = FAMILY_STYLE[familyOf(type)];
    const g = svgEl("g", { transform: `translate(${x},${y})`, class: "ix-node" });
    g.appendChild(svgEl("path", { d: shapePath(st.shape, area), fill: token(st.fill), stroke: token(st.stroke === "--theme-gray-white" ? "--theme-gray-110" : st.stroke), "stroke-width": 1.5 }));
    svg.appendChild(g);
  };
  const pts = ex.neighbours.map((nb, i, all) => {
    const a = (-Math.PI / 2) + ((i + 0.5) * 2 * Math.PI) / all.length;
    return { nb, x: cx + Math.cos(a) * RX, y: cy + Math.sin(a) * RY };
  });
  const trim = (fx, fy, tx, ty, r1, r2) => {
    const d = Math.hypot(tx - fx, ty - fy) || 1;
    return [fx + ((tx - fx) * r1) / d, fy + ((ty - fy) * r1) / d, tx - ((tx - fx) * r2) / d, ty - ((ty - fy) * r2) / d];
  };
  // Lines first, so the labels and shapes sit on top of them.
  pts.forEach(({ nb, x, y }) => {
    const out = nb.direction === "out";
    const [x1, y1, x2, y2] = out ? trim(cx, cy, x, y, 42, 16) : trim(x, y, cx, cy, 16, 42);
    svg.appendChild(svgEl("line", { x1, y1, x2, y2, class: nb.disputed ? "ix-edge ix-edge-disputed" : "ix-edge", "marker-end": "url(#ix-arrow-ex)" }));
  });
  pts.forEach(({ nb, x, y }) => {
    const t = y > cy + 20 ? 0.76 : 0.6; // below the centre, keep labels clear of the name pill
    edgeLabel(svg, cx + (x - cx) * t, cy + (y - cy) * t - 6, humanize(nb.relationship).toLowerCase());
    shape(x, y, nb.type, 360);
    const name = nb.name.length > 26 ? `${nb.name.slice(0, 25)}…` : nb.name;
    svg.appendChild(svgEl("text", { x, y: y < cy - 20 ? y - 18 : y + 30, "text-anchor": "middle", class: "ix-node-label" }, name));
  });
  shape(cx, cy, ex.type, 4400);
  const w = Math.min(W - 40, 20 + ex.name.length * 9.5);
  svg.appendChild(svgEl("rect", { x: cx - w / 2, y: cy + 44, width: w, height: 28, rx: 4, class: "ix-center-pill" }));
  svg.appendChild(svgEl("text", { x: cx, y: cy + 63, "text-anchor": "middle", class: "ix-node-label ix-node-label-center" }, ex.name));
  return svg;
}

function sentenceItem(s) {
  const li = el("li", { class: "ix-sentence" });
  const line = el("p", { class: "ix-sentence-line" });
  line.appendChild(el("strong", null, s.subject));
  line.appendChild(el("span", { class: "ix-rel" }, humanize(s.relationship).toLowerCase()));
  line.appendChild(el("strong", null, s.object));
  li.appendChild(line);
  li.appendChild(el("blockquote", { class: "ix-quote" }, `"${s.excerpt}"`));
  const meta = el("p", { class: "ix-sentence-meta" });
  meta.appendChild(el("span", null, `${INTRO.exampleSource}: ${s.source_title}`));
  meta.appendChild(tag(s.disputed ? "disputed" : s.review_state));
  const b = el("button", { class: "btn-link", type: "button" }, "View this claim");
  b.addEventListener("click", () => inspectNode(s.assertion_id, true));
  meta.appendChild(b);
  li.appendChild(meta);
  return li;
}

function exampleBlock(t, graph, openInGraph) {
  const ex = graph.overview && graph.overview.example;
  if (!ex) return null;
  const sec = el("section", { class: "ix-block", id: "ix-example", "aria-labelledby": "ix-example-h" });
  sec.appendChild(el("h3", { id: "ix-example-h" }, `4. ${t.exampleTitle}: ${ex.name}`));
  sec.appendChild(el("p", { class: "ix-lead-sm" }, t.exampleLead));
  const split = el("div", { class: "ix-split ix-split-example" });
  const dict = el("div", { class: "card ix-dict" });
  dict.appendChild(el("p", { class: "ix-kicker" }, t.exampleDictionary));
  dict.appendChild(el("h4", null, ex.name));
  dict.appendChild(el("span", { class: "tag tag-gray" }, FAMILY_STYLE[familyOf(ex.type)].label));
  if (ex.description) dict.appendChild(el("p", null, ex.description));
  if (ex.aliases && ex.aliases.length) dict.appendChild(el("p", { class: "hint" }, `${t.exampleAlso}: ${ex.aliases.join(", ")}`));
  dict.appendChild(el("p", { class: "hint" }, `Linked to ${plural(ex.degree, "other concept")} in this report.`));
  const acts = el("div", { class: "actions" });
  const inspect = el("button", { class: "btn btn-outline btn-sm", type: "button" }, t.exampleInspect);
  inspect.addEventListener("click", () => inspectNode(ex.concept_id, true));
  const graphBtn = el("button", { class: "btn btn-outline btn-sm", type: "button" }, t.exampleGraph);
  graphBtn.addEventListener("click", () => openInGraph(ex.concept_id));
  acts.append(inspect, graphBtn);
  dict.appendChild(acts);
  split.appendChild(dict);
  const fig = el("figure", { class: "ix-figure" });
  fig.appendChild(el("p", { class: "ix-kicker" }, t.exampleMap));
  fig.appendChild(radialFigure(ex));
  fig.appendChild(el("figcaption", { class: "hint" }, t.exampleFigure));
  split.appendChild(fig);
  sec.appendChild(split);
  if (ex.sentences && ex.sentences.length) {
    sec.appendChild(el("h4", null, t.exampleSentences));
    const list = el("ul", { class: "ix-sentences" });
    ex.sentences.forEach((s) => list.appendChild(sentenceItem(s)));
    sec.appendChild(list);
  }
  return sec;
}

// 5. Learn more: external reading plus a glossary of the words this report uses.
function learnBlock(t) {
  const sec = el("section", { class: "ix-block", id: "ix-learn", "aria-labelledby": "ix-learn-h" });
  sec.appendChild(el("h3", { id: "ix-learn-h" }, `5. ${t.learnTitle}`));
  const split = el("div", { class: "ix-split" });
  const links = el("div");
  links.appendChild(el("p", { class: "hint" }, t.learnLead));
  const ul = el("ul", { class: "ix-links" });
  t.learnMore.forEach((l) => {
    const href = safeHref(l.href);
    if (!href) return;
    const li = el("li");
    const a = el("a", { href, target: "_blank", rel: "noopener noreferrer" }, l.title);
    a.appendChild(el("span", { class: "visually-hidden" }, " (opens in a new tab)"));
    li.appendChild(a);
    li.appendChild(el("span", { class: "ix-link-publisher" }, l.publisher));
    li.appendChild(el("p", { class: "hint" }, l.note));
    ul.appendChild(li);
  });
  links.appendChild(ul);
  split.appendChild(links);
  const gl = el("div", { class: "card ix-glossary" });
  gl.appendChild(el("h4", null, t.glossaryTitle));
  const dl = el("dl");
  t.glossary.forEach(([term, def]) => { dl.appendChild(el("dt", null, term)); dl.appendChild(el("dd", null, def)); });
  gl.appendChild(dl);
  split.appendChild(gl);
  sec.appendChild(split);
  return sec;
}

// The whole introduction. `openInGraph(conceptId)` is supplied by overview.js so this module stays free of tab logic.
export function primerSection(graph, { openInGraph }) {
  const t = introText(graph);
  const counts = (graph.summary && graph.summary.counts) || {};
  const sec = el("section", { class: "ix-primer", id: "ix-primer", "aria-labelledby": "ix-primer-h" });
  const head = el("div", { class: "ix-primer-head" });
  const titles = el("div");
  titles.appendChild(el("h2", { id: "ix-primer-h" }, t.primerTitle));
  titles.appendChild(el("p", { class: "ix-lead-sm" }, t.primerLead));
  head.appendChild(titles);
  const toggle = el("button", { class: "btn btn-outline btn-sm", type: "button", "aria-controls": "ix-primer-body", "data-focus-key": "intro-toggle" });
  head.appendChild(toggle);
  sec.appendChild(head);

  const body = el("div", { id: "ix-primer-body" });
  const nav = el("nav", { class: "ix-stepnav", "aria-label": "Introduction sections" });
  ["ix-what", "ix-why", "ix-how", "ix-example", "ix-learn"].forEach((id, i) => {
    const b = el("button", { class: "ix-stepnav-btn", type: "button" });
    b.appendChild(el("span", { class: "ix-stepnav-num", "aria-hidden": "true" }, String(i + 1)));
    b.appendChild(document.createTextNode(t.steps[i]));
    b.addEventListener("click", () => {
      const target = document.getElementById(id);
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      const h = target.querySelector("h3");
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
    });
    nav.appendChild(b);
  });
  body.appendChild(nav);
  body.appendChild(whatBlock(t));
  body.appendChild(whyBlock(t));
  body.appendChild(howBlock(t, counts));
  const ex = exampleBlock(t, graph, openInGraph);
  if (ex) body.appendChild(ex);
  body.appendChild(learnBlock(t));
  sec.appendChild(body);

  const apply = (hidden) => {
    body.hidden = hidden;
    toggle.textContent = hidden ? t.show : t.hide;
    toggle.setAttribute("aria-expanded", hidden ? "false" : "true");
    sec.classList.toggle("ix-primer-collapsed", hidden);
  };
  toggle.addEventListener("click", () => { const h = !body.hidden; setHidden(h); apply(h); });
  apply(isHidden());
  sec.showIntro = () => { setHidden(false); apply(false); };
  return sec;
}
