#!/usr/bin/env python3
"""Tests for sync_state.py: per-plugin change detection against a throwaway git repo.

Purpose: Verify that only a plugin whose folder changed becomes pending, and that mark-installed clears it.
Key Input Dependencies: git on PATH; uses a temp directory only.
Usage: python3 test_sync_state.py
Functions: run, main
"""

import json
import subprocess
import tempfile
from pathlib import Path

import sync_state as ss


def run(cwd: Path, *a: str) -> None:
    subprocess.run(a, cwd=cwd, check=True, capture_output=True)


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        repo = Path(d) / "r"
        for pl in ("alpha", "beta"):
            (repo / "plugins" / pl).mkdir(parents=True)
            (repo / "plugins" / pl / "apm.yml").write_text(f"name: {pl}\n")
        run(repo, "git", "init", "-q", "-b", "main")
        run(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
        run(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
        man, st = Path(d) / "m.json", Path(d) / "s.json"
        man.write_text(json.dumps({"repos": [{"name": "r", "path": str(repo), "branch": "main", "apm_install": True,
                                               "apm_scope": "global"}]}))
        s = ss.refresh(man, st)
        assert {p[1] for p in ss.pending_items(s)} == {"alpha", "beta"}, "first run: everything pending"
        ss.mark_installed(s, "r")
        ss.atomic_write(st, s)
        s = ss.refresh(man, st)
        assert ss.pending_items(s) == [], "nothing pending after install"
        (repo / "plugins" / "beta" / "new.md").write_text("x")
        run(repo, "git", "add", "-A")
        run(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "edit beta")
        s = ss.refresh(man, st)
        assert [p[1] for p in ss.pending_items(s)] == ["beta"], "only the changed plugin is pending"
        assert s["repos"]["r"]["previous_commit"], "head change recorded"
        ss.mark_installed(s, "r", ["beta"])
        assert ss.pending_items(s) == []
        (repo / "plugins" / "x").mkdir()
        assert ss.discover_plugins(str(Path(d) / "none")) == {ss.ROOT_PLUGIN: "."}
        e = {"path": "/p/repo", "github_url": "https://github.com/bcgov/crow.git"}
        u = ss.global_units(e, ["/p/repo/plugins/a", "bcgov/crow#stable", "/p/other/x"])
        assert u == {"a": ("plugins/a", "/p/repo/plugins/a"), ss.ROOT_PLUGIN: (".", "bcgov/crow#stable")}, u
        print("test_sync_state: ok")


if __name__ == "__main__":
    main()


def test_content_matches_installed_ignores_crlf_and_extra_files(tmp_path):
    import sync_state as ss
    repo, home = tmp_path / "r", tmp_path / "h"
    (repo / "plugins/p/.apm/skills/s").mkdir(parents=True)
    (home / ".claude/skills/s").mkdir(parents=True)
    (repo / "plugins/p/.apm/skills/s/SKILL.md").write_bytes(b"a\nb\n")
    (home / ".claude/skills/s/SKILL.md").write_bytes(b"a\r\nb\r\n")
    (home / ".claude/skills/s/generated.md").write_text("x")
    assert ss.content_matches_installed(str(repo), "plugins/p", "global", home) is True
    (repo / "plugins/p/.apm/skills/s/new.md").write_text("new")
    assert ss.content_matches_installed(str(repo), "plugins/p", "global", home) is False


def test_github_slug_and_timestamp_rule():
    import sync_state as ss
    assert ss.github_slug("https://github.com/bcgov/crow.git") == "bcgov/crow"
    assert ss.github_slug("https://github.com/richfrem/x") == "richfrem/x"
    assert ss.github_slug("git@example.com:x/y") == ""


def test_rewritten_markdown_links_do_not_count_as_changes(tmp_path):
    import sync_state as ss
    repo, home = tmp_path / "r", tmp_path / "h"
    (repo / "plugins/p/.apm/skills/s").mkdir(parents=True)
    (home / ".claude/skills/s").mkdir(parents=True)
    (repo / "plugins/p/.apm/skills/s/a.md").write_text("see ([x](../../t/x.md)) now")
    (home / ".claude/skills/s/a.md").write_text("see ([x](../../.apm/apm_modules/_local/p/t/x.md)) now")
    assert ss.content_matches_installed(str(repo), "plugins/p", "global", home) is True
    (home / ".claude/skills/s/a.md").write_text("see ([x](../../.apm/apm_modules/t/x.md)) later")
    assert ss.content_matches_installed(str(repo), "plugins/p", "global", home) is False
