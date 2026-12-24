"""
wsl_store.py
=====================================

Purpose:
    Secret storage for keychain_secrets.py inside WSL. Values are encrypted by Windows
    (DPAPI) through powershell.exe and saved in the Windows home folder, in the same
    ~/.shell-secrets files that keychain-secrets.ps1 uses.

Key Input Dependencies:
    - powershell.exe on PATH (WSL interop turned on)

Key Functions:
    is_wsl(): Detect WSL.
    get(), names(), put(), delete(): Storage access.
    lookup_line(): Build the startup-file line.

Script Dependencies:
    Python 3.9+ standard library only.
"""
import platform
import re
import subprocess
import sys
from typing import Optional

POWERSHELL = "powershell.exe"
TIMEOUT = 30
STORE = "$HOME/.shell-secrets"


# WSL kernels carry "microsoft" in their release name.
def is_wsl() -> bool:
    """Return True inside WSL."""
    return sys.platform == "linux" and "microsoft" in platform.release().lower()


# Code holds names only. Values travel on stdin, so they never show in a process list.
def run(code: str, stdin: str = "") -> Optional[str]:
    """Run PowerShell code and return its output, or None on failure."""
    try:
        result = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", code],
                                input=stdin, capture_output=True, text=True, errors="replace", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.replace("\r\n", "\n") if result.returncode == 0 else None


# No quotes inside, so the same text works in Python and in a startup file.
def read_code(name: str) -> str:
    """Return the PowerShell code that prints one value."""
    return (f"[Net.NetworkCredential]::new([string]::Empty,(Get-Content {STORE}/{name}.txt"
            "|ConvertTo-SecureString)).Password")


def get(name: str) -> Optional[str]:
    """Return the stored value, or None when it is missing or unreadable."""
    output = run("$ErrorActionPreference='Stop'; " + read_code(name))
    return output.rstrip("\n") or None if output else None


def names() -> list[str]:
    """Return the stored names."""
    output = run(f"Get-ChildItem {STORE}/*.txt -ErrorAction SilentlyContinue | ForEach-Object BaseName; exit 0")
    return sorted(n for n in (output or "").split() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n))


def put(name: str, value: str, replace: bool = False) -> bool:
    """Encrypt and save a value, then confirm it reads back."""
    guard = "" if replace else f"if (Test-Path {STORE}/{name}.txt) {{ exit 1 }}; "
    code = (f"$ErrorActionPreference='Stop'; {guard}[void](New-Item -ItemType Directory -Force {STORE}); "
            "$v=[Console]::In.ReadToEnd(); "
            f"$t=ConvertTo-SecureString $v -AsPlainText -Force|ConvertFrom-SecureString; "
            f"Set-Content {STORE}/{name}.txt $t")
    return run(code, value) is not None and get(name) == value


def delete(name: str) -> None:
    """Delete one stored value. Callers must have the owner's confirmation."""
    run(f"Remove-Item {STORE}/{name}.txt")


def lookup_line(name: str, prefix: str, suffix: str) -> str:
    """Return an export line that reads the value through Windows."""
    return (f"{prefix}{name}=\"$({POWERSHELL} -NoProfile -NonInteractive -Command '{read_code(name)}' "
            f"</dev/null | tr -d '\\r')\"{suffix}")
