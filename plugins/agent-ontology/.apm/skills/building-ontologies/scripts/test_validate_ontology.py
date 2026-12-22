"""
Purpose:
    Regression and acceptance test suite for building-ontologies PR 1:
    structural/type validation, duplicate YAML key handling (exit 2 + JSON),
    identifier restrictions, guard operands and fail-closed missing-value rules,
    same-entity guard preconditions, cancellation guards, `--require-review` vs
    `--check-promotion`, isolated rejections, and transitive rejected dependencies.

Key Input Dependencies:
    - validate_ontology.py, yaml_loader.py, promotion.py, constants.py in this folder.
    - ../assets/ontology-template.yaml.
    - PyYAML (`requirements.txt`) and pytest.

Usage:
    python3 -m pytest plugins/agent-ontology/.apm/skills/building-ontologies/scripts/test_validate_ontology.py -q

Index:
    _load_template                     load a fresh deep copy of the template YAML
    _make_reviewed_doc                 populate valid evidence and human review outcomes
    _run_cli                           invoke validate_ontology.py via subprocess
    test_template_draft_baseline       stock template exits 0 with placeholder warnings
    test_wrong_section_types_fail      non-dict semantic/kinetic fail with exit 1
    test_list_cq_id_no_traceback       list-valued CQ id returns structured error
    test_identifier_separator_rejected separator characters in ids fail validation
    test_duplicate_ids_rejected        duplicate action/metric/axiom/attribute ids fail
    test_guard_operand_validation      bad counts, lists, regex and ranges fail
    test_missing_value_guard_rules     value ops require min_count>=1; max_count:0 ok
    test_precondition_scope_enforced   invariant or cross-entity guard fails
    test_non_boolean_approval_required string "false" fails as boolean type error
    test_cancellation_guards_both_present template cancel_order checks fulfilment & refund
    test_duplicate_yaml_key_exit_2_json duplicate YAML key returns exit 2 and valid JSON
    test_unreadable_file_exit_2_json   missing file returns exit 2 and valid JSON
    test_require_review_vs_promotion   --require-review omits promotion key and allows rejected
    test_isolated_rejected_item_passes isolated rejected metric is omitted cleanly
    test_rejected_guard_blocks_action  rejected G-PAID-BEFORE-SHIP blocks ship_order
    test_transitive_attr_rejection     rejected payment_status blocks guard and action
    test_rejected_axiom_endpoint       rejected Customer blocks retained AX-1
    test_placeholder_evidence_blocks_promotion placeholder evidence fails promotion
    test_unreviewed_item_blocks_promotion unreviewed element fails promotion
    test_malformed_scalar_fields_no_traceback list axiom kind, dict initial, list transition from
    test_sequence_yaml_key_exit_2_json unhashable YAML sequence key returns exit 2 JSON
    test_invalid_utf8_exit_2_json      invalid UTF-8 bytes return exit 2 JSON
    test_missing_status_blocks_promotion missing status on retained action fails promotion
    test_list_review_date_rejected     list-valued review.on fails review and promotion
    test_unresolved_tool_and_approver_block_promotion unknown tool/approver blocks promotion
    test_manual_tool_passes_promotion  reviewed `tool: manual` action passes promotion
    test_unresolved_tool_markers_stay_blocked unknown/tbd/todo tools block promotion
    test_empty_actions_valid           `kinetic.actions: []` validates and promotes
    test_guard_operand_type_compatibility int in string `in` list fails validation
"""

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
VALIDATOR = SCRIPTS_DIR / "validate_ontology.py"
TEMPLATE_PATH = SKILL_DIR / "assets" / "ontology-template.yaml"


# Load a fresh copy of the shipped ontology template.
def _load_template() -> dict[str, Any]:
    """Return parsed ontology-template.yaml as a mutable dict."""
    return copy.deepcopy(yaml.safe_load(TEMPLATE_PATH.read_text(encoding="utf-8")))


