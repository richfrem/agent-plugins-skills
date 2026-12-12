#!/usr/bin/env python3
"""Validate a Copilot Studio agent folder (generated overlay, cloned workspace or example export).

Checks
  1. Schema      every *.mcs.yml / *.mcs.yaml file against Microsoft's YAML-authoring JSON schema
                 (assets/schema/bot.schema.yaml-authoring.json): kinds exist, properties allowed,
                 required properties present, types right.
  2. Ids         node ids unique within each file.
  3. Leftovers   no template placeholders (_REPLACE, <Placeholder>, TODO, [Add ...]).
  4. Power Fx    expressions start with '=', and only call functions Copilot Studio supports.
  5. References  BeginDialog targets, knowledge references and connection references resolve.

Usage
  python validate_agent.py <agent-folder> [--schema-name demo_MyAgent] [--json report.json] [--quiet]
Exit code 0 = no errors (warnings allowed), 1 = errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_lib import POWERFX_FUNCTIONS, load_yaml, schema  # noqa: E402

# Top-level component kinds -> schema definition names
ROOT_KINDS = {
    "GptComponentMetadata", "AdaptiveDialog", "TaskDialog", "KnowledgeSourceConfiguration",
    "AgentDialog", "GlobalVariableComponent",
}

# Keys that real workspaces carry but the authoring schema does not describe.
# Reported as warnings (not errors) so the check does not reject valid exports.
TOLERATED = {
    ("*", "mcs.metadata"): "workspace metadata block written by the VS Code extension / pac",
    ("GptComponentMetadata", "displayName"): "present in Microsoft's agent template; not in schema",
    ("IntentNoKind", "displayName"): "present in Microsoft's topic templates; not in schema",
    ("Intent", "displayName"): "present in Microsoft's topic templates; not in schema",
}

PLACEHOLDER_RE = re.compile(r"_REPLACE|<[A-Z][A-Za-z0-9 _-]{2,}>|\bTODO\b|\[Add [^\]]*\]")
FUNC_RE = re.compile(r"(?<![\w.])([A-Z][A-Za-z0-9]*)\s*\(")
EXPR_KEYS = {"condition", "triggerCondition", "validation"}


class SchemaValidator:
    def __init__(self):
        self.s = schema()
        self.defs = self.s["definitions"]

    # -- helpers -------------------------------------------------------------------------
    def resolve(self, node):
        seen = 0
        while isinstance(node, dict) and "$ref" in node and seen < 50:
            name = node["$ref"].split("/")[-1]
            node = dict(self.defs[name], __name__=name)
            seen += 1
        return node

    def branches(self, node):
        """Flatten nested oneOf/anyOf into a list of resolved leaf schemas."""
        node = self.resolve(node)
        alts = node.get("oneOf") or node.get("anyOf")
        if not alts:
            return [node]
        out = []
        for a in alts:
            out.extend(self.branches(a))
        return out

    @staticmethod
    def kind_of(sch):
        k = (sch.get("properties") or {}).get("kind")
        return k.get("const") if isinstance(k, dict) else None

    @staticmethod
    def type_ok(value, t):
        if t is None:
            return True
        types = t if isinstance(t, list) else [t]
        for tt in types:
            if tt == "string" and isinstance(value, str):
                return True
            if tt == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
                return True
            if tt == "integer" and isinstance(value, int) and not isinstance(value, bool):
                return True
            if tt == "boolean" and isinstance(value, bool):
                return True
            if tt == "array" and isinstance(value, list):
                return True
            if tt == "object" and isinstance(value, dict):
                return True
            if tt == "null" and value is None:
                return True
        return False

    # -- core ----------------------------------------------------------------------------
    def validate(self, value, sch, path, errors, warnings, depth=0):
        if depth > 60:
            return
        sch = self.resolve(sch)
        if "oneOf" in sch or "anyOf" in sch:
            self._validate_alternatives(value, sch, path, errors, warnings, depth)
            return
        if "const" in sch:
            if value != sch["const"]:
                errors.append(f"{path}: expected {sch['const']!r}, found {value!r}")
            return
        if "enum" in sch and value not in sch["enum"]:
            errors.append(f"{path}: {value!r} not one of {sch['enum'][:12]}")
            return
        if value is None and sch.get("type") not in (None, "null"):
            warnings.append(f"{path}: empty value (schema expects {sch.get('type')}); Copilot Studio usually accepts this")
            return
        if not self.type_ok(value, sch.get("type")):
            errors.append(f"{path}: expected {sch.get('type')}, found {type(value).__name__}")
            return
        if "pattern" in sch and isinstance(value, str) and not re.match(sch["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {sch['pattern']}")
            return
        if isinstance(value, dict) and ("properties" in sch or "additionalProperties" in sch):
            props = sch.get("properties") or {}
            def_name = sch.get("__name__", "")
            for req in sch.get("required") or []:
                if req not in value:
                    errors.append(f"{path}: missing required '{req}'" + (f" ({def_name})" if def_name else ""))
            addl = sch.get("additionalProperties", True)
            for k, v in value.items():
                if k in props:
                    self.validate(v, props[k], f"{path}.{k}", errors, warnings, depth + 1)
                elif isinstance(addl, dict):
                    self.validate(v, addl, f"{path}.{k}", errors, warnings, depth + 1)
                elif addl is False:
                    why = TOLERATED.get((def_name, k)) or TOLERATED.get(("*", k))
                    if why:
                        warnings.append(f"{path}.{k}: not in schema ({why})")
                    else:
                        allowed = ", ".join(sorted(p for p in props if p != "kind"))[:300]
                        errors.append(f"{path}: unknown property '{k}'" + (f" for {def_name}" if def_name else "") + f". Allowed: {allowed}")
        if isinstance(value, list) and "items" in sch:
            for i, item in enumerate(value):
                self.validate(item, sch["items"], f"{path}[{i}]", errors, warnings, depth + 1)

    def _validate_alternatives(self, value, sch, path, errors, warnings, depth):
        alts = self.branches(sch)
        if isinstance(value, dict) and "kind" in value:
            matching = [a for a in alts if self.kind_of(a) == value["kind"]]
            if not matching:
                allowed = sorted({self.kind_of(a) for a in alts if self.kind_of(a)})
                errors.append(f"{path}: kind '{value['kind']}' is not valid here. Valid kinds: {', '.join(allowed[:40])}"
                              + (" ..." if len(allowed) > 40 else ""))
                return
            alts = matching
        best = None
        for a in alts:
            e, w = [], []
            self.validate(value, a, path, e, w, depth + 1)
            if not e:
                warnings.extend(w)
                return
            if best is None or len(e) < len(best[0]):
                best = (e, w)
        if best:
            errors.extend(best[0])
            warnings.extend(best[1])

    def validate_component(self, doc, path):
        errors, warnings = [], []
        if not isinstance(doc, dict):
            return [f"{path}: file is not a YAML mapping"], warnings
        doc = dict(doc)
        if "mcs.metadata" in doc:
            md = doc.pop("mcs.metadata")
            if not isinstance(md, dict) or "componentName" not in md:
                warnings.append(f"{path}: mcs.metadata has no componentName")
        kind = doc.get("kind")
        if kind is None:
            return [f"{path}: no top-level 'kind'"], warnings
        if kind not in self.defs:
            return [f"{path}: unknown top-level kind '{kind}'"], warnings
        if kind not in ROOT_KINDS:
            warnings.append(f"{path}: unusual top-level kind '{kind}'")
        self.validate(doc, {"$ref": f"#/definitions/{kind}"}, kind, errors, warnings)
        return errors, warnings


# ------------------------------------------------------------------------------------------
# Non-schema checks
# ------------------------------------------------------------------------------------------

def walk(obj, path=""):
    if isinstance(obj, dict):
        yield path, obj
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


def strings(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from strings(v, f"{path}[{i}]")


def extra_checks(doc, errors, warnings, refs):
    ids = {}
    for p, node in walk(doc):
        nid = node.get("id")
        if isinstance(nid, str) and nid != "main":
            if nid in ids:
                errors.append(f"duplicate id '{nid}' at {p} (first at {ids[nid]})")
            ids[nid] = p
        if node.get("kind") == "BeginDialog" and isinstance(node.get("dialog"), str):
            refs["dialogs"].append((p, node["dialog"]))
        if node.get("kind") == "SearchSpecificKnowledgeSources":
            for ks in node.get("knowledgeSources") or []:
                refs["knowledge"].append((p, ks))
        cr = node.get("connectionReference")
        if isinstance(cr, str):
            refs["connections"].append((p, cr))
        for key in EXPR_KEYS:
            v = node.get(key)
            if isinstance(v, str) and not v.startswith("="):
                errors.append(f"{p}.{key}: Power Fx expression must start with '=' (found {v[:40]!r})")
    for p, s in strings(doc):
        if p.endswith("mcs.metadata.description"):
            continue
        m = PLACEHOLDER_RE.search(s)
        if m:
            errors.append(f"{p}: leftover placeholder {m.group(0)!r}")
        if s.startswith("="):
            for fn in FUNC_RE.findall(s):
                if fn not in POWERFX_FUNCTIONS:
                    errors.append(f"{p}: Power Fx function '{fn}' is not supported in Copilot Studio")


def component_files(folder: Path):
    for f in sorted(folder.rglob("*")):
        if f.is_file() and re.search(r"\.mcs\.ya?ml$", f.name) and ".mcs" not in f.parent.parts:
            yield f


def topic_schema_suffix(f: Path) -> str:
    name = re.sub(r"\.mcs\.ya?ml$", "", f.name)
    return re.sub(r"\.topic$", "", name)


def validate_folder(folder: Path, schema_name: str | None = None):
    v = SchemaValidator()
    report = {"folder": str(folder), "files": {}, "errors": 0, "warnings": 0}
    refs = {"dialogs": [], "knowledge": [], "connections": []}
    topics, knowledge = set(), set()
    conn_names = set()
    for f in component_files(folder):
        rel = f.relative_to(folder).as_posix()
        try:
            doc = load_yaml(f.read_text(encoding="utf-8"))
        except Exception as e:  # YAML syntax
            report["files"][rel] = {"errors": [f"YAML syntax error: {e}"], "warnings": []}
            continue
        if rel.startswith("topics/"):
            topics.add(topic_schema_suffix(f))
        if rel.startswith("knowledge/"):
            knowledge.add(topic_schema_suffix(f).replace(".knowledge", ""))
        if f.name.startswith("connectionreferences"):
            for _, s in strings(doc):
                conn_names.add(s)
            report["files"][rel] = {"errors": [], "warnings": ["not schema-checked (workspace file)"]}
            continue
        if f.name.startswith("settings.") or (isinstance(doc, dict) and "kind" not in doc):
            report["files"][rel] = {"errors": [], "warnings": ["not schema-checked (settings/workspace file)"]}
            continue
        errors, warnings = v.validate_component(doc, rel)
        extra_checks(doc, errors, warnings, refs)
        report["files"][rel] = {"kind": (doc or {}).get("kind"), "errors": errors, "warnings": warnings}

    cross = {"errors": [], "warnings": []}
    for p, d in refs["dialogs"]:
        target = d.split(".topic.")[-1] if ".topic." in d else None
        if target and target not in topics:
            cross["errors"].append(f"{p}: BeginDialog target '{d}' has no matching topic file")
        if schema_name and ".topic." in d and not d.startswith(schema_name + "."):
            cross["warnings"].append(f"{p}: '{d}' does not use agent schema name '{schema_name}'")
    for p, k in refs["knowledge"]:
        target = k.split(".knowledge.")[-1] if ".knowledge." in k else k
        if knowledge and target not in knowledge:
            cross["warnings"].append(f"{p}: knowledge reference '{k}' has no matching knowledge file")
    for p, c in refs["connections"]:
        if conn_names and c not in conn_names:
            cross["warnings"].append(f"{p}: connection reference '{c}' not in connectionreferences file")
        elif not conn_names:
            cross["warnings"].append(f"{p}: connection reference '{c}' must exist in the target environment")
    report["files"]["(cross-file)"] = cross
    for r in report["files"].values():
        report["errors"] += len(r["errors"])
        report["warnings"] += len(r["warnings"])
    return report


def to_markdown(report) -> str:
    lines = [f"# Validation report", "", f"Folder: `{report['folder']}`", "",
             f"**{report['errors']} error(s), {report['warnings']} warning(s)**", ""]
    for f, r in report["files"].items():
        status = "PASS" if not r["errors"] else "FAIL"
        lines.append(f"## {f} — {status}")
        for e in r["errors"]:
            lines.append(f"- ERROR: {e}")
        for w in r["warnings"]:
            lines.append(f"- warning: {w}")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--schema-name")
    ap.add_argument("--json")
    ap.add_argument("--markdown")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    rep = validate_folder(Path(a.folder), a.schema_name)
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=2))
    md = to_markdown(rep)
    if a.markdown:
        Path(a.markdown).write_text(md)
    if not a.quiet:
        print(md)
    else:
        print(f"{rep['errors']} error(s), {rep['warnings']} warning(s)")
    sys.exit(1 if rep["errors"] else 0)


if __name__ == "__main__":
    main()
