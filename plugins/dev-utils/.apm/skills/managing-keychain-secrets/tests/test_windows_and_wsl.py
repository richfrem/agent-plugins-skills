"""
test_windows_and_wsl.py
=====================================

Purpose:
    Run the PowerShell script and the WSL storage for real, with fake keys, a temporary
    home folder and PowerShell 7 (pwsh). Skipped when pwsh is missing. Away from Windows
    this checks the logic only: the values are not encrypted there.

Key Input Dependencies:
    ../scripts/keychain-secrets.ps1, ../scripts/keychain_secrets.py, ../scripts/wsl_store.py,
    pytest, pwsh, bash

Key Functions:
    home(): Temporary home folder fixture.
    ps(): Run the PowerShell script.
    terminal(): Run a command in a terminal and answer its prompts.
"""
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PWSH = shutil.which("pwsh")
VALUE = "fake-value 1'2+/="
pytestmark = pytest.mark.skipif(PWSH is None or os.name == "nt", reason="needs pwsh on macOS or Linux")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary home folder, and pretend pwsh is powershell.exe."""
    tools = tmp_path / "tools"
    tools.mkdir()
    shim = tools / "powershell.exe"
    shim.write_text(f'#!/bin/sh\nexec "{PWSH}" "$@"\n')
    shim.chmod(0o755)
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    monkeypatch.setenv("KEYCHAIN_SECRETS_UNENCRYPTED_TEST", "1")
    monkeypatch.setenv("POWERSHELL_TELEMETRY_OPTOUT", "1")
    return folder


def ps_command(home: Path, *args: str) -> list[str]:
    """Build the command line for the PowerShell script."""
    return [PWSH, "-NoProfile", "-File", str(SCRIPTS / "keychain-secrets.ps1"), *args,
            "-ProfilePath", str(home / "profile.ps1")]


def ps(home: Path, *args: str) -> "tuple[int, str]":
    """Run the PowerShell script without a terminal."""
    result = subprocess.run(ps_command(home, *args), capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=60)
    return result.returncode, result.stdout + result.stderr


def terminal(command: list[str], answers: "list[tuple[str, str]]") -> "tuple[int, str]":
    """Run a command in a pseudo-terminal, answering each prompt in turn."""
    import pty
    pid, handle = pty.fork()
    if pid == 0:
        os.execv(command[0], command)
    output, position, deadline = "", 0, time.time() + 40
    while time.time() < deadline:
        if select.select([handle], [], [], 0.3)[0]:
            try:
                data = os.read(handle, 4096)
            except OSError:
                break
            if not data:
                break
            if b"\x1b[6n" in data:  # PowerShell asks where the cursor is and waits for the answer.
                os.write(handle, b"\x1b[1;1R")
            output += data.decode(errors="replace")
            if answers and answers[0][0] in output[position:]:
                position = len(output)
                time.sleep(0.3)
                os.write(handle, (answers.pop(0)[1] + "\r").encode())
    else:
        os.kill(pid, signal.SIGKILL)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), output


def test_powershell_selftest(home: Path) -> None:
    """The built-in fake-key cycle passes."""
    code, output = ps(home, "selftest")
    assert code == 0 and "SELFTEST PASSED" in output, output


def test_powershell_move_and_restore_keep_other_bytes(home: Path) -> None:
    """Move changes one line, never prints the value, and restore reverses it."""
    profile = home / "profile.ps1"
    original = b"# caf\xe9 \xe2\x82\xac\r\n$env:ORDER_API_KEY = \"" + VALUE.encode() + b"\"\r\nSet-Alias x y"
    profile.write_bytes(original)
    before, moved, after = ps(home, "list"), ps(home, "move", "ORDER_API_KEY"), ps(home, "list")
    assert "PLAIN    ORDER_API_KEY" in before[1] and "STORED   ORDER_API_KEY" in after[1]
    assert moved[0] == 0 and "AFTER    ORDER_API_KEY: STORED" in moved[1], moved[1]
    assert VALUE not in before[1] + moved[1] + after[1] and VALUE.encode() not in profile.read_bytes()
    assert ps(home, "restore", "ORDER_API_KEY")[0] == 0
    assert profile.read_bytes() == original


def test_powershell_refuses_unclear_cases(home: Path) -> None:
    """Computed, repeated and different values are left alone, and pipes cannot delete."""
    profile = home / "profile.ps1"
    profile.write_text('$env:A_KEY = "$other"\n$env:B_KEY = "x"\n$env:B_KEY = "y"\n$env:C_KEY = \'ok\'\n')
    before = profile.read_bytes()
    assert ps(home, "copy", "-All")[0] == 1
    assert sorted(p.name for p in (home / ".shell-secrets").iterdir()) == ["C_KEY.txt"]
    assert ps(home, "switch", "A_KEY")[0] == 1 and ps(home, "switch", "B_KEY")[0] == 1
    assert ps(home, "remove", "C_KEY", "-From", "both")[0] == 1
    assert ps(home, "move", "NAME=value")[0] == 2
    assert profile.read_bytes() == before


def test_powershell_add_update_remove(home: Path) -> None:
    """Prompts work in a terminal, hide the value, and removal needs the name."""
    def typed(value: str) -> "list[tuple[str, str]]":
        """Answer both hidden prompts."""
        return [("(hidden)", value), ("again", value)]

    code, output = terminal(ps_command(home, "add", "ORDER_API_KEY"), typed("first-fake"))
    assert code == 0 and "ADDED" in output and "first-fake" not in output, output
    code, output = terminal(ps_command(home, "update", "ORDER_API_KEY"), typed("second-fake"))
    assert code == 0 and "UPDATED" in output and "second-fake" not in output, output
    assert ps(home, "remove", "ORDER_API_KEY", "-From", "store")[0] == 1
    remove = ps_command(home, "remove", "ORDER_API_KEY", "-From", "both")
    assert "KEPT" in terminal(remove, [("to delete", "yes")])[1]
    code, output = terminal(remove, [("to delete", "ORDER_API_KEY")])
    assert code == 0 and "REMOVED" in output, output
    assert (home / "profile.ps1").read_text() == "" and not list((home / ".shell-secrets").iterdir())


def test_powershell_needs_windows(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real use is refused where values would not be encrypted."""
    monkeypatch.delenv("KEYCHAIN_SECRETS_UNENCRYPTED_TEST")
    assert ps(home, "list")[0] == 2


