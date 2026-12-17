#!/usr/bin/env python3
"""Tests for install_pending.py with APM replaced by a fake; only temporary folders are touched.

Purpose: One command per target set, old versions flagged, and clean installs that delete only unmodified APM files.
Key Input Dependencies: pytest.
Usage: python3 -m pytest test_install_pending.py
Functions: _lock, _home, _fake_apm, test_*
"""

import hashlib
from types import SimpleNamespace

import install_pending as ip
import pytest


def _lock(files: dict) -> str:
    out = "lockfile_version: '1'\ndependencies: []\ndeployments:\n"
    for rel, text in files.items():
        out += (f"- kind: project-relative\n  target: claude\n  value: {rel}\n  scope: user\n  owners:\n  - x\n"
                f"  content_hash: sha256:{hashlib.sha256(text.encode()).hexdigest()}\n")
    return out


OLD = {".claude/skills/old-name/SKILL.md": "old", ".claude/skills/edited/SKILL.md": "as installed",
       ".claude/skills/keep/SKILL.md": "keep", ".claude/settings.json": "{}"}


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    for rel, text in {**OLD, ".claude/skills/edited/SKILL.md": "my edit", ".claude/skills/mine/SKILL.md": "mine"}.items():
        (h / rel).parent.mkdir(parents=True, exist_ok=True)
        (h / rel).write_text(text)
    (h / ".apm/apm_modules").mkdir(parents=True)
    (h / ".apm/apm_modules/old").write_text("x")
    (h / ".apm/apm.yml").write_text("name: g\n")
    (h / ".apm/apm.lock.yaml").write_text(_lock(OLD))
    return h


def _fake_apm(monkeypatch, home, code=0, files=None):
    def run(argv, **kw):
        assert not (home / ".apm/apm.lock.yaml").exists(), "APM must start without the old state"
        (home / ".apm/apm_modules").mkdir()
        if files is not None:
            (home / ".apm/apm.lock.yaml").write_text(_lock(files))
        return SimpleNamespace(returncode=code, stdout="", stderr="boom")
    monkeypatch.setattr(ip.subprocess, "run", run)


def _clean(home, tmp_path, **kw):
    return ip.clean_install({"repos": {}}, {}, tmp_path / "state.json", home=home, **kw)


def test_global_plugins_of_all_repos_share_one_command():
    def job(name, scope, targets=None):
        return ({"name": name, "path": f"/r/{name}", "apm_scope": scope, "apm_targets": targets},
                {"plugins": {p: {"path": f"plugins/{p}", "source": f"/r/{name}/plugins/{p}"} for p in "ab"}}, ["a", "b"])
    cmds = ip.commands_for([job("one", "global"), job("two", "global"), job("loc", "local"), job("c", "global", ["claude"])])
    assert [(c[0].count("install"), c[1], len(c[2])) for c in cmds] == [(1, "/r/loc", 2), (1, None, 4), (1, None, 2)]
    assert cmds[1][0][3:7] == ["/r/one/plugins/a", "/r/one/plugins/b", "/r/two/plugins/a", "/r/two/plugins/b"]


def test_clean_removes_only_unmodified_files_apm_deployed(home, tmp_path, monkeypatch, capsys):
    _fake_apm(monkeypatch, home, files={".claude/skills/keep/SKILL.md": "keep"})
    assert _clean(home, tmp_path) == 0
    assert sorted(p.name for p in (home / ".claude/skills").iterdir()) == ["edited", "keep", "mine"]
    assert (home / ".claude/settings.json").exists()
    assert "KEPT" in capsys.readouterr().out
    assert not (home / ".apm/clean-install-old-state").exists()


@pytest.mark.parametrize("code,files", [(1, {}), (0, {}), (0, None)])
def test_failed_or_empty_clean_install_restores_state(home, tmp_path, monkeypatch, code, files):
    before = (home / ".apm/apm.lock.yaml").read_text()
    _fake_apm(monkeypatch, home, code, files)
    assert _clean(home, tmp_path) == 1
    assert (home / ".apm/apm.lock.yaml").read_text() == before
    assert (home / ".apm/apm_modules/old").exists()
    assert (home / ".claude/skills/old-name/SKILL.md").exists()
    assert not (home / ".apm/clean-install-old-state").exists()


def test_clean_dry_run_changes_nothing(home, tmp_path, monkeypatch):
    monkeypatch.setattr(ip.subprocess, "run", lambda *a, **k: pytest.fail("ran APM"))
    assert _clean(home, tmp_path, dry_run=True) == 0
    assert (home / ".apm/apm_modules/old").exists()


def test_linked_folder_is_not_followed(home):
    real = home / ".agents/skills/s"
    real.mkdir(parents=True)
    (real / "SKILL.md").write_text("live")
    (home / ".codex/skills").mkdir(parents=True)
    (home / ".codex/skills/s").symlink_to(real)
    assert ip.remove_stale({".codex/skills/s/SKILL.md": hashlib.sha256(b"live").hexdigest()}, {}, home) == (0, [])
    assert (real / "SKILL.md").exists()


def test_old_version_is_flagged_even_when_plugin_has_agents(tmp_path, capsys):
    repo, home = tmp_path / "r", tmp_path / "home"
    for d, text in ((repo / "plugins/p/.apm/skills/s", "new"), (home / ".claude/skills/s", "old")):
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(text)
    (repo / "plugins/p/.apm/agents").mkdir()
    (repo / "plugins/p/.apm/agents/a.md").write_text("a")
    unit = {"path": "plugins/p", "source": f"{repo.as_posix()}/plugins/p", "last_changed_commit": "c1"}
    state = {"repos": {"r": {"plugins": {"p": unit}}}}
    entries = {"r": {"name": "r", "path": str(repo), "apm_scope": "global"}}
    assert ip.record(state, entries, [("r", "p")], home) == 1
    assert unit["needs_install"] is True and "OLD VERSION" in capsys.readouterr().out
    (home / ".claude/skills/s/SKILL.md").write_text("new")
    assert ip.record(state, entries, [("r", "p")], home) == 0
    assert unit["needs_install"] is False and unit["installed_content_commit"] == "c1"


def test_clean_cannot_be_limited_to_one_repo():
    with pytest.raises(SystemExit):
        ip.main(["--clean", "--repo", "r"])