# Populate real (non-placeholder) evidence and validated human reviews across all elements.
def _make_reviewed_doc() -> dict[str, Any]:
    """Return a promotion-ready copy of the template with validated reviews."""
    doc = _load_template()
    rev = {"outcome": "validated", "by": "ops-lead", "on": "2026-12-06"}
    cite = ["ops-sop-v2.md#section-1"]
    for ent in doc["semantic"]["entities"]:
        ent["evidence"] = list(cite)
        ent["review"] = dict(rev)
        for attr in ent.get("attributes", []):
            attr["evidence"] = list(cite)
            attr["review"] = dict(rev)
    for section in ("relationships", "metrics", "axioms"):
        for item in doc["semantic"].get(section, []):
            item["evidence"] = list(cite)
            item["review"] = dict(rev)
    for section in ("guards", "actions"):
        for item in doc["kinetic"].get(section, []):
            item["evidence"] = list(cite)
            item["review"] = dict(rev)
    return doc


# Execute validate_ontology.py in a subprocess and return (exit_code, stdout, stderr).
def _run_cli(path: Path, *flags: str) -> tuple[int, str, str]:
    """Run the validator CLI against `path` with optional flags."""
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(path), *flags],
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout, proc.stderr


# Stock template exits 0 in draft mode with placeholder warnings and no promotion key.
def test_template_draft_baseline() -> None:
    """Verify the shipped template passes draft validation with 15 reviewable items."""
    rc, out, _ = _run_cli(TEMPLATE_PATH, "--json")
    data = json.loads(out)
    assert rc == 0
    assert data["ok"] is True
    assert "promotion" not in data
    assert data["review"]["total"] == 15
    assert data["review"]["unreviewed"] == 15
    assert any("placeholder citation" in w["message"] for w in data["warnings"])


# Wrong top-level section types must return exit 1 with location-specific errors.
def test_wrong_section_types_fail(tmp_path: Path) -> None:
    """Reject non-dict semantic and kinetic sections with exit 1."""
    doc = _load_template()
    doc["semantic"] = "wrong-type"
    doc["kinetic"] = ["also-wrong"]
    path = tmp_path / "wrong_sections.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    assert data["ok"] is False
    wheres = {e["where"] for e in data["errors"]}
    assert {"semantic", "kinetic"} <= wheres


# List-valued CQ id must produce a validation error, never an uncaught TypeError.
def test_list_cq_id_no_traceback(tmp_path: Path) -> None:
    """Reject list-valued competency question id without crashing."""
    doc = _load_template()
    doc["competency_questions"][0]["id"] = ["CQ1"]
    path = tmp_path / "list_cq.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, err = _run_cli(path, "--json")
    assert rc == 1
    assert "Traceback" not in err
    data = json.loads(out)
    assert any(e["where"] == "competency_questions[0]" for e in data["errors"])


# Identifier components containing separator characters must be rejected.
def test_identifier_separator_rejected(tmp_path: Path) -> None:
    """Reject entity and attribute names containing '.', ':', or whitespace."""
    doc = _load_template()
    doc["semantic"]["entities"][0]["attributes"][0]["name"] = "payment.status"
    path = tmp_path / "bad_id.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    assert any("invalid `name`" in e["message"] for e in data["errors"])


# Duplicate action, metric, axiom, and attribute IDs must all be rejected.
def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    """Reject duplicate ids across actions, metrics, axioms and attributes."""
    doc = _load_template()
    doc["kinetic"]["actions"].append(copy.deepcopy(doc["kinetic"]["actions"][0]))
    doc["semantic"]["metrics"].append(copy.deepcopy(doc["semantic"]["metrics"][0]))
    doc["semantic"]["axioms"].append(copy.deepcopy(doc["semantic"]["axioms"][0]))
    doc["semantic"]["entities"][0]["attributes"].append(
        copy.deepcopy(doc["semantic"]["entities"][0]["attributes"][0])
    )
    path = tmp_path / "dup_ids.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    msgs = " ".join(e["message"] for e in data["errors"])
    assert "duplicate action id" in msgs
    assert "duplicate metric id" in msgs
    assert "duplicate axiom id" in msgs
    assert "duplicate attribute name" in msgs