def test_wsl_cycle(home: Path) -> None:
    """The Python script's self-test, move and restore work with the WSL storage and bash."""
    startup = home / ".bashrc"
    startup.write_text(f'case $- in *i*) ;; *) return;; esac\nexport ORDER_API_KEY="{VALUE}"\n')
    original = startup.read_bytes()
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import wsl_store; wsl_store.is_wsl = lambda: True; "
            "import keychain_secrets as k; "
            "[k.FAKE_KEYS.pop(n) for n in list(k.FAKE_KEYS)[2:]]; sys.exit(k.main())")

    def run(*args: str) -> "tuple[int, str]":
        """Run keychain_secrets.py as if inside WSL."""
        env = {**os.environ, "SHELL": "/bin/bash"}
        result = subprocess.run([sys.executable, "-c", code, str(SCRIPTS), *args], env=env, capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, timeout=100)
        return result.returncode, result.stdout + result.stderr

    status, output = run("move", "ORDER_API_KEY")
    assert status == 0 and "AFTER    ORDER_API_KEY: KEYCHAIN" in output and VALUE not in output, output
    assert VALUE not in startup.read_text() and "powershell.exe" in startup.read_text()
    assert run("restore", "ORDER_API_KEY")[0] == 0 and startup.read_bytes() == original
    status, output = run("selftest")
    assert status == 0 and "SELFTEST PASSED" in output, output
    assert [p.name for p in (home / ".shell-secrets").iterdir()] == ["ORDER_API_KEY.txt"]
