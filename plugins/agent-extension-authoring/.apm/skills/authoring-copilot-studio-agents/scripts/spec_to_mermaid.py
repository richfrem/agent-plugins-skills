#!/usr/bin/env python3
"""Draw the conversation design in an agent-design.yaml as a Mermaid flowchart.

    python spec_to_mermaid.py <agent-design.yaml> [--out flow.mmd] [--topic "Topic name"]

The diagram is generated from the same design file the builder uses, so what the user
approves is exactly what gets built.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_lib import load_yaml, pascal  # noqa: E402


def esc(text, n=60) -> str:
    t = " ".join(str(text).split())
    if len(t) > n:
        t = t[: n - 1] + "…"
    return t.replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")


class Drawer:
    def __init__(self):
        self.lines: list[str] = []
        self.n = 0

    def node(self, shape: str, label: str) -> str:
        self.n += 1
        nid = f"n{self.n}"
        l, r = {"box": ("[", "]"), "ask": ("[/", "/]"), "dec": ("{", "}"), "db": ("[(", ")]"),
                "end": ("((", "))"), "sub": ("[[", "]]"), "round": ("([", "])"), "hex": ("{{", "}}")}[shape]
        self.lines.append(f'    {nid}{l}"{label}"{r}')
        return nid

    def edge(self, a, b, label=None, dotted=False):
        arrow = "-.->" if dotted else "-->"
        if label:
            self.lines.append(f'    {a} {arrow}|"{esc(label, 40)}"| {b}')
        else:
            self.lines.append(f"    {a} {arrow} {b}")

    def connect(self, tails, b):
        for node, label in tails:
            self.edge(node, b, label)

    def steps(self, steps, tails, topic_nodes):
        for s in steps or []:
            if isinstance(s, str):
                s = {"say": s}
            key = next((k for k in s if k != "note"), None)
            v = s.get(key)
            if key == "say":
                txt = v[0] if isinstance(v, list) else v
                nid = self.node("box", f"Say: {esc(txt)}")
                self.connect(tails, nid)
                tails = [(nid, None)]
            elif key == "ask":
                extra = f" ({' / '.join(map(str, v.get('options', [])))})" if v.get("type") == "choice" else ""
                nid = self.node("ask", f"Ask: {esc(v.get('prompt'))}{esc(extra, 50)}")
                self.connect(tails, nid)
                tails = [(nid, None)]
            elif key == "branch":
                on = v.get("var") or v.get("on") or v.get(True)
                nid = self.node("dec", esc(f"{on}?" if on else "Check"))
                self.connect(tails, nid)
                new_tails = []
                for case in v.get("cases") or []:
                    label = str(case.get("equals")) if "equals" in case else str(case.get("when", "")).lstrip("=")
                    new_tails += self.steps(case.get("steps"), [(nid, label)], topic_nodes)
                if v.get("else"):
                    new_tails += self.steps(v["else"], [(nid, "otherwise")], topic_nodes)
                else:
                    new_tails.append((nid, "otherwise"))
                tails = new_tails
            elif key == "search":
                v = v if isinstance(v, dict) else {}
                src = v.get("sources")
                label = "Search knowledge" + (f": {', '.join(src)}" if src and src != "all" else "")
                nid = self.node("db", esc(label))
                self.connect(tails, nid)
                tails = [(nid, None)]
                if v.get("if_no_answer"):
                    dec = self.node("dec", "Answer found?")
                    self.edge(nid, dec)
                    no_tails = self.steps(v["if_no_answer"], [(dec, "no")], topic_nodes)
                    tails = [(dec, "yes")] + no_tails
            elif key == "set":
                nid = self.node("box", esc(f"Set {v.get('var')} = {v.get('value')}"))
                self.connect(tails, nid)
                tails = [(nid, None)]
            elif key == "goto":
                target = topic_nodes.get(v)
                if target:
                    self.connect(tails, target)
                tails = []
            elif key == "escalate":
                if isinstance(v, str) and v:
                    nid = self.node("box", f"Say: {esc(v)}")
                    self.connect(tails, nid)
                    tails = [(nid, None)]
                tgt = topic_nodes.get("Escalate")
                if tgt:
                    self.connect(tails, tgt)
                tails = []
            elif key == "handoff":
                nid = self.node("round", "Hand off to live agent")
                self.connect(tails, nid)
                tails = []
            elif key in ("end", "end_conversation"):
                nid = self.node("end", "End" if key == "end" else "End conversation")
                self.connect(tails, nid)
                tails = []
            elif key == "raw":
                nid = self.node("box", "Custom step")
                self.connect(tails, nid)
                tails = [(nid, None)]
        return tails


def to_mermaid(design: dict, only_topic: str | None = None, detail: bool = False) -> str:
    """detail=False hides the greeting and error-handler internals so the picture stays about
    the conversations the user designed."""
    agent = design["agent"]
    topics = design.get("_all_topics") or design.get("topics") or []
    if not detail:
        topics = [t for t in topics if not (t.get("system") and t.get("trigger") in ("start", "error"))]
    d = Drawer()
    d.lines.append("flowchart TD")
    topic_nodes = {}
    user = d.node("round", "User")
    all_t = design.get("_all_topics") or design.get("topics") or []
    start = next((t for t in all_t if t.get("trigger") == "start"), None)
    orch = d.node("hex", f"{esc(agent['name'], 40)}: {agent.get('orchestration', 'generative')} orchestration")
    if start:
        s = d.node("box", "Greeting")
        d.edge(user, s)
        d.edge(s, orch)
    else:
        d.edge(user, orch)
    for t in topics:
        topic_nodes[t["name"]] = d.node("sub", esc(t["name"], 40))
    for t in topics:
        trig = t.get("trigger", "intent")
        if trig == "intent":
            d.edge(orch, topic_nodes[t["name"]], t.get("description") or ", ".join((t.get("phrases") or [])[:2]))
        elif trig == "fallback":
            d.edge(orch, topic_nodes[t["name"]], "no topic or tool matches")
        elif trig == "escalate":
            d.edge(orch, topic_nodes[t["name"]], "asks for a person")
        elif trig == "error":
            d.edge(orch, topic_nodes[t["name"]], "on error", dotted=True)
    for k in design.get("knowledge") or []:
        d.edge(orch, d.node("db", esc(f"Knowledge: {k['name']}", 50)), dotted=True)
    for tool in design.get("tools") or []:
        d.edge(orch, d.node("ask", esc(f"Tool: {tool['name']}", 50)), tool.get("description"), dotted=True)
    for c in design.get("child_agents") or []:
        d.edge(orch, d.node("sub", esc(f"Child agent: {c['name']}", 50)), c.get("when_to_use"), dotted=True)
    for t in topics:
        if only_topic and t["name"] != only_topic:
            continue
        if t.get("system") and t.get("trigger") == "start":
            continue
        d.steps(t.get("steps"), [(topic_nodes[t["name"]], None)], topic_nodes)
    d.lines.append("    classDef topic fill:#e8f0fb,stroke:#003366,color:#003366;")
    d.lines.append("    class " + ",".join(topic_nodes.values()) + " topic;")
    return "\n".join(d.lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("design")
    ap.add_argument("--out")
    ap.add_argument("--topic")
    ap.add_argument("--detail", action="store_true", help="also draw greeting and error-handler internals")
    a = ap.parse_args()
    design = load_yaml(Path(a.design))
    try:
        from build_agent import normalise, system_topics
        design = normalise(design)
        design["_all_topics"] = design["topics"] + system_topics(design)
    except Exception as e:  # draw what we can even if the design is incomplete
        print(f"(note: design not fully valid yet: {e})", file=sys.stderr)
    mmd = to_mermaid(design, a.topic, a.detail)
    if a.out:
        Path(a.out).write_text(mmd, encoding="utf-8")
    print(mmd)


if __name__ == "__main__":
    main()
