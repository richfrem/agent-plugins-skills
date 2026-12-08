"""Tests for the conversion rewrites that protect behaviour and policy compliance."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapt_package import find_identifiers, lower_local_shell_vars  # noqa: E402
from convert_skill import convert_skill  # noqa: E402


def _skill(root: Path) -> Path:
    src = root / "demo-skill"
    (src / "scripts").mkdir(parents=True)
    (src / "assets" / "templates").mkdir(parents=True)
    (src / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo. Use when testing.\n---\n# Demo\n\n"
        "## Verification\n- keep me\n\n## Quick start\n[t](assets/templates/a.tmpl) [r](requirements.in)\n",
        encoding="utf-8",
    )
    (src / "assets" / "templates" / "a.tmpl").write_text("hello", encoding="utf-8")
    (src / "requirements.in").write_text("x\n", encoding="utf-8")
    (src / "scripts" / "run.py").write_text(
        "from pathlib import Path\n"
        "D = Path(__file__).parent.parent / 'assets' / 'templates'\n"
        "print((D / 'a.tmpl').read_text())\n",
        encoding="utf-8",
    )
    return src


def test_moved_resources_still_load(tmp_path):
    overrides = tmp_path / "o.yaml"
    overrides.write_text("sections:\n  edge_cases: added\n", encoding="utf-8")
    out = tmp_path / "out" / "demo-skill"
    summary = convert_skill(_skill(tmp_path), output_dir=out, overrides_path=overrides)
    run = subprocess.run([sys.executable, str(out / "scripts" / "run.py")], capture_output=True, text=True)
    assert run.stdout.strip() == "hello", run.stderr
    assert summary["broken_script_paths"] == []
    text = (out / "SKILL.md").read_text(encoding="utf-8")
    assert "keep me" in text and "added" in text
    assert "(assets/requirements.in.txt)" in text


def test_only_locally_assigned_shell_vars_are_lowercased():
    assert lower_local_shell_vars("NRG=a\necho $NRG $HOME") == "nrg=a\necho $nrg $HOME"


def test_identifier_warnings(tmp_path):
    (tmp_path / "a.md").write_text("abc123-test and 10.1.2.3", encoding="utf-8")
    assert len(find_identifiers(tmp_path)) == 2


def test_compare_outputs_detects_difference_and_empty_run(tmp_path):
    from compare_outputs import main

    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "w.py").write_text(
            f"import sys, pathlib\npathlib.Path(sys.argv[1], 'o.txt').write_text('{name}')\n", encoding="utf-8"
        )
    base = ["--source", str(tmp_path / "a"), "--workdir", str(tmp_path / "w"), "--converted"]
    command = ["--", sys.executable, "{skill}/w.py", "{out}"]
    assert main(base + [str(tmp_path / "a")] + command) == 0
    assert main(base + [str(tmp_path / "b")] + command) == 1
    assert main(base + [str(tmp_path / "a"), "--", sys.executable, "-c", "pass"]) == 1


def test_copy_to_marketplace_writes_lf(tmp_path):
    from publish_to_marketplace import copy_to_marketplace

    src = tmp_path / "pkg"
    src.mkdir()
    (src / "a.md").write_bytes(b"one\r\ntwo\r\n")
    dest = copy_to_marketplace(src, tmp_path / "market", "community", "pkg")
    assert (dest / "a.md").read_bytes() == b"one\ntwo\n"


def test_capabilities_are_hinted_then_declared(tmp_path):
    from adapt_package import find_undeclared_capabilities

    src = _skill(tmp_path)
    (src / "scripts" / "live.py").write_text('cmd = ["az", "account", "show"]\n', encoding="utf-8")
    out = tmp_path / "out" / "demo-skill"
    convert_skill(src, output_dir=out, overrides_path=tmp_path / "none.yaml")
    assert any("'az'" in n for n in find_undeclared_capabilities(out))
    overrides = tmp_path / "o.yaml"
    overrides.write_text("capabilities:\n  commands: [az]\n", encoding="utf-8")
    convert_skill(src, output_dir=out, overrides_path=overrides)
    assert not any("'az'" in n for n in find_undeclared_capabilities(out))
    assert "live.py" in (out / "bcgov-extension.yaml").read_text(encoding="utf-8")



def test_failed_tests_reads_pytest_summary() -> None:
    """Only FAILED summary lines count, so baseline failures can be compared."""
    from audit_marketplace_skill import failed_tests

    output = "FAILED tests/a.py::test_x - boom\n1 failed, 2 passed\nFAILED tests/b.py::test_y"
    assert failed_tests(output) == {"tests/a.py::test_x", "tests/b.py::test_y"}


def test_gate_runs_every_ci_step() -> None:
    """The local gate must include the checks that were once skipped."""
    from audit_marketplace_skill import CI_STEPS

    labels = [label for label, _ in CI_STEPS]
    for required in ("format check", "lint", "tests", "build documentation", "security policy"):
        assert required in labels


def test_multiline_code_replacement_needs_a_file(tmp_path: Path) -> None:
    """An unscoped code block once landed in two scripts and broke one."""
    from adapt_package import adapt_files

    (tmp_path / "a.py").write_text("x = 1" + chr(10), encoding="utf-8")
    block = {"old": "x = 1", "new": "x = 1" + chr(10) + "y = 2"}
    with pytest.raises(ValueError):
        adapt_files(tmp_path, {}, "", [block])
    adapt_files(tmp_path, {}, "", [{**block, "file": "a.py"}])
    assert "y = 2" in (tmp_path / "a.py").read_text(encoding="utf-8")


def test_windows_uses_git_bash_not_wsl() -> None:
    """PowerShell resolves 'bash' to WSL, which broke the documentation build."""
    import os

    from audit_marketplace_skill import find_executable

    found = find_executable("bash").lower()
    if os.name == "nt":
        assert "system32" not in found and "windowsapps" not in found
    else:
        assert found.endswith("bash")


def test_verify_finds_leaked_internal_names(tmp_path: Path) -> None:
    """A leaked source name must be reported with its file."""
    from verify_skill import find_internal_names

    (tmp_path / "a.md").write_text("uses Secret-App here", encoding="utf-8")
    assert find_internal_names(tmp_path, ["secret-app", "other"]) == ["a.md: secret-app"]


def test_pr_description_ticks_only_what_was_proven() -> None:
    """The PR text keeps every checklist box and ticks only the spec box."""
    from verify_skill import PR_TEMPLATE, build_pr_description

    manifest = {"capabilities": {"commands": ["az"]}}
    text = build_pr_description(PR_TEMPLATE.read_text(encoding="utf-8"), "skills/community/x", manifest, "Does x.", ["t::y"])
    assert text.count("- [x]") == 1 and text.count("- [ ]") == 5
    assert "Does x." in text and "az" in text and "t::y" in text and "<!--" not in text
