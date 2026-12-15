#!/usr/bin/env python3
"""Lay a generated overlay over a real Copilot Studio workspace (from `pac copilot init` or
`pac copilot clone`) without breaking the workspace's sync metadata.

    python apply_to_workspace.py <overlay-dir> <workspace-dir> --schema-name demo_MyAgent [--dry-run]

What it does
  * agent.mcs.yml   merges the generated keys (instructions, starters, capabilities, AI settings)
                    into the workspace file, keeping everything else (e.g. displayName, metadata).
  * system topics   if the workspace already has a topic with the same system trigger
                    (OnConversationStart, OnUnknownIntent, OnEscalate, OnError, OnSignIn), the
                    generated content REPLACES that file's content but keeps its file name, so the
                    topic keeps its schema name. References to it are rewritten to match.
  * other files     copied in; file-name suffix style (.mcs.yml vs .topic.mcs.yml) follows the
                    workspace's existing convention.
  * never touches   hidden folders (.mcs/ etc.), settings.mcs.yml, connectionreferences.mcs.yml,
                    agent.sync.yaml, icon.png.
Prints a change list. Back up or commit the workspace first.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_lib import dump_yaml, load_yaml  # noqa: E402

SYSTEM = {"OnConversationStart", "OnUnknownIntent", "OnEscalate", "OnError", "OnSignIn"}
AGENT_KEYS = ["instructions", "conversationStarters", "gptCapabilities", "aISettings", "knowledgeSources",
              "responseInstructions"]
PROTECTED = {"settings.mcs.yml", "settings.mcs.yaml", "connectionreferences.mcs.yml",
             "connectionreferences.mcs.yaml", "agent.sync.yaml", "icon.png"}


CONFLICT_RE = re.compile(r"(?m)^(?:<<<<<<<|=======|>>>>>>>)(?:\s|$)")


def check_conflicts(paths: list[Path], ws: Path) -> None:
    """Stop with a plain-language message if any workspace YAML file has merge conflict markers."""
    bad = []
    for p in paths:
        if p.is_file() and CONFLICT_RE.search(p.read_text(encoding="utf-8", errors="replace")):
            bad.append(str(p.relative_to(ws)))
    if bad:
        files = ", ".join(bad)
        sys.exit(f"STOP: merge conflict markers (<<<<<<< / ======= / >>>>>>>) found in: {files}.\n"
                 "This happens after `pac copilot pull` when local and cloud files diverged.\n"
                 "Fix: resolve the conflicts in those files (or re-clone into a fresh folder with "
                 "`pac copilot clone`), then re-run apply_to_workspace.py.")


def comp_name(p: Path) -> str:
    n = re.sub(r"\.mcs\.ya?ml$", "", p.name)
    return re.sub(r"\.(topic|knowledge|action)$", "", n)


def trigger_of(path: Path):
    try:
        d = load_yaml(path.read_text(encoding="utf-8"))
        return (d.get("beginDialog") or {}).get("kind")
    except Exception:
        return None


def detect_suffix(folder: Path, kind_word: str, default: str) -> str:
    files = list(folder.glob("*.mcs.y*ml")) if folder.exists() else []
    if not files:
        return default
    sample = files[0].name
    if f".{kind_word}.mcs." in sample:
        return f".{kind_word}" + sample[sample.index(".mcs."):]
    return sample[sample.index(".mcs."):]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("overlay")
    ap.add_argument("workspace")
    ap.add_argument("--schema-name", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ov, ws = Path(a.overlay), Path(a.workspace)
    if not (ws / "agent.mcs.yml").exists() and not (ws / "agent.mcs.yaml").exists():
        sys.exit(f"{ws} does not look like an agent workspace (no agent.mcs.yml). Run pac copilot init/clone first.")
    # v1 generates CLASSIC agents (topics/ + AdaptiveDialog). New-experience CLI/harness agents
    # (pac copilot init --authoring-mode cli-copilot) use behaviors/ skills and a settings
    # `template: cliagent-...` marker; overlaying classic topics onto them would be wrong.
    for sname in ("settings.mcs.yml", "settings.mcs.yaml"):
        sp = ws / sname
        if sp.exists():
            m = re.search(r"(?im)^template:\s*['\"]?(cliagent-[^'\"\s#]*)", sp.read_text(encoding="utf-8"))
            if m:
                sys.exit(f"STOP: {ws} is a new-experience (CLI / harness) agent ({m.group(1)}). This factory "
                         "version generates classic agents only. Create the workspace with "
                         "`pac copilot init --authoring-mode classic` instead.")
    if (ws / "behaviors").is_dir():
        print("WARNING: workspace has a behaviors/ folder (new-experience agent skills). "
              "Classic topics will be added alongside; confirm this agent is a classic agent.")

    # Check for pac/git conflict markers before any YAML parsing
    ws_yaml = [p for p in ws.rglob("*.mcs.y*ml") if p.is_file() and ".mcs" not in p.parent.parts]
    check_conflicts(ws_yaml, ws)
    changes, renames = [], {}

    # 1. system topic mapping (generated name -> existing workspace file)
    ws_topics = ws / "topics"
    candidates = {}
    for f in sorted(ws_topics.glob("*.mcs.y*ml")) if ws_topics.exists() else []:
        trig = trigger_of(f)
        if trig in SYSTEM:
            candidates.setdefault(trig, []).append(f)
    # Default agents have two OnUnknownIntent topics: "Conversational boosting" (knowledge search)
    # and "Fallback". Replace the one that matches what the generated topic does.
    existing_by_trigger = {}
    for trig, files in candidates.items():
        pick = files[0]
        gen = next((g for g in (ov / "topics").glob("*.mcs.y*ml") if trigger_of(g) == trig), None)
        if gen and len(files) > 1:
            gen_searches = "SearchAndSummarizeContent" in gen.read_text(encoding="utf-8")
            match = [f for f in files if ("SearchAndSummarizeContent" in f.read_text(encoding="utf-8")) == gen_searches]
            pick = match[0] if match else files[0]
            others = ", ".join(f.name for f in files if f != pick)
            print(f"NOTE: {len(files)} existing {trig} topics; replacing {pick.name}, leaving {others} "
                  "(review it, or disable it in Copilot Studio if it now duplicates behaviour)")
        existing_by_trigger[trig] = pick
    topic_suffix = detect_suffix(ws_topics, "topic", ".mcs.yml")
    plan = []
    for f in sorted((ov / "topics").glob("*.mcs.y*ml")):
        trig = trigger_of(f)
        if trig in existing_by_trigger:
            dest = existing_by_trigger[trig]
            renames[f"{a.schema_name}.topic.{comp_name(f)}"] = f"{a.schema_name}.topic.{comp_name(dest)}"
            plan.append((f, dest, "replace system topic"))
        else:
            plan.append((f, ws_topics / (comp_name(f) + topic_suffix), "add topic"))
    for sub, word in (("knowledge", "knowledge"), ("actions", "action")):
        suffix = detect_suffix(ws / sub, word, f".{word}.mcs.yml" if word == "knowledge" else ".mcs.yml")
        for f in sorted((ov / sub).glob("*.mcs.y*ml")):
            plan.append((f, ws / sub / (comp_name(f) + suffix), f"add {word}"))
    for f in sorted((ov / "agents").rglob("*.mcs.y*ml")) if (ov / "agents").exists() else []:
        plan.append((f, ws / f.relative_to(ov), "add child agent"))

    def rewrite(text: str) -> str:
        for old, new in renames.items():
            text = re.sub(re.escape(old) + r"\b", new, text)
        return text

    for src, dest, what in plan:
        if dest.name in PROTECTED:
            continue
        changes.append(f"{what}: {dest.relative_to(ws)}")
        if not a.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(rewrite(src.read_text(encoding="utf-8")), encoding="utf-8")

    # 2. agent.mcs.yml merge
    agent_ws = ws / "agent.mcs.yml" if (ws / "agent.mcs.yml").exists() else ws / "agent.mcs.yaml"
    base = load_yaml(agent_ws.read_text(encoding="utf-8")) or {}
    gen = load_yaml((ov / "agent.mcs.yml").read_text(encoding="utf-8"))
    for k in AGENT_KEYS:
        if k in gen:
            if isinstance(gen[k], dict) and isinstance(base.get(k), dict):
                base[k] = {**base[k], **gen[k]}
            else:
                base[k] = gen[k]
            changes.append(f"agent.mcs.yml: set {k}")
    if isinstance(base.get("aISettings"), dict) and "modelNameHint" in base["aISettings"]:
        removed_hint = base["aISettings"].get("modelNameHint")
        if not a.dry_run:
            base["aISettings"].pop("modelNameHint", None)
        changes.append(f"agent.mcs.yml: remove inherited aISettings.modelNameHint ({removed_hint}; select model in Studio)")
    if not a.dry_run:
        shutil.copy2(agent_ws, agent_ws.with_suffix(agent_ws.suffix + ".bak"))
        agent_ws.write_text(dump_yaml(base), encoding="utf-8")

    print(("DRY RUN: " if a.dry_run else "") + f"{len(changes)} change(s)")
    for c in changes:
        print("  " + c)
    if renames:
        print("System topic references rewritten:")
        for o, n in renames.items():
            print(f"  {o} -> {n}")

    # 3. report stale workspace files not in the overlay
    planned_dests = {dest.resolve() for _, dest, _ in plan}
    stale_remove, stale_topics = [], []
    for sub in ("actions", "knowledge", "agents"):
        sub_dir = ws / sub
        if sub_dir.is_dir():
            for f in sorted(sub_dir.rglob("*.mcs.y*ml")):
                if f.resolve() not in planned_dests:
                    stale_remove.append(f)
    if ws_topics.is_dir():
        for f in sorted(ws_topics.glob("*.mcs.y*ml")):
            if f.resolve() not in planned_dests and trigger_of(f) not in SYSTEM:
                stale_topics.append(f)
    if stale_remove or stale_topics:
        print("\nSTALE FILES (in workspace, not in overlay):")
        for f in stale_remove:
            print(f"  [stale] {f.relative_to(ws)}  ->  Remove-Item '{f}' -Force")
        for f in stale_topics:
            print(f"  [review topic] {f.relative_to(ws)}  (keep if built-in default like Greeting/Search; remove if from an older build)")


if __name__ == "__main__":
    main()
