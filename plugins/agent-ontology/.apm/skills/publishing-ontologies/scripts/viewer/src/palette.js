import { symbol, symbolCircle, symbolSquare, symbolDiamond, symbolTriangle, symbolStar, symbolWye, symbolCross } from "d3-shape";
import { FAMILY_STYLE, TYPE_FAMILY, KIND_FAMILY } from "./config.js";

const SYMBOLS = { circle: symbolCircle, square: symbolSquare, diamond: symbolDiamond, triangle: symbolTriangle, star: symbolStar, wye: symbolWye, cross: symbolCross };
const css = () => getComputedStyle(document.documentElement);

// Read a design token (CSS custom property) at runtime; the viewer holds no colour literals.
export const token = (name) => css().getPropertyValue(name).trim();

export const familyOf = (x) => (typeof x === "string" ? TYPE_FAMILY[x] : KIND_FAMILY[x.kind] || TYPE_FAMILY[x.type]) || "schema";
export const styleOf = (x) => FAMILY_STYLE[familyOf(x)];

// SVG path for a family shape with the given area.
export const shapePath = (shape, area) => symbol().type(SYMBOLS[shape] || symbolCircle).size(area)();

// Small inline SVG marker used by the legend and the list pane.
export function shapeIcon(family, size = 16) {
  const st = FAMILY_STYLE[family];
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", `${-size / 2} ${-size / 2} ${size} ${size}`);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "shape-icon");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", shapePath(st.shape, size * size * 0.55));
  path.setAttribute("fill", token(st.fill));
  path.setAttribute("stroke", token(st.stroke === "--theme-gray-white" ? "--theme-gray-110" : st.stroke));
  path.setAttribute("stroke-width", "1.5");
  svg.appendChild(path);
  return svg;
}
