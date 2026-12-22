"""Purpose: Prepare the report's shared educational text for a separate search profile.

Key Input Dependencies: graph overview, local constants and the Python standard library.
No assertions, saved answers, operational data or area-specific overrides are exported.
"""
import json
import os
import tempfile
from pathlib import Path

from constants import LEARNING_FIELDS, LEARNING_GROUP, LEARNING_PREFIX, LEARNING_RELATIVE


def learning_text(graph: dict) -> str:
    """Project only the permitted fields from the common learning cards."""
    learning = graph.get("overview", {}).get("learning") or {}
    if learning.get("area_override") or not learning.get("meta_resource"):
        return ""
    menus = {menu["id"]: menu for menu in learning["menus"]}
    lines = []
    for node in learning["nodes"]:
        menu = menus[node["menu_id"]]
        labels = [menu["label"]]
        if menu.get("parent_id"):
            labels.insert(0, menus[menu["parent_id"]]["label"])
        text = " ".join([*labels, *(node[key] for key in LEARNING_FIELDS), *node.get("key_terms", [])])
        lines.append(json.dumps(dict(id=LEARNING_PREFIX + node["id"], text=text, group=LEARNING_GROUP)))
    return "".join(line + "\n" for line in lines)


def publish_learning(area: Path, graph: dict, enable: bool) -> str | None:
    """Create on opt-in and refresh an existing owned projection on publication."""
    path = area / LEARNING_RELATIVE
    if not enable and not path.is_file():
        return None
    if path.resolve() != path or not area.is_absolute():
        raise ValueError("Learning output must be a local path without symlinks")
    text = learning_text(graph)
    if path.is_file():
        old = path.read_text(encoding="utf-8")
        if old == text:
            return "unchanged" if text else "disabled"
        for line in old.splitlines():
            item = json.loads(line)
            if item.get("group") != LEARNING_GROUP or not item["id"].startswith(LEARNING_PREFIX):
                raise ValueError("Learning output already belongs to another collection")
    if not text and not path.exists():
        return "disabled"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(text.encode())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return "sync_required" if text else "disabled"


def learning_handoff(area: Path, graph: dict) -> dict | None:
    """Only identify an optional collection when it exactly matches the visible report."""
    path = area / LEARNING_RELATIVE
    if not path.is_file() or path.resolve() != path:
        return None
    try:
        expected = learning_text(graph)
        if expected and path.read_text(encoding="utf-8") == expected:
            return dict(records=str(path), group=LEARNING_GROUP, evidence=False)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None
