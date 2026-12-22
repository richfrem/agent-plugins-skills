"""Exporting refreshes an existing vector index and never fails because of it."""

from pathlib import Path
from types import SimpleNamespace

import export_ontology_graph as exporter
import pytest


@pytest.fixture
def area(tmp_path: Path) -> Path:
    (tmp_path / "ontology-area.yaml").write_text("id: demo\npaths: {graph: graph.json}\n")
    (tmp_path / "outputs" / "search").mkdir(parents=True)
    return tmp_path


def _call(area: Path, out: str = "graph.json") -> str | None:
    return exporter._refresh_search_index(str(area / "ontology-area.yaml"), area / out)


def test_no_index_means_no_work(area: Path, monkeypatch) -> None:
    monkeypatch.setattr(exporter.subprocess, "run", lambda *a, **k: pytest.fail("must not run"))
    assert _call(area) is None


def test_existing_index_is_refreshed_only_for_the_area_graph(area: Path, monkeypatch) -> None:
    (area / "outputs" / "search" / "claims.npz").write_bytes(b"x")
    calls = []
    monkeypatch.setattr(exporter.subprocess, "run", lambda cmd, **k: calls.append(cmd) or SimpleNamespace(returncode=0, stderr=""))
    assert _call(area, "other.json") is None and not calls
    assert _call(area) == "refreshed" and "semantic_index.py" in calls[0][1]


def test_failed_refresh_is_reported_not_raised(area: Path, monkeypatch) -> None:
    (area / "outputs" / "search" / "claims.npz").write_bytes(b"x")
    monkeypatch.setattr(exporter.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stderr="ERROR: no packages"))
    assert "keyword search will be used: ERROR: no packages" in _call(area)
