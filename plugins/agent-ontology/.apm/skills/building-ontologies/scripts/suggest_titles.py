#!/usr/bin/env python3
"""Write readable display titles for nodes whose ids are squashed or machine-made.

    python3 suggest_titles.py --area-dir <area> [--retype-out map.json] [--dry-run]

Reads node-kinds.json and concept_descriptions.json and writes titles.json
({node id: title}). The exporter shows the title instead of the id. Titles come from
the real topic name in the description ("Procedure described in the Do Not Use ... topic"),
else from the id with manual prefixes, "TopicNN", and "Procedure" removed and "StepN"
shown as "step N". Labels already in titles.json for nodes this script does not title
(domains, roles, systems) are kept. Topics whose title reads as a rule (Do not, Never, Always, Must,
Policy) are listed in --retype-out as a capability -> policy map for retype_nodes.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from constants import humanize_id  # noqa: E402

TOPIC_RE = re.compile(r"described in the (.+?) topic\.?$", re.I)
RULE_RE = re.compile(r"^(do not|don't|never|always|must|should|avoid)\b|\bpolicy\b", re.I)
SMALL = {"of", "to", "and", "the", "in", "for", "a", "an", "as", "on", "with", "by", "or", "at", "is"}
# Names whose capitals look like word breaks, so splitting an id takes them apart.
WHOLE_WORDS = ("VNet", "IaC", "PaaS", "SaaS", "IaaS", "PostgreSQL", "MySQL", "OTel", "OAuth", "DevOps", "GitHub")
STATUS_RE = re.compile(r"(?<=[A-Za-z][a-z])(200|4[0-2]\d|50\d)\b")
SKIP_KINDS = {"application", "platform", "interface"}


# Shouting titles ("BASIC WMS WORKFLOW") become sentence-like; short codes (WMS, PDF) stay.
def tidy_caps(text: str) -> str:
    """Return the title with all-caps words in title case, keeping 2-3 letter codes."""
    if not text.isupper():
        return text
    words = []
    for n, w in enumerate(text.split()):
        low = w.lower()
        if low in SMALL and n:
            words.append(low)
        elif len(w) <= 3 and w.isalpha() and low not in SMALL:
            words.append(w)
        else:
            words.append(w.capitalize())
    return " ".join(words)


def rejoin(text: str) -> str:
    """Put known names and plural codes back together ("V Net", "I Ds"), and set a status code apart ("On401")."""
    for word in WHOLE_WORDS:
        text = re.sub(rf"\b{re.escape(humanize_id(word))}(?=s?\b)", word, text)
    text = re.sub(r"\b([A-Z]+) ([A-Z]s)\b", r"\1\2", text)
    return STATUS_RE.sub(r" \1", text)


def title_from_description(desc: str) -> str | None:
    """Return the topic name quoted in a "described in the X topic" description."""
    match = TOPIC_RE.search(desc.strip())
    if not match:
        return None
    return tidy_caps(match.group(1).replace("\ufffd", "\u2019").strip().rstrip("!"))


def title_from_id(node_id: str) -> str:
    """Return a readable title from an id: no manual prefix, no TopicNN, no trailing Procedure."""
    tail = node_id.split(":", 1)[-1]
    tail = re.sub(r"^.*?Topic\d+", "", tail)
    step = re.search(r"(Step|Result|Rule)(\d+)$", tail)
    tail = re.sub(r"(Step|Result|Rule)\d+$", "", tail)
    tail = re.sub(r"(Procedure)+$", "", tail)
    text = humanize_id(tail) or humanize_id(node_id)
    text = rejoin(text.strip())
    return f"{text} \u2013 {step.group(1).lower()} {step.group(2)}" if step else text


def build_titles(kinds: dict[str, str], descriptions: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Return ({id: title}, {capability id: policy id}) for the nodes worth retitling."""
    titles: dict[str, str] = {}
    retype: dict[str, str] = {}
    for node, kind in sorted(kinds.items()):
        if kind in SKIP_KINDS:
            continue
        title = title_from_description(descriptions.get(node, "")) or title_from_id(node)
        if title and title != node.split(":", 1)[1]:
            titles[node] = title
        if kind == "manual_topic" and RULE_RE.search(title) and node.startswith("capability:"):
            retype[node] = "policy:" + node.split(":", 1)[1]
    for node in sorted(kinds):
        parent = node[: -len("Requirements")] if node.endswith("Requirements") else None
        if parent in titles and node not in titles:
            titles[node] = f"{titles[parent]} \u2013 requirements"
    return titles, retype


def load_map(path: Path) -> dict[str, Any]:
    """Return the JSON object in `path`, or an empty one when the file does not exist yet."""
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--retype-out", type=Path, help="write the capability -> policy map here")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    kinds = json.loads((args.area_dir / "node-kinds.json").read_text(encoding="utf-8")).get("kinds", {})
    raw = load_map(args.area_dir / "concept_descriptions.json")
    titles, retype = build_titles(kinds, {k: v for k, v in raw.items() if isinstance(v, str)})
    if not args.dry_run:
        titles_path = args.area_dir / "titles.json"
        titles_path.write_text(json.dumps({**load_map(titles_path), **titles}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        if args.retype_out:
            args.retype_out.write_text(json.dumps(retype, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"titles": len(titles), "rule_like_topics": len(retype)}))
    for node, new in list(retype.items())[:20]:
        print(f"  rule: {node} -> {titles.get(node)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
