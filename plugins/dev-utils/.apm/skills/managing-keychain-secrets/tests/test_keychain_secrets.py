"""
test_keychain_secrets.py
=====================================

Purpose:
    Offline tests for keychain_secrets.py. Keychain and the shell are replaced with
    stand-ins, so these run on any platform and touch no real secrets.

Key Input Dependencies:
    ../scripts/keychain_secrets.py, pytest

Key Functions:
    vault(): In-memory Keychain fixture.
    write(): Create a startup file.
    test_*(): One behaviour each.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import keychain_secrets as ks  # noqa: E402

VALUE = "fake-value-123"


@pytest.fixture
def vault(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Replace Keychain and zsh with an in-memory store."""
    store: dict[str, str] = {}

    def add(name: str, value: str, replace: bool = False) -> bool:
        """Store a value."""
        store[name] = value
        return True

    def shell(path: Path, name: str) -> "str | None":
        """Resolve a variable the way the shell would."""
        entry = ks.parse(path, [name])[-1]
        return store.get(name) if entry.from_keychain else entry.value

    monkeypatch.setattr(ks, "keychain_get", store.get)
    monkeypatch.setattr(ks, "keychain_add", add)
    monkeypatch.setattr(ks, "keychain_names", lambda: sorted(store))
    monkeypatch.setattr(ks, "keychain_delete", lambda name: store.pop(name, None))
    monkeypatch.setattr(ks, "shell_value", shell)
    monkeypatch.setattr(ks.sys, "platform", "darwin")
    return store


def write(tmp_path: Path, text: str) -> Path:
    """Write a startup file and return its path."""
    path = tmp_path / "zshrc"
    path.write_bytes(text.encode())
    return path


@pytest.mark.parametrize("raw,expected", [
    ('"a b#c"', "a b#c"), ("'$literal'", "$literal"), ("plain # note", "plain"),
    ('"$OTHER"', None), ("$(cmd)", None), ('""', None), ('"a" "b"', None), ('"café"', None), ("~/x", None),
])
def test_only_fixed_values_are_read(tmp_path: Path, raw: str, expected: "str | None") -> None:
    """Anything the shell would expand is left alone."""
    assert ks.parse(write(tmp_path, f"export ORDER_API_KEY={raw}\n"))[0].value == expected


def test_names_are_matched_by_word(tmp_path: Path) -> None:
    """PATH, expiry dates and similar names are not secrets."""
    text = "export PATH=/bin\nexport MONKEY=x\nexport ORDER_KEY_EXPIRY=x\nexport ORDER_KEY_TEST=x\nexport RETURNS_TOKEN=x\n"
    assert [e.name for e in ks.parse(write(tmp_path, text))] == ["ORDER_KEY_TEST", "RETURNS_TOKEN"]


def test_output_never_contains_a_value(tmp_path: Path, vault: dict, capsys: pytest.CaptureFixture) -> None:
    """No command prints the secret."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    for command in (["list"], ["copy", "--all"], ["switch", "ORDER_API_KEY"], ["restore", "ORDER_API_KEY"]):
        assert ks.main(["--file", str(path), *command]) == 0
    output = capsys.readouterr()
    assert VALUE not in output.out + output.err


def test_copy_leaves_file_alone_and_never_overwrites(tmp_path: Path, vault: dict) -> None:
    """A different stored value is kept and reported."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    before = path.read_bytes()
    vault["ORDER_API_KEY"] = "older"
    assert ks.main(["--file", str(path), "copy", "--all"]) == 1
    assert vault["ORDER_API_KEY"] == "older" and path.read_bytes() == before


def test_switch_changes_one_line_and_restore_undoes_it(tmp_path: Path, vault: dict) -> None:
    """Every other byte, and the file mode, stays the same."""
    path = write(tmp_path, f'# top\r\n  export ORDER_API_KEY="{VALUE}" # note\nalias x=y')
    path.chmod(0o600)
    vault["ORDER_API_KEY"] = VALUE
    assert ks.main(["--file", str(path), "switch", "ORDER_API_KEY"]) == 0
    text = path.read_bytes().decode()
    assert VALUE not in text and text.startswith("# top\r\n  export ") and text.endswith(" # note\nalias x=y")
    assert path.stat().st_mode & 0o777 == 0o600
    assert ks.main(["--file", str(path), "restore", "ORDER_API_KEY"]) == 0
    assert VALUE in path.read_text()


