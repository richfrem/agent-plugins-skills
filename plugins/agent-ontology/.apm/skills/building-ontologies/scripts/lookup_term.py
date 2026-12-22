#!/usr/bin/env python3
"""Look up what a term means from the area's own knowledge and source documents.

Answers "what is X?" before anyone asks the user. Read-only. It shows, in order:
1. what the ontology already says: nodes whose id, alias or description matches, and claim excerpts that mention it;
2. what the source documents say: text snippets around the term in the files under the given source folders.

    python3 lookup_term.py --area-dir <area> --repo-root . --term "desk order" [--docs inputs/manuals] [--max 12]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

from workspace import area_file

TEXT_SUFFIXES = {".html", ".htm", ".md", ".txt", ".csv", ".json", ".yaml", ".yml"}


# Strip tags and collapse white space so a snippet reads as plain text.
def plain(text: str) -> str:
    """Return text without HTML tags or repeated spaces."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


# Whole-word match, so "DOR" does not hit "endorsement"; plural "s" allowed.
def word_pattern(term: str) -> re.Pattern[str]:
    """Return a case-insensitive whole-word pattern for the term."""
    return re.compile(r"(?<![A-Za-z0-9])" + r"\W+".join(re.escape(t) for t in re.findall(r"[A-Za-z0-9]+", term)) + r"s?(?![A-Za-z0-9])", re.I)


# True when the node name, split at capitals and digits, contains the term words in a row.
def has_tokens(node_id: str, want: list[str]) -> bool:
    """Return whether the CamelCase tokens of the id contain `want` as a contiguous run."""
    name = node_id.split(":", 1)[-1]
    tokens = [t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)]
    tokens = [t[:-1] if t.endswith("s") and len(t) > 3 else t for t in tokens]
    want = [t[:-1] if t.endswith("s") and len(t) > 3 else t for t in want]
    n = len(want)
    return any(tokens[i:i + n] == want for i in range(len(tokens) - n + 1))


# Nodes and claim excerpts the ontology holds about the term.
def from_ontology(area: Path, term: str, limit: int) -> dict[str, list[str]]:
    """Return matching node ids, descriptions and claim excerpts."""
    pat = word_pattern(term)
    want = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", term)]
    doc = json.loads((area_file(area, "assertions")).read_text(encoding="utf-8"))
    claims = doc.get("assertions", doc) if isinstance(doc, dict) else doc
    nodes: dict[str, int] = {}
    excerpts: list[str] = []
    for c in claims:
        for key in ("subject", "object"):
            if has_tokens(c[key], want):
                nodes[c[key]] = nodes.get(c[key], 0) + 1
        for ref in c.get("evidence_refs", []) or []:
            text = ref.get("excerpt", "")
            if pat.search(text):
                line = f"{c['subject']} {c['relationship']} {c['object']} | {text[:200]}"
                if line not in excerpts:
                    excerpts.append(line)
    descs: list[str] = []
    for name in ("concept_descriptions.json", "aliases.json"):
        path = area_file(area, "aliases") if name == "aliases.json" else area / name
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            for k, v in (data.get("aliases", data) if isinstance(data, dict) else {}).items():
                if pat.search(k) or pat.search(json.dumps(v, ensure_ascii=False)):
                    descs.append(f"{name}: {k}: {str(v)[:200]}")
    top = [f"{n} ({c} claims)" for n, c in sorted(nodes.items(), key=lambda x: -x[1])[:limit]]
    return {"nodes": top, "descriptions": descs[:limit], "claim_excerpts": excerpts[:limit]}


# Plain-text snippets around the term in source files.
def from_documents(roots: list[Path], term: str, limit: int, width: int = 160) -> list[str]:
    """Return 'file: ...snippet...' lines, at most one per file and `limit` in total."""
    pat = word_pattern(term)
    seen: set[str] = set()
    out: list[str] = []
    for root in roots:
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.suffix.lower() in TEXT_SUFFIXES)
        for path in files:
            try:
                text = plain(path.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            m = pat.search(text)
            if not m:
                continue
            snippet = text[max(0, m.start() - width): m.end() + width]
            if snippet in seen:
                continue
            seen.add(snippet)
            out.append(f"{path.name}: ...{snippet}...")
            if len(out) >= limit:
                return out
    return out


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Print what the ontology and the documents say about a term."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--area-dir", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--term", required=True)
    parser.add_argument("--docs", action="append", default=None, help="source folder or file, relative to --repo-root (repeatable)")
    parser.add_argument("--max", type=int, default=12)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    docs = [args.repo_root / d for d in (args.docs or ["inputs"])]
    docs = [d for d in docs if d.exists() and args.area_dir.resolve() not in d.resolve().parents and d.resolve() != args.area_dir.resolve()]
    onto = from_ontology(args.area_dir, args.term, args.max)
    print(f"== Ontology: nodes matching '{args.term}'")
    print("\n".join(f"  {x}" for x in onto["nodes"]) or "  none")
    print("== Ontology: descriptions and aliases")
    print("\n".join(f"  {x}" for x in onto["descriptions"]) or "  none")
    print("== Ontology: claim excerpts that mention it")
    print("\n".join(f"  {x}" for x in onto["claim_excerpts"]) or "  none")
    print("== Source documents (plain text around the term)")
    print("\n".join(f"  {x}" for x in from_documents(docs, args.term, args.max)) or "  none found; ask the user")
    return 0


if __name__ == "__main__":
    sys.exit(main())
