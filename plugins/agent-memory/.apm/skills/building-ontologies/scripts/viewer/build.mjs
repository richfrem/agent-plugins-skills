import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const skillRoot = path.resolve(__dirname, "..", "..");
const vendor = path.join(__dirname, "vendor", "bc-gov-design-system");
const entryJs = path.join(__dirname, "src", "viewer.js");
const viewerCss = fs.readFileSync(path.join(__dirname, "src", "viewer.css"), "utf8");
const shell = fs.readFileSync(path.join(__dirname, "shell.html"), "utf8");
const outHtml = path.join(skillRoot, "assets", "viewer-template.html");
const distDir = path.join(__dirname, "dist");

const dataUri = (file, mime) => `data:${mime};base64,${fs.readFileSync(path.join(vendor, file)).toString("base64")}`;

// Design tokens: drop comments (they hold URLs), keep only BC Sans Regular and Bold, embed them as data URIs.
function tokensCss(embed) {
  let css = fs.readFileSync(path.join(vendor, "colors_and_type.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const faces = css.match(/@font-face\s*{[^}]*}/g) || [];
  faces.forEach((face) => {
    const m = face.match(/BCSans-(Regular|Bold)\.woff2/);
    if (!m) { css = css.replace(face, ""); return; }
    const src = embed ? `src: url(${dataUri(`fonts/BCSans-${m[1]}.woff2`, "font/woff2")}) format('woff2');` : `src: url('./fonts/BCSans-${m[1]}.woff2') format('woff2');`;
    css = css.replace(face, face.replace(/src:[^;]*;/, src));
  });
  return css.trim();
}

const result = await esbuild.build({
  entryPoints: [entryJs], bundle: true, minify: true, format: "iife", platform: "browser", target: ["es2020"], write: false,
});
const jsBundle = result.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");

const embeddedCss = tokensCss(true);
const leftover = (embeddedCss + viewerCss).match(/url\((?!data:)[^)]*\)/g);
if (leftover) throw new Error(`Non-data url() left in CSS: ${leftover.join(", ")}`);

const page = (css, body, script) => `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Ontology review</title>
  <style>${css}</style>
</head>
<body>
${body}
${script}
</body>
</html>
`;

const body = shell.replace("__BC_LOGO_DATA_URI__", dataUri("icons/bc-logo.png", "image/png"));
const html = page(
  `${embeddedCss}\n${viewerCss}`, body,
  `<script id="ontology-graph-data" type="application/json">__ONTOLOGY_GRAPH_JSON__</script>\n<script>${jsBundle}</script>`,
);
fs.mkdirSync(path.dirname(outHtml), { recursive: true });
fs.writeFileSync(outHtml, html, "utf8");

// Readable copy (no embedded fonts or script) so the design checker and tests can scan the source.
fs.mkdirSync(distDir, { recursive: true });
fs.writeFileSync(path.join(distDir, "shell.html"), page(`${tokensCss(false)}\n${viewerCss}`, shell.replace("__BC_LOGO_DATA_URI__", "./icons/bc-logo.png"), ""), "utf8");
console.log(`Built ${outHtml} (${Buffer.byteLength(html, "utf8")} bytes)`);