def test_switch_needs_a_matching_copy(tmp_path: Path, vault: dict) -> None:
    """The line is not touched before the value is safely stored."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    before = path.read_bytes()
    assert ks.main(["--file", str(path), "switch", "ORDER_API_KEY"]) == 1
    assert path.read_bytes() == before


def test_failed_check_puts_the_line_back(tmp_path: Path, vault: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed lookup leaves the file as it was."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    before = path.read_bytes()
    vault["ORDER_API_KEY"] = VALUE
    answers = iter([VALUE, None])
    monkeypatch.setattr(ks, "shell_value", lambda *_: next(answers))
    assert ks.main(["--file", str(path), "switch", "ORDER_API_KEY"]) == 1
    assert path.read_bytes() == before


def test_duplicate_names_stop(tmp_path: Path, vault: dict) -> None:
    """A key set twice needs a person."""
    path = write(tmp_path, "export ORDER_API_KEY=a\nexport ORDER_API_KEY=b\n")
    assert ks.main(["--file", str(path), "copy", "--all"]) == 1
    assert ks.main(["--file", str(path), "switch", "ORDER_API_KEY"]) == 1
    assert vault == {}


def test_symlinked_file_stays_a_symlink(tmp_path: Path) -> None:
    """Dotfile managers link this file; the link must survive."""
    real = write(tmp_path, "export A_KEY=x\n")
    link = tmp_path / "link"
    link.symlink_to(real)
    ks.replace_line(link, 0, "export A_KEY=y")
    assert link.is_symlink() and real.read_text() == "export A_KEY=y\n"


def test_values_and_other_platforms_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Arguments are names only, and the script is for macOS only."""
    with pytest.raises(SystemExit):
        ks.main(["copy", "NAME=value"])
    monkeypatch.setattr(ks.sys, "platform", "linux")
    assert ks.main(["list"]) == 2


def test_add_update_and_remove(tmp_path: Path, vault: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key can be created, changed and deleted, leaving the rest of the file alone."""
    path = write(tmp_path, "alias x=y")
    run = lambda *a: ks.main(["--file", str(path), *a])  # noqa: E731
    monkeypatch.setattr(ks, "ask_value", lambda _: "first")
    assert run("add", "ORDER_API_KEY") == 0 and vault == {"ORDER_API_KEY": "first"}
    assert path.read_text() == "alias x=y\n" + ks.lookup_line("ORDER_API_KEY") + "\n"
    assert run("add", "ORDER_API_KEY") == 1
    monkeypatch.setattr(ks, "ask_value", lambda _: "second")
    assert run("update", "ORDER_API_KEY") == 0 and vault == {"ORDER_API_KEY": "second"}
    monkeypatch.setattr(ks, "confirm", lambda *_: True)
    assert run("remove", "ORDER_API_KEY", "--from", "keychain") == 1 and vault
    assert run("remove", "ORDER_API_KEY", "--from", "both") == 0
    assert vault == {} and path.read_text() == "alias x=y\n"


def test_remove_protects_the_only_copy(tmp_path: Path, vault: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """A plain line is not deleted unless Keychain holds the same value."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    monkeypatch.setattr(ks, "confirm", lambda *_: True)
    assert ks.main(["--file", str(path), "remove", "ORDER_API_KEY", "--from", "file"]) == 1
    assert VALUE in path.read_text()


def test_no_terminal_means_no_change(tmp_path: Path, vault: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """An agent or a pipe cannot confirm a deletion or supply a value."""
    path = write(tmp_path, ks.lookup_line("ORDER_API_KEY") + "\n")
    vault["ORDER_API_KEY"] = VALUE
    monkeypatch.setattr(ks.sys.stdin, "isatty", lambda: False, raising=False)
    for command in (["update", "ORDER_API_KEY"], ["add", "OTHER_KEY"], ["remove", "ORDER_API_KEY", "--from", "both"]):
        assert ks.main(["--file", str(path), *command]) == 1
    assert vault == {"ORDER_API_KEY": VALUE} and "ORDER_API_KEY" in path.read_text()


def test_list_shows_keychain_only_names(tmp_path: Path, vault: dict, capsys: pytest.CaptureFixture) -> None:
    """A saved key with no line in the file is still listed."""
    vault["ORDER_API_KEY"] = VALUE
    assert ks.main(["--file", str(write(tmp_path, "")), "list"]) == 0
    assert "SAVED    ORDER_API_KEY" in capsys.readouterr().out


def test_move_shows_state_before_and_after(tmp_path: Path, vault: dict, capsys: pytest.CaptureFixture) -> None:
    """Move copies the key, swaps the line and reports both states."""
    path = write(tmp_path, f'export ORDER_API_KEY="{VALUE}"\n')
    assert ks.main(["--file", str(path), "move", "ORDER_API_KEY"]) == 0
    output = capsys.readouterr().out
    assert "BEFORE   ORDER_API_KEY: PLAIN" in output and "AFTER    ORDER_API_KEY: KEYCHAIN" in output
    assert vault == {"ORDER_API_KEY": VALUE} and VALUE not in path.read_text() + output