# Invalid guard operands must produce explicit errors.
def test_guard_operand_validation(tmp_path: Path) -> None:
    """Reject string min_count, invalid regex pattern, and inverted min/max."""
    doc = _load_template()
    doc["kinetic"]["guards"][0]["check"] = {
        "min_count": "many",
        "pattern": "[unclosed",
        "min": 10,
        "max": 2,
    }
    path = tmp_path / "bad_operands.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    msgs = " ".join(e["message"] for e in data["errors"])
    assert "min_count" in msgs
    assert "regex" in msgs
    assert "check.min" in msgs


# Single fail-closed missing-value rule for guards.
def test_missing_value_guard_rules(tmp_path: Path) -> None:
    """Require min_count>=1 for value checks; allow max_count:0 alone for absence."""
    doc_bad = _load_template()
    doc_bad["kinetic"]["guards"][1]["check"] = {"not_in": ["shipped"]}
    p_bad = tmp_path / "not_in_no_min.yaml"
    p_bad.write_text(yaml.safe_dump(doc_bad), encoding="utf-8")
    rc_bad, out_bad, _ = _run_cli(p_bad, "--json")
    assert rc_bad == 1
    assert any("min_count >= 1" in e["message"] for e in json.loads(out_bad)["errors"])

    doc_ok = _load_template()
    doc_ok["kinetic"]["guards"][1]["check"] = {"max_count": 0}
    p_ok = tmp_path / "max_zero.yaml"
    p_ok.write_text(yaml.safe_dump(doc_ok), encoding="utf-8")
    rc_ok, out_ok, _ = _run_cli(p_ok, "--json")
    assert rc_ok == 0
    assert json.loads(out_ok)["ok"] is True


# Action preconditions must be same-entity kind: guard rules only.
def test_precondition_scope_enforced(tmp_path: Path) -> None:
    """Reject invariant and cross-entity guard references in action preconditions."""
    doc = _load_template()
    doc["kinetic"]["guards"].append({
        "id": "G-CUST-EMAIL",
        "kind": "guard",
        "entity": "Customer",
        "path": "email",
        "check": {"min_count": 1},
        "message": "Customer needs an email.",
        "evidence": ["crm.md#email"],
        "status": "observed",
    })
    doc["kinetic"]["actions"][0]["preconditions"].extend(
        ["INV-ORDER-HAS-OWNER", "G-CUST-EMAIL"]
    )
    path = tmp_path / "bad_precond_scope.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    msgs = " ".join(e["message"] for e in data["errors"])
    assert "must have kind `guard`" in msgs
    assert "targets entity 'Customer'" in msgs


# Non-boolean approval.required must fail with a boolean type error.
def test_non_boolean_approval_required(tmp_path: Path) -> None:
    """Reject string 'false' in approval.required."""
    doc = _load_template()
    doc["kinetic"]["actions"][0]["approval"] = {"required": "false"}
    path = tmp_path / "str_approval.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    assert any("must be a boolean" in e["message"] for e in data["errors"])


# Cancellation example in template checks both fulfilment and refund guards.
def test_cancellation_guards_both_present() -> None:
    """Verify template cancel_order enforces both fulfilment_status and payment_status guards."""
    doc = _load_template()
    cancel = next(a for a in doc["kinetic"]["actions"] if a["id"] == "cancel_order")
    assert set(cancel["preconditions"]) == {
        "G-NOT-SHIPPED-FOR-CANCEL",
        "G-NOT-REFUNDED-FOR-CANCEL",
    }
    guards = {g["id"]: g for g in doc["kinetic"]["guards"]}
    assert guards["G-NOT-SHIPPED-FOR-CANCEL"]["path"] == "fulfilment_status"
    assert guards["G-NOT-REFUNDED-FOR-CANCEL"]["path"] == "payment_status"


