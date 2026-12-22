import { state, writeHash, call } from "./state.js";

const TABS = ["overview", "learn", "questions", "explore", "sources", "review", "details"];

// WAI-ARIA tabs: the tablist holds only tabs, panels are toggled with `hidden`, roving tabindex.
export function switchTab(name, { focus = false } = {}) {
  state.tab = name;
  TABS.forEach((t) => {
    const tab = document.getElementById(`tab-${t}`);
    const panel = document.getElementById(`view-${t}`);
    const on = t === name;
    tab.setAttribute("aria-selected", on ? "true" : "false");
    tab.tabIndex = on ? 0 : -1;
    panel.hidden = !on;
    if (on && focus) tab.focus();
  });
  call("tab-shown", name);
  writeHash();
}

// Tabs a reader can reach; a learning-only page hides every tab but "learn".
const visible = () => TABS.filter((t) => !document.getElementById(`tab-${t}`).hidden);

export function initTabs() {
  TABS.forEach((t) => {
    const tab = document.getElementById(`tab-${t}`);
    tab.addEventListener("click", () => switchTab(t));
    tab.addEventListener("keydown", (ev) => {
      const shown = visible();
      const i = shown.indexOf(t);
      const keys = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: shown.length - 1 };
      if (!(ev.key in keys)) return;
      ev.preventDefault();
      switchTab(shown[(keys[ev.key] + shown.length) % shown.length], { focus: true });
    });
  });
}
