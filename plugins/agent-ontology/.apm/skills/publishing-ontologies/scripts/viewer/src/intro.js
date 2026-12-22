import { FAMILY_STYLE, humanize } from "./config.js";
import { el, plural, tag } from "./util.js";
import { familyOf, shapePath, token } from "./palette.js";
import { inspectNode } from "./inspector.js";
import { INTRO, LEARN_MORE } from "./intro_text.js";

// Pieces of the area proof shown in the "Learn ontologies" view (learn.js): how this report was built and a
// real example from it. All numbers and the example come precomputed from the exporter
// (`summary.counts`, `overview.example`); this module only draws them.

const SVG_NS = "http://www.w3.org/2000/svg";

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

// 3. How: five steps with this report's own numbers.
export function howBlock(t, counts, { numbered = true } = {}) {
  const sec = el("section", { class: "ix-block", id: "ix-how", "aria-labelledby": "ix-how-h" });
  sec.appendChild(el("h3", { id: "ix-how-h" }, numbered ? `3. ${t.howTitle}` : t.howTitle));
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

export function exampleBlock(t, graph, openInGraph, { numbered = true } = {}) {
  const ex = graph.overview && graph.overview.example;
  if (!ex) return null;
  const sec = el("section", { class: "ix-block", id: "ix-example", "aria-labelledby": "ix-example-h" });
  sec.appendChild(el("h3", { id: "ix-example-h" }, `${numbered ? "4. " : ""}${t.exampleTitle}: ${ex.name}`));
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
