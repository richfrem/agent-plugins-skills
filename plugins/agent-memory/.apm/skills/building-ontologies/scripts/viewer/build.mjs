import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const skillRoot = path.resolve(__dirname, "..", "..");
const entryJs = path.join(__dirname, "src", "viewer.js");
const cssPath = path.join(__dirname, "src", "viewer.css");
const outHtml = path.join(skillRoot, "assets", "viewer-template.html");

const result = await esbuild.build({
  entryPoints: [entryJs],
  bundle: true,
  minify: true,
  format: "iife",
  platform: "browser",
  target: ["es2020"],
  write: false,
});

const jsBundle = result.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
const cssText = fs.readFileSync(cssPath, "utf8");

const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Ontology Review Report</title>
  <style>${cssText}</style>
</head>
<body>
  <header>
    <div>
      <h1 id="hdr-title">Ontology Review Report</h1>
      <div id="hdr-meta" class="meta"></div>
    </div>
  </header>
  <nav class="tabs" role="tablist" aria-label="Report views">
    <button type="button" role="tab" data-tab="explorer" aria-selected="true">D3 Explorer</button>
    <button type="button" role="tab" data-tab="summary" aria-selected="false">Summary</button>
    <button type="button" role="tab" data-tab="inspector" aria-selected="false">Concept Page / Evidence</button>
    <label>Search / Filter:
      <input id="concept-search" type="search" placeholder="e.g. application gateway, bastion, key vault" size="34" />
    </label>
    <button type="button" id="search-go">Find</button>
    <button type="button" id="search-clear" title="Clear keyword filter">Clear</button>
    <span id="search-status" class="search-status" aria-live="polite"></span>
    <label>Perspective:
      <select id="lens-select">
        <option value="concepts">All Concepts (Default)</option>
        <option value="technologies">Technologies &amp; Resources</option>
        <option value="capabilities">Capabilities &amp; Actions</option>
        <option value="policies">Policies &amp; Constraints</option>
        <option value="initiatives">Initiatives &amp; Domains</option>
        <option value="provenance">Full Provenance (Sources &amp; Assertions)</option>
      </select>
    </label>
    <label>CQ Filter: <select id="cq-select"></select></label>
    <label>Type: <select id="type-filter"></select></label>
    <label>Review:
      <select id="review-filter">
        <option value="ALL">All states</option>
        <option value="validated">validated</option>
        <option value="corrected">corrected</option>
        <option value="rejected">rejected</option>
        <option value="unreviewed">unreviewed</option>
        <option value="needs_re_review">needs_re_review</option>
        <option value="disputed">disputed</option>
      </select>
    </label>
  </nav>
  <div class="legend" aria-label="Concept legend">
    <span><i class="dot" style="background:#0284c7"></i>Resource</span>
    <span><i class="dot" style="background:#d97706"></i>Policy / Guard</span>
    <span><i class="dot" style="background:#e11d48"></i>Capability / Action</span>
    <span><i class="dot" style="background:#7c3aed"></i>Initiative / Domain</span>
    <span><i class="dot" style="background:#059669"></i>Entity</span>
  </div>
  <main>
    <section id="view-summary" class="view"><div id="summary-content"></div></section>
    <section id="view-explorer" class="view active">
      <div class="explorer-layout">
        <aside class="list-pane" aria-label="Graph records"><div id="node-list"></div></aside>
        <div class="canvas-pane"><svg id="graph-svg" aria-label="Ontology force graph"></svg></div>
        <aside class="inspector-pane" aria-label="Selected record evidence"><div id="explorer-inspector"></div></aside>
      </div>
    </section>
    <section id="view-inspector" class="view">
      <div class="card" id="full-inspector"></div>
    </section>
  </main>
  <footer>
    Offline standalone report. Powered by D3.js (Copyright Mike Bostock, ISC License). No external network requests are made.
  </footer>
  <script id="ontology-graph-data" type="application/json">__ONTOLOGY_GRAPH_JSON__</script>
  <script>${jsBundle}</script>
</body>
</html>
`;

fs.mkdirSync(path.dirname(outHtml), { recursive: true });
fs.writeFileSync(outHtml, html, "utf8");
console.log(`Built ${outHtml} (${Buffer.byteLength(html, "utf8")} bytes)`);
