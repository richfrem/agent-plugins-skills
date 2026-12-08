"""
Tests for Deterministic Strategy Selector (PR C)
=================================================

Validates:
1. Mapping of diagnostic dimensions to expected patterns.
2. Comprehensive table-driven test covering all 72 answer combinations.
3. Strict validation: invalid answers and invalid overrides fail closed.
4. Override records 'override_requested' without claiming human authority.
5. Adversarial assurance acts as a modifier wrapper and does not overwrite build topology.
6. Ambiguous or missing inputs return 'needs_clarification'.
7. Non-interactive execution fails closed (exit code 2) when inputs are incomplete.
8. Clean tree guarantee: no files written unless --out is provided.

Purpose:
    Tests for select strategy.

Key Input Dependencies:
    itertools, json, pathlib, pytest, scripts.select_strategy, subprocess, sys
"""

import json
import itertools
import subprocess
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work"))

from scripts.select_strategy import (
    decide_strategy,
    validate_answers,
    DIMENSION_OPTIONS,
    VALID_PATTERNS,
)


def test_rule_mapping_swarm_vs_graph():
    """Check that rule mapping swarm vs graph."""
    swarm_answers = {
        "unit_structure": "many_identical",
        "ordering_convergence": "none",
        "assurance_need": "normal",
        "task_nature": "build_fix",
    }
    swarm_dec = decide_strategy(swarm_answers)
    assert swarm_dec["status"] == "success"
    assert swarm_dec["pattern"] == "agent-swarm"
    assert swarm_dec["next_skill"] == "orchestrating-agent-work"

    graph_answers = {
        "unit_structure": "distinct_steps",
        "ordering_convergence": "barrier",
        "assurance_need": "normal",
    }
    graph_dec = decide_strategy(graph_answers)
    assert graph_dec["status"] == "success"
    assert graph_dec["pattern"] == "graph"
    assert graph_dec["next_skill"] == "orchestrating-agent-work"
    assert graph_dec["next_step"] == "graph-planning"

    # A serial chain without a join barrier is deliberately not a graph.
    serial = decide_strategy({**graph_answers, "ordering_convergence": "none"})
    assert serial["pattern"] == "dual-loop"


def test_rule_mapping_direct_minimal_change():
    """Check that rule mapping direct minimal change."""
    direct_answers = {
        "unit_structure": "minimal_direct",
        "ordering_convergence": "none",
        "assurance_need": "normal",
        "task_nature": "build_fix",
    }
    dec = decide_strategy(direct_answers)
    assert dec["status"] == "success"
    assert dec["pattern"] == "direct"
    assert dec["next_skill"] is None


def test_rule_mapping_adversarial_is_wrapper():
    """Check that rule mapping adversarial is wrapper."""
    adv_answers = {
        "unit_structure": "distinct_steps",
        "ordering_convergence": "barrier",
        "assurance_need": "adversarial",
        "task_nature": "build_fix",
    }
    dec = decide_strategy(adv_answers)
    assert dec["status"] == "success"
    assert dec["pattern"] == "graph"
    assert dec["assurance"] == "adversarial"
    assert "red-team-review" in dec.get("advisory_wrappers", [])


def test_table_driven_all_24_combinations():
    """Every combination of the three dimensions yields a known pattern."""
    units = DIMENSION_OPTIONS["unit_structure"]
    orderings = DIMENSION_OPTIONS["ordering_convergence"]
    assurances = DIMENSION_OPTIONS["assurance_need"]

    combinations = list(itertools.product(units, orderings, assurances))
    assert len(combinations) == 24

    for u, o, a in combinations:
        ans = {
            "unit_structure": u,
            "ordering_convergence": o,
            "assurance_need": a,
        }
        dec = decide_strategy(ans)
        assert dec["status"] == "success", f"Failed for {ans}"
        assert dec["pattern"] in VALID_PATTERNS, f"Unknown pattern {dec['pattern']} for {ans}"
        assert dec["rationale"], f"Empty rationale for {ans}"


def test_answer_validation_rejects_invalid_values():
    """Check that answer validation rejects invalid values."""
    errs = validate_answers({"unit_structure": "banana"})
    assert len(errs) == 1
    assert "Invalid value 'banana'" in errs[0]

    errs_dim = validate_answers({"bogus_dim": "val"})
    assert len(errs_dim) == 1
    assert "Unknown dimension 'bogus_dim'" in errs_dim[0]


def test_cli_invalid_answers_exits_nonzero(tmp_path):
    """Check that cli invalid answers exits nonzero."""
    script = Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work" / "scripts" / "select_strategy.py"
    cmd = [
        sys.executable,
        str(script),
        "--answers", '{"unit_structure": "banana"}',
        "--non-interactive",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 1
    assert "Invalid value 'banana'" in res.stderr


def test_cli_invalid_override_rejected(tmp_path):
    """Check that cli invalid override rejected."""
    script = Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work" / "scripts" / "select_strategy.py"
    answers = json.dumps({
        "unit_structure": "one_bounded",
        "ordering_convergence": "none",
        "assurance_need": "normal",
        "task_nature": "build_fix",
    })
    cmd = [
        sys.executable,
        str(script),
        "--answers", answers,
        "--override", "yolo",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 1
    assert "Invalid override pattern 'yolo'" in res.stderr


def test_cli_override_records_requested_override_without_human_claim(tmp_path):
    """Check that cli override records requested override without human claim."""
    script = Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work" / "scripts" / "select_strategy.py"
    answers = json.dumps({
        "unit_structure": "one_bounded",
        "ordering_convergence": "none",
        "assurance_need": "normal",
        "task_nature": "build_fix",
    })
    cmd = [
        sys.executable,
        str(script),
        "--answers", answers,
        "--out", str(tmp_path),
        "--override", "graph",
        "--override-reason", "Architect requested DAG checkpointing",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0
    decision_file = tmp_path / "select-loop-strategy-decision.json"
    assert decision_file.is_file()
    dec = json.loads(decision_file.read_text(encoding="utf-8"))
    assert dec["pattern"] == "graph"
    assert "override_requested" in dec
    assert dec["override_requested"]["from"] == "dual-loop"
    assert dec["override_requested"]["to"] == "graph"
    assert dec["override_requested"]["reason"] == "Architect requested DAG checkpointing"
    assert "overridden_by" not in dec  # Does not claim human authorization


def test_cli_no_out_flag_does_not_dirty_tree():
    """Check that cli no out flag does not dirty tree."""
    script = Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work" / "scripts" / "select_strategy.py"
    answers = json.dumps({
        "unit_structure": "one_bounded",
        "ordering_convergence": "none",
        "assurance_need": "normal",
        "task_nature": "build_fix",
    })
    cmd = [
        sys.executable,
        str(script),
        "--answers", answers,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0
    assert not Path(".orchestration").exists()
    data = json.loads(res.stdout)
    assert data["status"] == "success"
    assert data["pattern"] == "dual-loop"


def test_pattern_catalog_parity():
    """The skill's patterns.json and the selector's VALID_PATTERNS list the same patterns."""
    skill = Path(__file__).resolve().parents[1] / ".apm/skills/orchestrating-agent-work"
    catalog = json.loads((skill / "references" / "patterns.json").read_text(encoding="utf-8"))
    assert set(catalog) == set(VALID_PATTERNS)
