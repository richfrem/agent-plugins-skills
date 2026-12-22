"""Frozen consumer for the ce228750 synthetic graphs. No producer imports."""
import json
from pathlib import Path


def read(path: Path, baseline: Path) -> dict:
    """Compare every type, key, ordered item and value before following links."""
    def match(old, new):
        if type(old) is not type(new):
            raise ValueError("type changed")
        if isinstance(old, dict):
            if old.keys() != new.keys():
                raise ValueError("field changed")
            for key in old:
                match(old[key], new[key])
        elif isinstance(old, list):
            for a, b in zip(old, new, strict=True):
                match(a, b)
        elif old != new:
            raise ValueError("value or order changed")

    graph = json.loads(path.read_bytes())
    match(json.loads(baseline.read_bytes()), graph)
    nodes = {node["id"] for node in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]) or any(
        edge[k] not in nodes for edge in graph["edges"] for k in ("source", "target")
    ):
        raise ValueError("broken graph")
    return graph