# Duplicate YAML mapping keys must exit 2 and emit structured JSON when --json is set.
def test_duplicate_yaml_key_exit_2_json(tmp_path: Path) -> None:
    """Reject duplicate YAML mapping keys with exit 2 and structured JSON."""
    raw = "ontology:\n  name: a\n  name: b\n"
    path = tmp_path / "dup_key.yaml"
    path.write_text(raw, encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    assert rc == 2
    data = json.loads(out)
    assert data["ok"] is False
    assert data["errors"][0]["code"] == "DUPLICATE_YAML_KEY"


# Unreadable file must exit 2 and emit structured JSON when --json is set.
def test_unreadable_file_exit_2_json(tmp_path: Path) -> None:
    """Return exit 2 and structured JSON for a nonexistent file."""
    rc, out, _ = _run_cli(tmp_path / "missing.yaml", "--json")
    assert rc == 2
    data = json.loads(out)
    assert data["ok"] is False
    assert data["errors"][0]["code"] == "FILE_READ_ERROR"


# --require-review checks completeness only and omits `promotion` from JSON output.
def test_require_review_vs_promotion(tmp_path: Path) -> None:
    """Verify --require-review passes with a rejected guard while --check-promotion fails."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["guards"][0]["review"] = {
        "outcome": "rejected",
        "by": "ops-lead",
        "on": "2026-12-06",
        "note": "Needs fraud check",
    }
    path = tmp_path / "rej_guard.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")

    rc_rev, out_rev, _ = _run_cli(path, "--require-review", "--json")
    data_rev = json.loads(out_rev)
    assert rc_rev == 0
    assert data_rev["ok"] is True
    assert "promotion" not in data_rev

    rc_prom, out_prom, _ = _run_cli(path, "--check-promotion", "--json")
    data_prom = json.loads(out_prom)
    assert rc_prom == 1
    assert data_prom["ok"] is False
    assert data_prom["promotion"]["ready"] is False


# Isolated rejected item is omitted cleanly and promotion succeeds (exit 0).
def test_isolated_rejected_item_passes(tmp_path: Path) -> None:
    """Verify an isolated rejected metric is omitted without blocking promotion."""
    doc = _make_reviewed_doc()
    doc["semantic"]["metrics"][0]["review"] = {
        "outcome": "rejected",
        "by": "ops-lead",
        "on": "2026-12-06",
        "note": "Metric formula replaced next quarter",
    }
    path = tmp_path / "isolated_reject.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 0
    assert data["ok"] is True
    assert data["promotion"]["ready"] is True
    assert data["promotion"]["excluded_ids"] == ["metric:on_time_delivery_rate"]
    assert data["promotion"]["blocked"] == []


# Rejected guard blocks retained ship_order action with diagnostic naming both.
def test_rejected_guard_blocks_action(tmp_path: Path) -> None:
    """Verify rejecting G-PAID-BEFORE-SHIP blocks action:ship_order."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["guards"][0]["review"] = {
        "outcome": "rejected",
        "by": "ops-lead",
        "on": "2026-12-06",
        "note": "Outdated rule",
    }
    path = tmp_path / "rejected_guard.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert data["promotion"]["ready"] is False
    assert "guard:G-PAID-BEFORE-SHIP" in data["promotion"]["excluded_ids"]
    blocked = {b["id"]: b["reasons"] for b in data["promotion"]["blocked"]}
    assert "action:ship_order" in blocked
    assert any("guard:G-PAID-BEFORE-SHIP" in r for r in blocked["action:ship_order"])


