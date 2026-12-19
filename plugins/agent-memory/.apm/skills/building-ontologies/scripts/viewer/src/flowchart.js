// Offline renderer for a small subset of Mermaid flowcharts (`flowchart LR|TD`, `A[label] -->|rel| B[label]`).
// No DOM and no network: `layoutFlowchart` returns boxes (with wrapped label lines) and links (with an SVG path
// and a collision-free label position); `flowchartSvgMarkup` turns them into SVG text.
// build.mjs uses it to pre-render bundled diagrams into the page; learn.js uses the same layout at view time
// for diagrams an area adds, and for the clickable meta-ontology map.

const LINE_H = 16;
const BOX_PAD_Y = 12;
const COL_GAP = 175; // LR: room for a link label on the last straight run of an elbow
const COL_GAP_TD = 64; // TD: labels sit beside the vertical run, so rows can sit closer
const ROW_GAP = 24;
const PAD = 16;
const CHAR_W = 7.2;
const WRAP = 22; // characters per label line
const MAX_LINES = 3;
const LABEL_CHAR_W = 6.6;
const LABEL_H = 16;

const clean = (s) => String(s).trim().replace(/^"(.*)"$/, "$1");

// Parse the subset. Unknown lines are ignored, so a richer Mermaid source degrades to what it can draw.
export function parseFlowchart(text) {
  const lines = String(text || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  let dir = "LR";
  const nodes = new Map();
  const edges = [];
  const ref = (token) => {
    const m = /^([A-Za-z0-9_-]+)\s*(?:\[(.*)\])?$/.exec(token.trim());
    if (!m) return null;
    const id = m[1];
    if (!nodes.has(id)) nodes.set(id, { id, label: id });
    if (m[2] !== undefined) nodes.get(id).label = clean(m[2]);
    return id;
  };
  lines.forEach((line, i) => {
    const head = /^(?:flowchart|graph)\s+(LR|RL|TD|TB|BT)\b/i.exec(line);
    if (i === 0 && head) { dir = /^(TD|TB|BT)$/i.test(head[1]) ? "TD" : "LR"; return; }
    const edge = /^(.+?)\s*-->\s*(?:\|([^|]*)\|\s*)?(.+)$/.exec(line);
    if (edge) {
      const a = ref(edge[1]);
      const b = ref(edge[3]);
      if (a && b) edges.push({ source: a, target: b, label: clean(edge[2] || "") });
      return;
    }
    ref(line);
  });
  return { dir, nodes: [...nodes.values()], edges };
}

// Break a label into at most MAX_LINES lines at word boundaries; nothing is cut unless it exceeds that.
export function wrapLabel(label, width = WRAP) {
  const words = String(label).split(/\s+/).filter(Boolean);
  const out = [];
  words.forEach((w) => {
    const last = out[out.length - 1];
    if (last !== undefined && `${last} ${w}`.length <= width) out[out.length - 1] = `${last} ${w}`;
    else out.push(w);
  });
  if (out.length > MAX_LINES) {
    const rest = out.splice(MAX_LINES - 1).join(" ");
    out.push(rest.length > width ? `${rest.slice(0, width - 1)}…` : rest);
  }
  return out.length ? out : [""];
}

const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

// Layered layout: each node sits one column after its deepest predecessor (cycles are cut).
// A left-to-right chain longer than MAX_LR_COLS would be shrunk to fit the column, so it is drawn top to
// bottom instead (autoFlip: false keeps the given direction, e.g. for the meta map).
const MAX_LR_COLS = 4;

export function layoutFlowchart({ dir: given = "LR", nodes, edges, autoFlip = true }) {
  let dir = given;
  const ids = nodes.map((n) => n.id);
  const layer = new Map(ids.map((id) => [id, 0]));
  for (let pass = 0; pass < ids.length; pass += 1) {
    let changed = false;
    edges.forEach((e) => {
      if (!layer.has(e.source) || !layer.has(e.target)) return;
      const want = layer.get(e.source) + 1;
      if (want > layer.get(e.target) && want < ids.length) { layer.set(e.target, want); changed = true; }
    });
    if (!changed) break;
  }
  // Pull nodes that only point outward next to their nearest target, so their links stay short.
  ids.forEach((id) => {
    if (edges.some((e) => e.target === id)) return;
    const targets = edges.filter((e) => e.source === id && layer.has(e.target)).map((e) => layer.get(e.target));
    if (targets.length) layer.set(id, Math.max(0, Math.min(...targets) - 1));
  });
  const used = [...new Set(layer.values())].sort((a, b) => a - b); // drop empty columns
  layer.forEach((l, id) => layer.set(id, used.indexOf(l)));
  const sized = new Map(nodes.map((n) => {
    const lines = wrapLabel(n.label);
    const w = Math.max(96, Math.ceil(24 + Math.max(...lines.map((l) => l.length)) * CHAR_W));
    return [n.id, { ...n, lines, w, h: BOX_PAD_Y * 2 + lines.length * LINE_H }];
  }));
  const cols = [];
  if (autoFlip && dir === "LR" && new Set(layer.values()).size > MAX_LR_COLS) dir = "TD";
  nodes.forEach((n) => { const l = layer.get(n.id); (cols[l] = cols[l] || []).push(sized.get(n.id)); });
  // Order each column by the mean row of its neighbours in earlier columns (two sweeps), to cut crossings.
  for (let sweep = 0; sweep < 2; sweep += 1) {
    for (let ci = 1; ci < cols.length; ci += 1) {
      const rowOf = new Map();
      cols.forEach((col) => col.forEach((n, ri) => rowOf.set(n.id, ri)));
      const score = (n) => {
        const rows = edges.filter((e) => e.target === n.id && layer.get(e.source) < ci).map((e) => rowOf.get(e.source))
          .concat(edges.filter((e) => e.source === n.id && layer.get(e.target) < ci).map((e) => rowOf.get(e.target)));
        return rows.length ? rows.reduce((a, b) => a + b, 0) / rows.length : rowOf.get(n.id);
      };
      cols[ci] = [...cols[ci]].sort((a, b) => score(a) - score(b));
    }
  }
  const colSize = cols.map((c) => (dir === "LR" ? Math.max(...c.map((n) => n.w)) : Math.max(...c.map((n) => n.h))));
  const boxes = new Map();
  let along = PAD;
  // LR: the gap must hold the longest link label on the run after the bend (the bend sits near the source).
  const lrGap = Math.max(COL_GAP, ...edges.map((e) => (e.label || "").length * LABEL_CHAR_W + 56));
  const extent = (col) => col.reduce((a, n) => a + (dir === "LR" ? n.h : n.w), 0) + ROW_GAP * (col.length - 1);
  const widest = Math.max(...cols.map(extent));
  cols.forEach((col, ci) => {
    let across = PAD + (widest - extent(col)) / 2; // centre each column, so a hub sits level with its fan-out
    col.forEach((n) => {
      const box = dir === "LR"
        ? { x: along + (colSize[ci] - n.w) / 2, y: across }
        : { x: across, y: along + (colSize[ci] - n.h) / 2 };
      boxes.set(n.id, { ...n, ...box });
      across += (dir === "LR" ? n.h : n.w) + ROW_GAP;
    });
    along += colSize[ci] + (dir === "LR" ? lrGap : COL_GAP_TD);
  });
  const clip = (box, from) => {
    const dx = from.x - (box.x + box.w / 2);
    const dy = from.y - (box.y + box.h / 2);
    const s = 1 / Math.max(Math.abs(dx) / (box.w / 2) || 0, Math.abs(dy) / (box.h / 2) || 0, 1e-6);
    return { x: box.x + box.w / 2 + dx * s, y: box.y + box.h / 2 + dy * s };
  };
  const links = edges.filter((e) => boxes.has(e.source) && boxes.has(e.target)).map((e, i) => {
    const a = boxes.get(e.source);
    const b = boxes.get(e.target);
    const p1 = clip(a, { x: b.x + b.w / 2, y: b.y + b.h / 2 });
    const p2 = clip(b, { x: a.x + a.w / 2, y: a.y + a.h / 2 });
    const span = Math.abs(layer.get(e.target) - layer.get(e.source));
    // Links that skip columns bow away from the boxes between them (a quadratic curve).
    let c = null;
    if (span > 1) {
      const dx = p2.x - p1.x;
      const dy = p2.y - p1.y;
      const len = Math.hypot(dx, dy) || 1;
      const lift = Math.min(140, 40 * span);
      const nx = dir === "LR" ? dy / len : -dy / len;
      const ny = dir === "LR" ? -Math.abs(dx) / len : dx / len;
      c = { x: (p1.x + p2.x) / 2 + nx * lift, y: (p1.y + p2.y) / 2 + ny * lift };
    }
    // Adjacent columns: a right-angled elbow from the source's side to the target's side, so fan-outs never
    // cross and every arrow enters its box squarely. The label sits on the last straight run, above the line.
    if (span === 1) {
      const lr = dir === "LR";
      const s1 = lr ? { x: a.x + a.w, y: a.y + a.h / 2 } : { x: a.x + a.w / 2, y: a.y + a.h };
      const s2 = lr ? { x: b.x, y: b.y + b.h / 2 } : { x: b.x + b.w / 2, y: b.y };
      const mid = lr ? s1.x + 20 : (s1.y + s2.y) / 2;
      const pts = lr ? [s1, { x: mid, y: s1.y }, { x: mid, y: s2.y }, s2] : [s1, { x: s1.x, y: mid }, { x: s2.x, y: mid }, s2];
      const at = (t) => (lr ? { x: mid + 8 + (s2.x - mid - 16) * (0.5 + (t - 0.5) * 0.2), y: s2.y - 9 } : { x: s2.x + 8 + (e.label || "").length * 3.4, y: s1.y + (s2.y - s1.y) * (0.35 + 0.3 * t) });
      return { id: e.id || `e${i}`, source: e.source, target: e.target, label: e.label, note: e.note, span, pts, at, elbow: true };
    }
    const at = (t) => (c
      ? { x: (1 - t) ** 2 * p1.x + 2 * (1 - t) * t * c.x + t ** 2 * p2.x, y: (1 - t) ** 2 * p1.y + 2 * (1 - t) * t * c.y + t ** 2 * p2.y }
      : { x: p1.x + (p2.x - p1.x) * t, y: p1.y + (p2.y - p1.y) * t });
    return { id: e.id || `e${i}`, source: e.source, target: e.target, label: e.label, note: e.note, span, p1, p2, c, at };
  });
  // Label positions: the first point along each link whose label box hits no node and no earlier label.
  const placed = [];
  const nodeRects = [...boxes.values()].map((b) => ({ x: b.x - 2, y: b.y - 2, w: b.w + 4, h: b.h + 4 }));
  links.forEach((l) => {
    if (!l.label) return;
    const w = l.label.length * LABEL_CHAR_W + 10;
    let best = null;
    for (const t of (l.elbow ? [0.5, 0.35, 0.65, 0.2, 0.8] : [0.5, 0.38, 0.62, 0.28, 0.72, 0.18, 0.82])) {
      const p = l.at(t);
      const r = { x: p.x - w / 2, y: p.y - LABEL_H / 2, w, h: LABEL_H };
      if (!nodeRects.some((n) => overlaps(n, r)) && !placed.some((q) => overlaps(q, r))) { best = r; break; }
    }
    if (!best) { const p = l.at(0.5); best = { x: p.x - w / 2, y: p.y - LABEL_H / 2, w, h: LABEL_H }; }
    placed.push(best);
    l.lx = best.x + w / 2;
    l.ly = best.y + LABEL_H / 2;
  });
  // Shift everything so arcs and labels never fall outside the drawing.
  const xs = [];
  const ys = [];
  boxes.forEach((b) => { xs.push(b.x, b.x + b.w); ys.push(b.y, b.y + b.h); });
  links.forEach((l) => { (l.pts || [0.25, 0.5, 0.75].map((t) => l.at(t))).forEach((p) => { xs.push(p.x); ys.push(p.y); }); });
  placed.forEach((r) => { xs.push(r.x, r.x + r.w); ys.push(r.y, r.y + r.h); });
  const ox = PAD - Math.min(...xs);
  const oy = PAD - Math.min(...ys);
  const mv = (p) => ({ x: p.x + ox, y: p.y + oy });
  const outBoxes = [...boxes.values()].map((b) => ({ ...b, x: b.x + ox, y: b.y + oy }));
  const lines = links.map((l) => {
    const p1 = mv(l.pts ? l.pts[0] : l.p1);
    const p2 = mv(l.pts ? l.pts[l.pts.length - 1] : l.p2);
    const d = l.pts ? `M${l.pts.map((p) => `${fmt(p.x + ox)},${fmt(p.y + oy)}`).join(" L")}` : l.c ? `M${fmt(p1.x)},${fmt(p1.y)} Q${fmt(l.c.x + ox)},${fmt(l.c.y + oy)} ${fmt(p2.x)},${fmt(p2.y)}` : `M${fmt(p1.x)},${fmt(p1.y)} L${fmt(p2.x)},${fmt(p2.y)}`;
    return { id: l.id, source: l.source, target: l.target, label: l.label, note: l.note, span: l.span, d,
      lx: l.lx === undefined ? undefined : l.lx + ox, ly: l.ly === undefined ? undefined : l.ly + oy };
  });
  return { dir, width: Math.ceil(Math.max(...xs) + ox + PAD), height: Math.ceil(Math.max(...ys) + oy + PAD), boxes: outBoxes, lines };
}

// Baselines for a box's label lines, vertically centred.
export function textLines(b) {
  const top = b.y + b.h / 2 - ((b.lines.length - 1) * LINE_H) / 2 + 5;
  return b.lines.map((text, i) => ({ text, x: b.x + b.w / 2, y: top + i * LINE_H }));
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fmt = (n) => Math.round(n * 10) / 10;

// Static SVG markup (build time). Classes come from viewer.css, so colours stay token-driven.
// Text is escaped once for markup; the browser decodes it, so `&` shows as `&`.
export function flowchartSvgMarkup(text, { alt = "", key = "" } = {}) {
  const lay = layoutFlowchart(parseFlowchart(text));
  const k = esc(key);
  const out = [`<svg xmlns="http://www.w3.org/2000/svg" class="lx-media-svg" data-media-key="${k}" width="${lay.width}" height="${lay.height}" viewBox="0 0 ${lay.width} ${lay.height}" role="img" aria-label="${esc(alt)}">`];
  out.push(`<defs><marker id="lx-arrow-${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ix-arrowhead"/></marker></defs>`);
  lay.lines.forEach((l) => out.push(`<path d="${l.d}" fill="none" class="ix-edge" marker-end="url(#lx-arrow-${k})"/>`));
  lay.boxes.forEach((b) => {
    out.push(`<rect x="${fmt(b.x)}" y="${fmt(b.y)}" width="${fmt(b.w)}" height="${b.h}" rx="4" class="ix-box"/>`);
    out.push(`<text text-anchor="middle" class="lx-box-text">${textLines(b).map((t) => `<tspan x="${fmt(t.x)}" y="${fmt(t.y)}">${esc(t.text)}</tspan>`).join("")}</text>`);
  });
  lay.lines.forEach((l) => {
    if (l.label) out.push(`<text x="${fmt(l.lx)}" y="${fmt(l.ly + 4)}" text-anchor="middle" class="ix-edge-label">${esc(l.label)}</text>`);
  });
  out.push("</svg>");
  return out.join("");
}

// Stable key for a diagram source, shared by the build and the viewer.
export function mediaKey(text) {
  let h = 2166136261;
  const s = String(text);
  for (let i = 0; i < s.length; i += 1) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return `m${(h >>> 0).toString(36)}`;
}
