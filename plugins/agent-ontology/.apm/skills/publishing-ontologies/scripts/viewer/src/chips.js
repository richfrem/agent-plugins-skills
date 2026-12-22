import { el } from "./util.js";

// Multi-select chip group: an "All" chip (active when nothing is picked) plus one toggle chip per item.
// `selected` is a Set of keys; an empty set means "all". `onChange` runs after each toggle.
export function renderChipGroup(container, items, selected, onChange, { allLabel = "All", label } = {}) {
  container.textContent = "";
  container.setAttribute("role", "group");
  if (label) container.setAttribute("aria-label", label);
  const mk = (text, pressed, handler, icon) => {
    const b = el("button", { class: "multi-chip", type: "button", "aria-pressed": pressed ? "true" : "false" });
    b.appendChild(el("span", { class: "multi-check", "aria-hidden": "true" }, pressed ? "✓" : ""));
    if (icon) b.appendChild(icon);
    b.appendChild(document.createTextNode(text));
    b.addEventListener("click", handler);
    container.appendChild(b);
  };
  mk(allLabel, selected.size === 0, () => { selected.clear(); onChange(); });
  items.forEach((it) => mk(it.label, selected.has(it.key), () => {
    if (selected.has(it.key)) selected.delete(it.key); else selected.add(it.key);
    onChange();
  }, it.icon));
}