# Transitive rejection: rejecting payment_status blocks guards and actions depending on it.
def test_transitive_attr_rejection(tmp_path: Path) -> None:
    """Verify rejecting Order.payment_status transitively blocks guards and actions."""
    doc = _make_reviewed_doc()
    doc["semantic"]["entities"][0]["attributes"][0]["review"] = {
        "outcome": "rejected",
        "by": "ops-lead",
        "on": "2026-12-06",
        "note": "Deprecated attribute",
    }
    path = tmp_path / "transitive_reject.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    blocked_ids = {b["id"] for b in data["promotion"]["blocked"]}
    assert {"guard:G-PAID-BEFORE-SHIP", "action:ship_order"} <= blocked_ids


# Rejecting an axiom endpoint entity blocks promoting a retained axiom.
def test_rejected_axiom_endpoint(tmp_path: Path) -> None:
    """Verify rejecting Customer blocks retained axiom:AX-1."""
    doc = _make_reviewed_doc()
    doc["semantic"]["entities"][1]["review"] = {
        "outcome": "rejected",
        "by": "ops-lead",
        "on": "2026-12-06",
        "note": "Entity split pending",
    }
    path = tmp_path / "rejected_axiom_end.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    blocked_ids = {b["id"] for b in data["promotion"]["blocked"]}
    assert "axiom:AX-1" in blocked_ids


# Placeholder evidence on a retained item fails --check-promotion.
def test_placeholder_evidence_blocks_promotion(tmp_path: Path) -> None:
    """Verify placeholder citations fail promotion even when reviewed."""
    doc = _make_reviewed_doc()
    doc["semantic"]["metrics"][0]["evidence"] = ["<source> (<location>)"]
    path = tmp_path / "placeholder_prom.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert any(e.get("code") == "PLACEHOLDER_EVIDENCE" for e in data["errors"])


# Unreviewed elements fail --check-promotion (cannot be silently omitted).
def test_unreviewed_item_blocks_promotion(tmp_path: Path) -> None:
    """Verify an unreviewed element blocks promotion."""
    doc = _make_reviewed_doc()
    del doc["semantic"]["metrics"][0]["review"]
    path = tmp_path / "unreviewed_prom.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert any(e.get("code") == "PROMOTION_UNREVIEWED" for e in data["errors"])


# Malformed non-scalar fields must return exit 1 JSON, never a Python traceback.
def test_malformed_scalar_fields_no_traceback(tmp_path: Path) -> None:
    """Reject list axiom kind, dict lifecycle initial, and list transition from."""
    doc = _load_template()
    doc["semantic"]["axioms"][0]["kind"] = ["disjoint_with"]
    doc["semantic"]["entities"][0]["lifecycle"]["initial"] = {"state": "placed"}
    doc["semantic"]["entities"][0]["lifecycle"]["transitions"][0]["from"] = ["placed"]
    path = tmp_path / "malformed_scalars.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, err = _run_cli(path, "--json")
    assert rc == 1
    assert "Traceback" not in err
    data = json.loads(out)
    assert data["ok"] is False
    assert len(data["errors"]) >= 3


# YAML mapping with an unhashable sequence key must return exit 2 and valid JSON.
def test_sequence_yaml_key_exit_2_json(tmp_path: Path) -> None:
    """Reject YAML sequence mapping keys with exit 2 and structured JSON."""
    raw = "? [a, b]\n: value\n"
    path = tmp_path / "seq_key.yaml"
    path.write_text(raw, encoding="utf-8")
    rc, out, err = _run_cli(path, "--json")
    assert rc == 2
    assert "Traceback" not in err
    data = json.loads(out)
    assert data["ok"] is False
    assert data["errors"][0]["code"] == "YAML_SYNTAX_ERROR"


