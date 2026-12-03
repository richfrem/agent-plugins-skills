"""
Tests for authoring-skills-cowork
=================================

Purpose:
    Verify deterministic template rendering, skill/plugin scaffolding,
    Cowork limit auditing, ZIP packaging, and self-compliance of the
    ``authoring-skills-cowork`` skill itself.

Key Input Dependencies:
    Scripts under ``../scripts/`` and templates under ``../assets/templates/``.

Key Functions:
    - test_self_audit_passes: Verify authoring-skills-cowork itself passes audit.
    - test_scaffold_and_audit_skill: Verify instructional & executable skill creation.
    - test_scaffold_audit_and_zip_plugin: Verify appPackage creation and ZIP output.
    - test_audit_catches_cowork_violations: Verify 20-file, extension, and link checks.
    - test_template_fallback_renderer: Verify zero-dependency template rendering.

Output:
    pytest test results.
"""

import sys
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audit_cowork import audit_target  # noqa: E402
from package_cowork import package_to_zip  # noqa: E402
from scaffold_cowork import scaffold_plugin, scaffold_skill  # noqa: E402
from template_renderer import _render_fallback  # noqa: E402


def test_self_audit_passes() -> None:
    """The authoring-skills-cowork skill itself must pass all Cowork limits."""
    report = audit_target(SKILL_ROOT, strict=True)
    assert report["passed"] is True, report["findings"]
    assert report["stats"]["skill_md_lines"] <= 60
    assert report["stats"]["companion_files"] <= 20


def test_template_fallback_renderer() -> None:
    """Zero-dependency fallback renderer handles variables and if-blocks."""
    tmpl = "Hello {{ name }}{% if flag %}!{% endif %}"
    assert _render_fallback(tmpl, {"name": "Cowork", "flag": True}) == "Hello Cowork!"
    assert _render_fallback(tmpl, {"name": "Cowork", "flag": False}) == "Hello Cowork"


def test_scaffold_and_audit_skill(tmp_path: Path) -> None:
    """Scaffolded instructional and executable skills pass strict audit."""
    receipt1 = scaffold_skill(tmp_path, "demo-inst", "Summarizes notes. Use when asked.", variant="instructional")
    assert receipt1["status"] == "generated"
    assert audit_target(tmp_path / "demo-inst", strict=True)["passed"] is True

    receipt2 = scaffold_skill(
        tmp_path, "demo-exec", "Extracts tables. Use when parsing CSVs.",
        variant="executable", chat_compatible=True,
    )
    assert receipt2["status"] == "generated"
    assert (tmp_path / "demo-exec" / "scripts" / "demo_exec.py").is_file()
    assert audit_target(tmp_path / "demo-exec", strict=True)["passed"] is True


def test_scaffold_audit_and_zip_plugin(tmp_path: Path) -> None:
    """Scaffolded appPackage plugin passes audit and packages into a clean ZIP."""
    pkg_dir = tmp_path / "appPackage"
    receipt = scaffold_plugin(
        output_dir=pkg_dir,
        slug="sample-tool",
        description="Processes reports. Use when formatting spreadsheets.",
        developer_name="Contoso",
        website_url="https://contoso.example.com",
        privacy_url="https://contoso.example.com/privacy",
        terms_url="https://contoso.example.com/terms",
        variant="executable",
    )
    assert receipt["status"] == "generated"
    assert audit_target(pkg_dir, strict=True)["passed"] is True

    zip_path = tmp_path / "sample-tool.zip"
    pkg_result = package_to_zip(pkg_dir, zip_path)
    assert pkg_result["status"] == "packaged"
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "color.png" in names
        assert "outline.png" in names
        assert "skills/sample-tool/SKILL.md" in names


def test_audit_catches_cowork_violations(tmp_path: Path) -> None:
    """Auditor catches >20 companion files, unsupported extensions, and broken links."""
    scaffold_skill(tmp_path, "bad-skill", "Bad skill. Use for testing.")
    skill_dir = tmp_path / "bad-skill"
    # Add 20 extra files (total 21 companions) plus an unsupported .mmd extension
    for idx in range(20):
        (skill_dir / "references" / f"extra-{idx}.md").write_text("# Extra\n", encoding="utf-8")
    (skill_dir / "references" / "diagram.mmd").write_text("graph TD; A-->B;\n", encoding="utf-8")
    (skill_dir / "SKILL.md").write_text(
        (skill_dir / "SKILL.md").read_text(encoding="utf-8") + "\n[Broken](references/missing.md)\n",
        encoding="utf-8",
    )

    report = audit_target(skill_dir, strict=True)
    assert report["passed"] is False
    rules = {f["rule"] for f in report["findings"]}
    assert "cowork.file-limit" in rules
    assert "cowork.extension" in rules
    assert "links.missing" in rules


def test_optimize_detects_non_deterministic_prose(tmp_path: Path) -> None:
    """--optimize flags prose-only skills that should use scripts and templates."""
    scaffold_skill(tmp_path, "prose-only", "Generates JSON and validates schema.")
    skill_dir = tmp_path / "prose-only"
    (skill_dir / "SKILL.md").write_text(
        (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        + "\nGenerate JSON output and validate schema manually.\n",
        encoding="utf-8",
    )

    report = audit_target(skill_dir, strict=True, optimize=True)
    assert report["passed"] is True
    rules = {f["rule"] for f in report["findings"]}
    assert "optimize.missing-script" in rules
    assert "optimize.missing-templates" in rules
