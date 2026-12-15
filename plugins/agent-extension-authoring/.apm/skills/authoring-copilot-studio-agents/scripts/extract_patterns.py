#!/usr/bin/env python3
"""Learn from real agents: read one or more cloned/exported Copilot Studio agent folders and
report how your team builds agents. Optionally reverse-engineer a starter design file.

    python extract_patterns.py <agent-folder> [<agent-folder> ...] --report patterns.md [--json patterns.json]
    python extract_patterns.py <agent-folder> --to-design starter.design.yaml

Inputs: folders from `pac copilot clone`, the VS Code extension's Clone agent, or an unzipped export
that contains *.mcs.yml files. (A solution .zip without .mcs.yml files is not readable here:
ask for a clone instead.)

Report covers
  * file layout and naming conventions (suffixes, metadata style: mcs.metadata vs # Name comments)
  * schema prefix(es), orchestration settings, instruction structure (headings, length)
  * topic triggers, action kinds, entities, Power Fx functions actually used
  * knowledge source kinds and sites, connectors / operations / auth mode
  * SCHEMA DRIFT: anything in the examples that the bundled schema rejects (means the schema
    in assets/schema is out of date, or the export uses newer features: update before relying on it)
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_lib import dump_yaml, load_yaml  # noqa: E402
from validate_agent import FUNC_RE, SchemaValidator, component_files, strings, walk  # noqa: E402

TRIGGER_TO_DESIGN = {"OnRecognizedIntent": "intent", "OnConversationStart": "start", "OnUnknownIntent": "fallback",
                     "OnEscalate": "escalate", "OnError": "error", "OnSignIn": "signin", "OnRedirect": "redirect"}
ENTITY_TO_TYPE = {"StringPrebuiltEntity": "text", "NumberPrebuiltEntity": "number", "BooleanPrebuiltEntity": "boolean",
                  "DateTimePrebuiltEntity": "date", "EmailPrebuiltEntity": "email", "EMailPrebuiltEntity": "email"}


def analyse(folders):
    v = SchemaValidator()
    c = collections.defaultdict(collections.Counter)
    drift, agents = [], []
    for folder in folders:
        folder = Path(folder)
        info = {"folder": str(folder), "files": 0}
        for f in component_files(folder):
            rel = f.relative_to(folder).as_posix()
            info["files"] += 1
            c["suffix"][re.sub(r"^[^.]*", "", f.name)] += 1
            c["folder"][rel.split("/")[0] if "/" in rel else "(root)"] += 1
            raw = f.read_text(encoding="utf-8", errors="replace")
            c["metadata_style"]["mcs.metadata" if "mcs.metadata:" in raw else "# Name comment" if raw.lstrip().startswith("# Name") else "none"] += 1
            try:
                doc = load_yaml(raw)
            except Exception as e:
                drift.append(f"{folder.name}/{rel}: YAML error {e}")
                continue
            if not isinstance(doc, dict):
                continue
            kind = doc.get("kind")
            c["component_kind"][kind or "(no kind)"] += 1
            if f.name.startswith("settings"):
                for k, val in doc.items():
                    if not isinstance(val, (dict, list)):
                        c["settings"][f"{k}={val}"] += 1
                continue
            if kind is None:
                continue
            for p, node in walk(doc):
                k = node.get("kind")
                if k:
                    c["node_kind"][k] += 1
                if "entity" in node:
                    e = node["entity"]
                    c["entity"][e if isinstance(e, str) else e.get("kind", "?")] += 1
                if node.get("kind") in ("SharePointSearchSource", "SharePointKnowledgeSource", "PublicSiteSearchSource"):
                    c["knowledge_site"][f"{node['kind']}: {node.get('site') or node.get('siteUrl')}"] += 1
                if node.get("operationId"):
                    c["connector_op"][f"{node.get('connectionReference')} / {node['operationId']}"] += 1
                    mode = (node.get("connectionProperties") or {}).get("mode")
                    if mode:
                        c["auth_mode"][mode] += 1
                if isinstance(node.get("dialog"), str):
                    m = re.match(r"([A-Za-z0-9]+_[A-Za-z0-9]+)\.", node["dialog"])
                    if m:
                        c["schema_prefix"][m.group(1)] += 1
            bd = doc.get("beginDialog") or {}
            if bd.get("kind"):
                c["trigger"][bd["kind"]] += 1
            for p, s in strings(doc):
                if s.startswith("="):
                    for fn in FUNC_RE.findall(s):
                        c["powerfx"][fn] += 1
            if kind == "GptComponentMetadata":
                ins = doc.get("instructions") or ""
                c["instruction_length"][len(ins) // 500 * 500] += 1
                for h in re.findall(r"^\s*(?:#+\s*)?([A-Z][A-Za-z /&]{2,40}):?\s*$", ins, re.M):
                    c["instruction_heading"][h.strip()] += 1
                for k in doc:
                    c["agent_keys"][k] += 1
            errors, _ = v.validate_component(doc, rel)
            for e in errors:
                drift.append(f"{folder.name}/{e}")
        agents.append(info)
    return {"agents": agents, "counts": {k: dict(v.most_common()) for k, v in c.items()}, "schema_drift": drift}


def report_md(res) -> str:
    out = ["# Patterns found in example agents", ""]
    out.append("| Agent folder | Component files |\n|---|---|")
    for a in res["agents"]:
        out.append(f"| {a['folder']} | {a['files']} |")
    titles = {
        "folder": "Folders", "suffix": "File name suffixes", "metadata_style": "Metadata style",
        "component_kind": "Component kinds", "trigger": "Topic triggers", "node_kind": "Node kinds used",
        "entity": "Question entities", "powerfx": "Power Fx functions used", "knowledge_site": "Knowledge sources",
        "connector_op": "Connector operations", "auth_mode": "Connection auth mode", "schema_prefix": "Schema prefixes",
        "settings": "Settings values", "agent_keys": "agent.mcs.yml keys", "instruction_heading": "Instruction headings",
        "instruction_length": "Instruction length (chars, bucketed)",
    }
    for key, title in titles.items():
        data = res["counts"].get(key)
        if not data:
            continue
        out += ["", f"## {title}", "", "| Value | Count |", "|---|---|"]
        for val, n in list(data.items())[:40]:
            out.append(f"| `{val}` | {n} |")
    out += ["", "## Schema drift", ""]
    if res["schema_drift"]:
        out.append("The bundled schema rejects the following in the examples. Either the examples use newer "
                   "features or the schema in assets/schema is stale. Update the schema before generating.")
        out += [f"- {d}" for d in res["schema_drift"][:200]]
    else:
        out.append("None: every example file passes the bundled schema.")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------
# Reverse-engineer a design (best effort; unknown nodes kept verbatim as `raw` steps)
# ------------------------------------------------------------------------------------------

def actions_to_steps(actions):
    steps = []
    for a in actions or []:
        k = a.get("kind")
        if k == "SendActivity":
            act = a.get("activity")
            txt = act if isinstance(act, str) else (act or {}).get("text") or []
            steps.append({"say": txt if isinstance(txt, str) else (txt[0] if len(txt) == 1 else txt)})
        elif k == "Question":
            ent = a.get("entity")
            step = {"var": str(a.get("variable", "")).replace("init:", "").replace("Topic.", ""),
                    "prompt": a.get("prompt") if isinstance(a.get("prompt"), str) else json.dumps(a.get("prompt"))}
            if isinstance(ent, dict) and (ent.get("definition") or {}).get("kind") == "ClosedListEntity":
                step["type"] = "choice"
                step["options"] = [i.get("displayName") or i.get("id") for i in ent["definition"].get("items", [])]
            else:
                step["type"] = ENTITY_TO_TYPE.get(ent if isinstance(ent, str) else "", "text")
            steps.append({"ask": step})
        elif k == "ConditionGroup":
            b = {"cases": [{"when": c.get("condition"), "steps": actions_to_steps(c.get("actions"))}
                           for c in a.get("conditions") or []]}
            if a.get("elseActions"):
                b["else"] = actions_to_steps(a["elseActions"])
            steps.append({"branch": b})
        elif k == "SearchAndSummarizeContent":
            s = {"var": str(a.get("variable", "Answer")).replace("init:", "").replace("Topic.", "")}
            if a.get("userInput") not in (None, "=System.Activity.Text"):
                s["query"] = a["userInput"]
            if a.get("additionalInstructions"):
                s["instructions"] = a["additionalInstructions"]
            steps.append({"search": s})
        elif k == "BeginDialog" and ".topic." in str(a.get("dialog")):
            steps.append({"goto": str(a["dialog"]).split(".topic.")[-1]})
        elif k == "EndDialog":
            steps.append({"end": True})
        elif k == "EndConversation":
            steps.append({"end_conversation": True})
        else:
            steps.append({"raw": a})
    return steps


def to_design(folder: Path) -> dict:
    design = {"agent": {}, "knowledge": [], "tools": [], "topics": [], "system_topics": {
        "greeting": False, "fallback": False, "escalate": False, "error": False}, "tests": []}
    conversion_notes: list[str] = []
    settings_path = next((folder / n for n in ("settings.mcs.yml", "settings.mcs.yaml") if (folder / n).exists()), None)
    settings_doc = load_yaml(settings_path.read_text(encoding="utf-8")) if settings_path else None
    is_new_harness = isinstance(settings_doc, dict) and str(settings_doc.get("template", "")).startswith("cliagent-")

    for f in component_files(folder):
        rel = f.relative_to(folder).as_posix()
        doc = load_yaml(f.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            continue
        md = doc.get("mcs.metadata") or {}
        name = md.get("componentName") or re.sub(r"\..*$", "", f.name)
        kind = doc.get("kind")
        if kind == "GptComponentMetadata" and "/" not in rel:
            design["agent"] = {"name": doc.get("displayName") or name, "publisher_prefix": "[Add prefix]",
                               "description": md.get("description", ""),
                               "instructions": doc.get("instructions", ""),
                               "conversation_starters": [{"title": s.get("title"), "text": s.get("text")}
                                                         for s in doc.get("conversationStarters") or []]}
        elif kind == "KnowledgeSourceConfiguration":
            src = doc.get("source") or {}
            skind = src.get("kind")
            if skind in ("SharePointSearchSource", "SharePointKnowledgeSource"):
                url = src.get("site") or src.get("siteUrl")
                if url:
                    design["knowledge"].append({"name": name, "type": "sharepoint",
                                                "url": url, "description": md.get("description", "")})
                else:
                    conversion_notes.append(f"Knowledge '{name}' ({skind}) skipped: missing site/siteUrl.")
            elif skind == "PublicSiteSearchSource" and src.get("site"):
                design["knowledge"].append({"name": name, "type": "website",
                                            "url": src.get("site"), "description": md.get("description", "")})
            else:
                url = src.get("site") or src.get("siteUrl")
                if url:
                    design["knowledge"].append({"name": name, "type": "website",
                                                "url": url, "description": md.get("description", "")})
                else:
                    conversion_notes.append(f"Knowledge '{name}' ({skind or 'unknown'}) has no standard URL and was skipped.")
        elif kind == "TaskDialog" and (doc.get("action") or {}).get("kind") == "InvokeConnectorTaskAction":
            act = doc["action"]
            design["tools"].append({"name": doc.get("modelDisplayName") or name, "description": doc.get("modelDescription", ""),
                                    "connection_reference": act.get("connectionReference"), "operation_id": act.get("operationId"),
                                    "auth": (act.get("connectionProperties") or {}).get("mode", "Invoker"),
                                    "inputs": [{"name": i.get("propertyName"), **({"fixed": i.get("value")} if i.get("kind") == "ManualTaskInput" else {"description": i.get("description", "")})}
                                               for i in doc.get("inputs") or []],
                                    "outputs": [o.get("propertyName") for o in doc.get("outputs") or []]})
        elif kind == "InlineAgentSkill" or rel.startswith("behaviors/"):
            conversion_notes.append(f"Skill '{name}' ({rel}) has no standard-harness equivalent; rebuild as a topic or Studio tool if needed.")
        elif rel.startswith("capabilities/tools/") or "iqCapability" in f.name or "WorkIQ" in f.name:
            conversion_notes.append(f"New-harness tool '{name}' ({rel}) has no standard-harness equivalent and was skipped.")
        elif kind == "AdaptiveDialog":
            bd = doc.get("beginDialog") or {}
            trig = TRIGGER_TO_DESIGN.get(bd.get("kind"))
            if not trig:
                continue
            t = {"name": name, "trigger": trig}
            if doc.get("modelDescription"):
                t["description"] = doc["modelDescription"]
            phrases = ((bd.get("intent") or {}).get("triggerQueries")) or []
            if phrases:
                t["phrases"] = phrases
            t["steps"] = actions_to_steps(bd.get("actions"))
            t["_stem"] = re.sub(r"\.(topic\.)?mcs\.ya?ml$", "", f.name)
            design["topics"].append(t)

    if not design["agent"] and isinstance(settings_doc, dict):
        cfg = settings_doc.get("configuration") or {}
        as_cfg = cfg.get("agentSettings") or {}
        segs = (as_cfg.get("instructions") or {}).get("segments") or []
        instr = "\n\n".join(str(s.get("value", "")).strip() for s in segs if isinstance(s, dict) and s.get("value"))
        web = bool((as_cfg.get("web") or {}).get("enableWebSearch", False))
        design["agent"] = {
            "name": settings_doc.get("displayName") or folder.name,
            "publisher_prefix": "[Add prefix]",
            "harness": "standard",
            "description": settings_doc.get("displayName") or folder.name,
            "use_general_knowledge": False,
            "web_browsing": web,
            "instructions": instr or f"You are {settings_doc.get('displayName') or folder.name}.",
        }
        if is_new_harness:
            design["system_topics"] = {"greeting": True, "fallback": "search" if design["knowledge"] else "rephrase",
                                       "escalate": {"mode": "message"}, "error": True}
            conversion_notes.insert(0, f"Converted from new-harness ({settings_doc.get('template')}) to standard harness.")
    if conversion_notes:
        design.setdefault("guardrails", {})["conversion_notes"] = " | ".join(conversion_notes)
    # goto targets are file stems (schema names); the design refers to topics by display name
    stem_to_name = {t.pop("_stem"): t["name"] for t in design["topics"]}

    def fix(steps):
        for st in steps or []:
            if isinstance(st, dict):
                if "goto" in st:
                    st["goto"] = stem_to_name.get(st["goto"], st["goto"])
                if "branch" in st:
                    for c in st["branch"].get("cases") or []:
                        fix(c.get("steps"))
                    fix(st["branch"].get("else"))
    for t in design["topics"]:
        fix(t["steps"])
    return design


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--report")
    ap.add_argument("--json")
    ap.add_argument("--to-design")
    a = ap.parse_args()
    if a.to_design:
        Path(a.to_design).write_text(dump_yaml(to_design(Path(a.folders[0]))), encoding="utf-8")
        print(f"wrote {a.to_design}")
    res = analyse(a.folders)
    md = report_md(res)
    if a.report:
        Path(a.report).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=2), encoding="utf-8")
    if not a.report:
        print(md)
    else:
        print(f"wrote {a.report}  ({len(res['schema_drift'])} schema drift finding(s))")


if __name__ == "__main__":
    main()