# File containing invalid UTF-8 bytes must return exit 2 and valid JSON.
def test_invalid_utf8_exit_2_json(tmp_path: Path) -> None:
    """Reject invalid UTF-8 bytes with exit 2 and structured JSON."""
    path = tmp_path / "bad_utf8.yaml"
    path.write_bytes(b"\xff\xfe\x00invalid-utf8")
    rc, out, err = _run_cli(path, "--json")
    assert rc == 2
    assert "Traceback" not in err
    data = json.loads(out)
    assert data["ok"] is False
    assert data["errors"][0]["code"] == "FILE_READ_ERROR"


# Missing status on a retained action must fail --check-promotion.
def test_missing_status_blocks_promotion(tmp_path: Path) -> None:
    """Verify removing status from a retained action blocks promotion."""
    doc = _make_reviewed_doc()
    del doc["kinetic"]["actions"][0]["status"]
    path = tmp_path / "missing_status.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert data["promotion"]["ready"] is False
    assert any(e.get("code") == "PROMOTION_MISSING_STATUS" for e in data["errors"])


# List-valued review.on must fail both review and promotion checks.
def test_list_review_date_rejected(tmp_path: Path) -> None:
    """Reject list-valued review.on instead of coercing it to a string."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["actions"][0]["review"]["on"] = ["2026-12-06"]
    path = tmp_path / "list_review_on.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert data["promotion"]["ready"] is False
    assert any("YYYY-MM-DD" in e["message"] for e in data["errors"])


# Unresolved tool or approver_role bindings block promotion of the action.
def test_unresolved_tool_and_approver_block_promotion(tmp_path: Path) -> None:
    """Verify tool: unknown and approver_role: unknown block promotion."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["actions"][0]["tool"] = "unknown"
    doc["kinetic"]["actions"][1]["approval"]["approver_role"] = "unknown"
    path = tmp_path / "unknown_bindings.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 1
    assert data["promotion"]["ready"] is False
    codes = [e.get("code") for e in data["errors"]]
    assert codes.count("PROMOTION_UNRESOLVED_BINDING") == 2


# `tool: manual` is a resolved binding for human-executed actions.
def test_manual_tool_passes_promotion(tmp_path: Path) -> None:
    """Verify reviewed manual actions, including a high-risk approved one, pass promotion."""
    doc = _make_reviewed_doc()
    for action in doc["kinetic"]["actions"]:
        action["tool"] = "manual"
    path = tmp_path / "manual_tool.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 0, data["errors"]
    assert data["promotion"]["ready"] is True
    assert data["promotion"]["blocked"] == []


# Unknown-style tool markers stay blocked so `manual` is never the fallback.
@pytest.mark.parametrize("marker", ["unknown", "tbd", "todo"])
def test_unresolved_tool_markers_stay_blocked(tmp_path: Path, marker: str) -> None:
    """Verify each unresolved tool marker blocks promotion."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["actions"][0]["tool"] = marker
    path = tmp_path / "unresolved_tool.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    codes = [e.get("code") for e in json.loads(out)["errors"]]
    assert rc == 1
    assert "PROMOTION_UNRESOLVED_BINDING" in codes


# A purely semantic ontology may model no actions.
def test_empty_actions_valid(tmp_path: Path) -> None:
    """Verify an empty action list validates and promotes."""
    doc = _make_reviewed_doc()
    doc["kinetic"]["actions"] = []
    path = tmp_path / "no_actions.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--check-promotion", "--json")
    data = json.loads(out)
    assert rc == 0, data["errors"]
    assert data["promotion"]["ready"] is True


# Guard operand types must match the target attribute's declared type.
def test_guard_operand_type_compatibility(tmp_path: Path) -> None:
    """Reject integer values in `in` list on a string-typed attribute."""
    doc = _load_template()
    doc["kinetic"]["guards"][0]["check"] = {"min_count": 1, "in": [123]}
    path = tmp_path / "bad_operand_type.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    rc, out, _ = _run_cli(path, "--json")
    data = json.loads(out)
    assert rc == 1
    assert any("incompatible with attribute type 'string'" in e["message"] for e in data["errors"])
