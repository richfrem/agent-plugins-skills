// The guide's analogy (blind men and the elephant): the bundled picture when present, else text cards and a
// small drawn figure. Text defaults live in intro_text.js; an area rewords or hides it via viewer.intro.analogy.
import { el } from "./util.js";
import { introText, svgEl } from "./intro.js";

// Stylised elephant with a pointer to each part and the guess made from it. Shapes only; colours come from CSS.
function elephantFigure(a) {
  const svg = svgEl("svg", { viewBox: "0 0 620 250", class: "ix-elephant", role: "img", "aria-label": a.alt || a.lead || a.title });
  const shape = (tag, attrs) => svg.appendChild(svgEl(tag, { class: "ix-eleph-body", ...attrs }));
  [185, 222, 290, 327].forEach((x) => shape("rect", { x, y: 150, width: 26, height: 70, rx: 6 })); // legs first, body covers their tops
  shape("ellipse", { cx: 260, cy: 120, rx: 110, ry: 60 });
  shape("circle", { cx: 378, cy: 104, r: 42 });
  shape("ellipse", { cx: 356, cy: 102, rx: 22, ry: 32, class: "ix-eleph-ear" });
  svg.appendChild(svgEl("path", { d: "M410,122 C430,150 416,182 430,212", class: "ix-eleph-line ix-eleph-trunk" }));
  svg.appendChild(svgEl("path", { d: "M398,134 Q426,150 446,140", class: "ix-eleph-line ix-eleph-tusk" }));
  svg.appendChild(svgEl("path", { d: "M152,104 Q132,140 126,176", class: "ix-eleph-line" }));
  svg.appendChild(svgEl("circle", { cx: 392, cy: 94, r: 3.5, class: "ix-eleph-eye" }));
  // [from x, y on the drawing] -> [pointer end x, y] -> [label x, y, anchor]; ends stop short of the text.
  const spots = {
    Trunk: [430, 212, 462, 226, 468, 232, "start"], Tusk: [446, 140, 476, 146, 482, 151, "start"],
    Leg: [198, 220, 170, 232, 164, 240, "end"], Side: [260, 62, 260, 32, 260, 24, "middle"], Tail: [126, 176, 96, 190, 90, 196, "end"],
  };
  (a.parts || []).forEach(([part, guess], i) => {
    const sp = spots[part] || Object.values(spots)[i % 5];
    svg.appendChild(svgEl("line", { x1: sp[0], y1: sp[1], x2: sp[2], y2: sp[3], class: "ix-eleph-pointer" }));
    svg.appendChild(svgEl("text", { x: sp[4], y: sp[5], "text-anchor": sp[6], class: "ix-eleph-label" }, `${part}: ${guess.replace(/["“”]/g, "").replace(/^It's /, "")}`));
  });
  return svg;
}

// The bundled picture (assets/elephant-analogy.jpg, embedded at build time); the drawn figure is the fallback.
function analogyPicture(a) {
  const tpl = document.getElementById("analogy-image");
  const img = tpl && tpl.content ? tpl.content.querySelector("img") : null;
  if (!img) return elephantFigure(a);
  const pic = img.cloneNode(true);
  pic.setAttribute("alt", a.alt || a.title);
  pic.setAttribute("class", "ix-elephant-img");
  return pic;
}

// Optional analogy in the Learn guide's intro (defaults in intro_text.js; an area can reword or hide it via viewer.intro.analogy).
export function analogyBlock(graph) {
  const a = introText(graph).analogy;
  if (!a || !a.title) return null;
  const box = el("aside", { class: "ix-analogy", "aria-labelledby": "ix-analogy-h" });
  box.appendChild(el("h2", { id: "ix-analogy-h" }, a.title));
  if (a.lead) box.appendChild(el("p", null, a.lead));
  const tpl = document.getElementById("analogy-image");
  const hasPicture = a.picture !== false && tpl && tpl.content && tpl.content.querySelector("img");
  if (hasPicture) box.appendChild(analogyPicture(a)); // the picture names each part itself
  else if (Array.isArray(a.parts) && a.parts.length) {
    const ul = el("ul", { class: "ix-analogy-parts" });
    a.parts.forEach(([part, guess]) => {
      const li = el("li");
      li.appendChild(el("strong", null, part));
      li.appendChild(el("span", null, guess));
      ul.appendChild(li);
    });
    box.appendChild(ul);
    if (a.picture !== false) box.appendChild(elephantFigure(a));
  }
  if (a.point) box.appendChild(el("p", null, a.point));
  return box;
}

