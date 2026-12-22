import { state, readHash, on } from "./state.js";
import { initTabs, switchTab } from "./tabs.js";
import { renderOverview } from "./overview.js";
import { renderReview } from "./review.js";
import { initExplore, syncFamiliesToLenses } from "./explore.js";
import { inspectNode, clearInspector } from "./inspector.js";
import { humanize, applyViewerConfig } from "./config.js";

function loadGraphData() {
  const raw = document.getElementById("ontology-graph-data");
  if (!raw) throw new Error("Missing #ontology-graph-data element");
  return JSON.parse(raw.textContent);
}

function header(graph) {
  const o = graph.ontology;
  document.getElementById("hdr-title").textContent = o.name;
  const status = document.getElementById("hdr-status");
  status.textContent = humanize(o.status || graph.mode || "draft");
  const sources = graph.nodes.filter((n) => n.type === "source").length;
  document.getElementById("hdr-meta").textContent = `Version ${o.version} · ${sources.toLocaleString("en-CA")} sources`;
  document.getElementById("ftr-meta").textContent = `Ontology ${o.name}, version ${o.version}, schema ${graph.schema_version}.`;
  document.title = `${o.name}: ontology review`;
}

function initApp() {
  const graph = loadGraphData();
  applyViewerConfig(graph.viewer);
  state.graph = graph;
  state.nodeById = new Map(graph.nodes.map((n) => [n.id, n]));
  header(graph);
  const view = readHash();
  if (state.explore.lenses.size && !state.explore.families.size) syncFamiliesToLenses();
  initTabs();
  initExplore();
  on("review-filters-changed", renderReview);
  renderOverview();
  renderReview();
  if (state.selectedId) inspectNode(state.selectedId, false);
  else clearInspector();
  if (graph.mode === "learning") {
    // Standalone learning page (export_learning_page.py): no area, so only the "Learn ontologies" tab exists.
    ["overview", "questions", "explore", "review", "details"].forEach((t) => { document.getElementById(`tab-${t}`).hidden = true; });
    document.getElementById("hdr-meta").textContent = `Learning resource, version ${graph.ontology.version}`;
    switchTab("learn");
    return;
  }
  switchTab(["overview", "learn", "questions", "explore", "review", "details"].includes(view) ? view : "overview");
}

window.addEventListener("DOMContentLoaded", initApp);
