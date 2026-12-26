#!/usr/bin/env python3
"""
Purpose:
    Unit tests for bundling-context/scripts/bundle.py covering default
    noise/lockfile exclusions, per-file token/byte caps, embedded base64
    stripping/skipping, and high-signal architectural file ordering.

Key Input Dependencies:
    - ../scripts/bundle.py
    - pytest (standard library + pytest tmp_path/monkeypatch)

Index:
    _write_manifest                     helper to write a test manifest JSON
    test_default_excludes_lockfiles     verifies lockfiles, minified, vendor exclusions
    test_include_generated_flag         verifies include_generated=True retains lockfiles
    test_per_file_token_cap_skips       verifies oversized files are skipped with index note
    test_base64_strip_and_skip_modes    verifies inline stripping and skip mode
    test_high_signal_ordering           verifies SKILL.md -> references -> evals -> scripts -> tests -> assets
    test_skill_manifest_example_works   verifies the example manifest in SKILL.md builds a bundle
"""

import json
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bundle  # noqa: E402


def _write_manifest(root: Path, target_dir: str) -> Path:
    """Create a manifest JSON pointing at target_dir inside root."""
    manifest_path = root / "manifest.json"
    manifest_path.write_text(
        json.dumps({"title": "Test Bundle", "files": [{"path": target_dir}]}),
        encoding="utf-8",
    )
    return manifest_path


def test_default_excludes_lockfiles_minified_and_vendor(tmp_path: Path, monkeypatch) -> None:
    """Directory walks exclude lockfiles, minified assets, and vendor dirs by default."""
    skill_dir = tmp_path / "skill"
    (skill_dir / "vendor").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
    (skill_dir / "package-lock.json").write_text('{"lock": true}', encoding="utf-8")
    (skill_dir / "app.min.js").write_text("console.log(1);", encoding="utf-8")
    (skill_dir / "app.bundle.js").write_text("console.log(2);", encoding="utf-8")
    (skill_dir / "vendor" / "lib.js").write_text("console.log(3);", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "out.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), out_path)
    text = out_path.read_text(encoding="utf-8")

    assert "skill/SKILL.md" in text
    assert "package-lock.json" not in text
    assert "app.min.js" not in text
    assert "app.bundle.js" not in text
    assert "vendor/lib.js" not in text


def test_include_generated_flag_retains_lockfiles(tmp_path: Path, monkeypatch) -> None:
    """Passing include_generated=True includes lockfiles and vendor files."""
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
    (skill_dir / "package-lock.json").write_text('{"lock": true}', encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "out.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), out_path, include_generated=True)
    text = out_path.read_text(encoding="utf-8")

    assert "package-lock.json" in text


def test_per_file_token_cap_skips_body(tmp_path: Path, monkeypatch) -> None:
    """Files exceeding max_file_tokens are skipped with an index note."""
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Small\n", encoding="utf-8")
    (skill_dir / "huge.txt").write_text("x" * 2000, encoding="utf-8")  # ~500 tokens

    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "out.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), out_path, max_file_tokens=100)
    text = out_path.read_text(encoding="utf-8")

    assert "exceeds per-file cap" in text
    assert "## File: `skill/huge.txt`" not in text
    assert "## File: `skill/SKILL.md`" in text


def test_base64_strip_and_skip_modes(tmp_path: Path, monkeypatch) -> None:
    """Long data:base64 URIs are stripped inline in strip mode and skipped in skip mode."""
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir(parents=True)
    payload = "A" * 600
    (skill_dir / "icon.html").write_text(
        f'<img src="data:image/png;base64,{payload}">', encoding="utf-8"
    )

    monkeypatch.chdir(tmp_path)
    strip_out = tmp_path / "strip.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), strip_out, base64_mode="strip")
    strip_text = strip_out.read_text(encoding="utf-8")
    assert "data:image/png;base64,[BASE64_OMITTED]" in strip_text
    assert payload not in strip_text

    skip_out = tmp_path / "skip.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), skip_out, base64_mode="skip")
    skip_text = skip_out.read_text(encoding="utf-8")
    assert "embedded base64 payload" in skip_text
    assert "## File: `skill/icon.html`" not in skip_text


def test_high_signal_ordering(tmp_path: Path, monkeypatch) -> None:
    """Files are ordered: SKILL.md -> references -> evals -> scripts -> tests -> assets."""
    skill_dir = tmp_path / "skill"
    for sub in ("references", "evals", "scripts", "assets"):
        (skill_dir / sub).mkdir(parents=True)
    (skill_dir / "assets" / "tpl.yaml").write_text("a: 1\n", encoding="utf-8")
    (skill_dir / "scripts" / "test_main.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    (skill_dir / "scripts" / "main.py").write_text("x = 1\n", encoding="utf-8")
    (skill_dir / "evals" / "evals.json").write_text("[]\n", encoding="utf-8")
    (skill_dir / "references" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (skill_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "out.md"
    bundle.bundle_files(_write_manifest(tmp_path, "skill"), out_path)
    text = out_path.read_text(encoding="utf-8")

    order = [
        text.index("## File: `skill/SKILL.md`"),
        text.index("## File: `skill/references/guide.md`"),
        text.index("## File: `skill/evals/evals.json`"),
        text.index("## File: `skill/scripts/main.py`"),
        text.index("## File: `skill/scripts/test_main.py`"),
        text.index("## File: `skill/assets/tpl.yaml`"),
    ]
    assert order == sorted(order)


def test_skill_manifest_example_works(tmp_path: Path, monkeypatch) -> None:
    """The example manifest shown in SKILL.md bundles both a file and a folder."""
    skill_text = (SCRIPTS_DIR.parent / "SKILL.md").read_text(encoding="utf-8")
    example = re.search(r"```json\n(.*?)```", skill_text, re.DOTALL)
    assert example, "SKILL.md must show an example manifest"

    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("readme body\n", encoding="utf-8")
    (tmp_path / "docs" / "guide.md").write_text("guide body\n", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(example.group(1), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    output = tmp_path / "bundle.md"
    bundle.bundle_files(manifest_path, output)

    text = output.read_text(encoding="utf-8")
    assert "readme body" in text
    assert "guide body" in text
