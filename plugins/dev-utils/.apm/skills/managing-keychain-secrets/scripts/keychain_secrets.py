#!/usr/bin/env python3
"""
keychain_secrets.py
=====================================

Purpose:
    Move plain-text `export NAME="value"` keys from a shell startup file into the macOS
    login Keychain, one verified step at a time. Inside WSL the same commands use Windows
    encryption instead (wsl_store.py). Secret values are never printed.
    For Windows PowerShell use keychain-secrets.ps1.

Usage Examples:
    python3 scripts/keychain_secrets.py selftest
    python3 scripts/keychain_secrets.py list
    python3 scripts/keychain_secrets.py copy EXAMPLE_API_KEY
    python3 scripts/keychain_secrets.py copy --all
    python3 scripts/keychain_secrets.py switch EXAMPLE_API_KEY
    python3 scripts/keychain_secrets.py restore EXAMPLE_API_KEY

CLI Arguments:
    list            Show key names and where each one is stored. Changes nothing.
    copy            Add keys to Keychain and read each back. Does not edit the file.
    switch NAME     Replace one line with a Keychain lookup, test it, undo on failure.
    move NAME       copy and switch in one step, showing the state before and after.
    restore NAME    Put the plain-text value back in the file for one key.
    add NAME        Create a new key: hidden prompt, Keychain entry, lookup line.
    update NAME     Change a key's value in Keychain: hidden prompt.
    remove NAME --from file|keychain|both
                    Delete the line, the entry, or both, after typing the name.
    selftest        Full cycle with fake keys in a temporary file. Cleans up after itself.
    --file PATH     Shell startup file (default: ~/.zshrc; in WSL with bash, ~/.bashrc).

Key Input Dependencies:
    - ~/.zshrc, or the file given with --file
    - USER environment variable
    - macOS: /usr/bin/security, /bin/zsh. WSL: powershell.exe, and bash or zsh

Output:
    One line per key: status and name. Exit 0 on success, 1 on a problem, 2 on bad usage.

Key Functions:
    keychain_get(), keychain_names(), keychain_add(), keychain_delete(): Keychain access.
    parse(): Find exported secrets in a file.
    lookup_line(): Build the line that reads from Keychain.
    replace_line(): Rewrite one line safely.
    shell_value(): Read a variable as a new terminal would see it.
    cmd_list(), cmd_copy(), cmd_switch(), cmd_move(), cmd_restore(),
        cmd_selftest(): Commands.
    cmd_add(), cmd_update(), cmd_remove(): Create, change and delete one key.
    main(): Entry point.

Script Dependencies:
    Python 3.9+ standard library only.
"""
import argparse
import getpass
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple, Optional

import wsl_store

SECURITY = "/usr/bin/security"
WSL = wsl_store.is_wsl()
SHELL = "/bin/bash" if WSL and not os.environ.get("SHELL", "").endswith("zsh") else "/bin/zsh"
STARTUP_FILE = ".bashrc" if SHELL.endswith("bash") else ".zshrc"
SHELL_TIMEOUT = 30
MAX_LENGTH = 1500  # `security -i` reads limited line lengths; the hex form doubles the size.
SECRET_NAME = re.compile(r"(^|_)(TOKEN|KEY|SECRET|PASSWORD|PASSWD|CREDENTIALS?)(_|$)")
NOT_SECRET = re.compile(r"_(EXPIRY|EXPIRES|ID|PATH|FILE|DIR|URL|NAME)$")
VALID_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
EXPORT = re.compile(r"^(\s*export\s+)([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
# Only fixed values. Anything the shell would expand is left for a person to handle.
LITERAL = re.compile(r"""^(?:"([^"$`\\]*)"|'([^']*)'|([^\s"'$`\\#;&|()<>~*?\[\]{}!]+))(\s*(?:\s#.*)?)$""")
FAKE_KEYS = {
    "ZZ_SELFTEST_ONE_KEY": "fake-simple-12345",
    "ZZ_SELFTEST_TWO_KEY": "fake+with/slash=and==",
    "ZZ_SELFTEST_THREE_KEY": "fake with spaces & symbols #!%",
    "ZZ_SELFTEST_FOUR_KEY": "fake_" + "x9Y" * 60,
    "ZZ_SELFTEST_FIVE_KEY": "fake'single'quote",
}


class Entry(NamedTuple):
    """One export line. `value` is None unless it is a plain fixed value."""

    index: int
    name: str
    prefix: str
    value: Optional[str]
    suffix: str
    from_keychain: bool


# Account name used for every Keychain entry.
def account() -> str:
    """Return the current user name, refusing characters that need quoting."""
    user = os.environ.get("USER", "")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", user):
        sys.exit("ERROR: USER is missing or has unusual characters.")
    return user


# Read one secret.
def keychain_get(name: str) -> Optional[str]:
    """Return the stored value, or None when it is missing or unreadable."""
    if WSL:
        return wsl_store.get(name)
    result = subprocess.run([SECURITY, "find-generic-password", "-a", account(), "-s", name, "-w"],
                            capture_output=True, text=True)
    return result.stdout[:-1] if result.returncode == 0 else None


# Attributes only: without -d, dump-keychain does not read any stored value.
def keychain_names() -> list[str]:
    """Return this user's Keychain entry names that look like secret variables."""
    if WSL:
        return wsl_store.names()
    result = subprocess.run([SECURITY, "dump-keychain"], capture_output=True, text=True, errors="replace")
    names = set()
    for block in result.stdout.split("keychain: ")[1:]:
        service = re.search(r'"svce"<blob>="([A-Z_][A-Z0-9_]*)"', block)
        if service and f'"acct"<blob>="{account()}"' in block and SECRET_NAME.search(service.group(1)):
            names.add(service.group(1))
    return sorted(names)


# Add one secret. The value goes through stdin so it never shows in the process list.
def keychain_add(name: str, value: str, replace: bool = False) -> bool:
    """Store a value and confirm it reads back. Overwrites only when `replace` is True."""
    if len(value) > MAX_LENGTH:
        return False
    if WSL:
        return wsl_store.put(name, value, replace)
    flag = "-U " if replace else ""
    command = f'add-generic-password {flag}-a "{account()}" -s "{name}" -X {value.encode().hex()}\n'
    subprocess.run([SECURITY, "-i"], input=command, capture_output=True, text=True)
    return keychain_get(name) == value


# Callers must have the owner's confirmation, except selftest with its own fake entries.
def keychain_delete(name: str) -> None:
    """Delete one entry."""
    if WSL:
        return wsl_store.delete(name)
    subprocess.run([SECURITY, "delete-generic-password", "-a", account(), "-s", name], capture_output=True)


# The new form of the line.
def lookup_line(name: str, prefix: str = "export ", suffix: str = "") -> str:
    """Return an export line that reads the value from Keychain."""
    if WSL:
        return wsl_store.lookup_line(name, prefix, suffix)
    return f'{prefix}{name}="$(security find-generic-password -a "$USER" -s "{name}" -w)"{suffix}'


# Keep line endings so the rest of the file stays byte-for-byte the same.
def read_lines(path: Path) -> list[str]:
    """Return the file's lines with their endings."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read().splitlines(keepends=True)


# Find secrets by name, or the exact names asked for.
def parse(path: Path, names: Optional[list[str]] = None) -> list[Entry]:
    """Return the matching export lines in file order."""
    found = []
    for index, line in enumerate(read_lines(path)):
        match = EXPORT.match(line.rstrip("\r\n"))
        if not match:
            continue
        prefix, name, raw = match.groups()
        looks_secret = bool(SECRET_NAME.search(name)) and not NOT_SECRET.search(name)
        if (name not in names) if names else not looks_secret:
            continue
        literal = LITERAL.match(raw)
        value = next((g for g in literal.groups()[:3] if g is not None), None) if literal else None
        # Keychain prints non-ASCII values as hex, so they would not read back correctly.
        if value is not None and not re.fullmatch(r"[ -~]+", value):
            value = None
        expected = lookup_line(name, prefix)
        found.append(Entry(index, name, prefix, value, literal.group(4) if literal else "",
                           line.startswith(expected)))
    return found


# A name must appear exactly once before its line is touched.
def single(path: Path, name: str) -> Optional[Entry]:
    """Return the only entry for a name, or None after explaining the problem."""
    entries = parse(path, [name])
    if len(entries) == 1:
        return entries[0]
    print(f"STOP     {name}: found {len(entries)} export lines, expected 1")
    return None


# Write a complete temporary file, then swap it in, so a crash cannot leave half a file.
def write_lines(path: Path, lines: list[str]) -> None:
    """Write the whole file in one step and keep its mode."""
    target = path.resolve()
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".keychain-secrets-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as output:
            output.write("".join(lines))
        os.chmod(temporary, target.stat().st_mode & 0o7777)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


# Everything except this line stays the same.
def replace_line(path: Path, index: int, new_line: str) -> str:
    """Replace one line and return the old line."""
    lines = read_lines(path)
    old = lines[index]
    ending = old[len(old.rstrip("\r\n")):]
    lines[index] = new_line.rstrip("\r\n") + ending
    write_lines(path, lines)
    return old


# Start clean, so a value inherited from this terminal cannot hide a failure.
def shell_value(path: Path, name: str) -> Optional[str]:
    """Return what a program sees after a new shell loads the file, or None."""
    env = {k: os.environ[k] for k in ("HOME", "USER") if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", TERM="xterm")
    if WSL:  # Windows programs are found through PATH and the WSL variables.
        env.update({k: v for k, v in os.environ.items() if k == "PATH" or k.startswith("WSL")})
    script = 'source "$1" >/dev/null 2>&1; printf "@@VALUE\\n"; /usr/bin/printenv "$2"'
    options = ["--norc", "--noprofile", "-ic"] if SHELL.endswith("bash") else ["-fic"]
    try:
        result = subprocess.run([SHELL, *options, script, "shell", str(path), name], env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=SHELL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None
    _, marker, value = result.stdout.rpartition("@@VALUE\n")
    return value[:-1] if marker and value else None


# Shared by list and move.
def state(entry: Entry) -> str:
    """Return where one key is stored now."""
    stored = keychain_get(entry.name)
    if entry.from_keychain:
        return "KEYCHAIN" if stored is not None else "MISSING"
    if entry.value is None:
        return "BY HAND"
    return "PLAIN" if stored is None else "COPIED" if stored == entry.value else "DIFFERS"


# Read-only overview.
def cmd_list(path: Path) -> int:
    """Print each key's name, line number and state."""
    entries = parse(path)
    for entry in entries:
        print(f"{state(entry):<9}{entry.name} (line {entry.index + 1})")
    in_file = {line_match.group(2) for line in read_lines(path) if (line_match := EXPORT.match(line.rstrip("\r\n")))}
    saved = [name for name in keychain_names() if name not in in_file]
    for name in saved:
        print(f"{'SAVED':<9}{name} (Keychain only)")
    print(f"\n{len(entries) + len(saved)} keys. Nothing was changed.")
    return 0


# Adds copies only. The file is not edited.
def cmd_copy(path: Path, names: Optional[list[str]]) -> int:
    """Copy keys to Keychain, skipping anything unclear or already different."""
    entries = parse(path, names)
    counts = {e.name: sum(o.name == e.name for o in entries) for e in entries}
    problems = 0
    for name in names or []:
        if name not in counts:
            print(f"SKIP     {name}: not exported in this file")
            problems += 1
    for name, count in counts.items():
        entry = next(e for e in entries if e.name == name)
        stored = keychain_get(name)
        if count == 1 and entry.from_keychain:
            print(f"ALREADY  {name}")
        elif count > 1 or entry.value is None:
            print(f"SKIP     {name}: set more than once, empty, or not a plain value")
            problems += 1
        elif stored == entry.value:
            print(f"ALREADY  {name}")
        elif stored is not None:
            print(f"SKIP     {name}: Keychain has a different value; not overwritten")
            problems += 1
        elif keychain_add(name, entry.value):
            print(f"COPIED   {name}")
        else:
            print(f"FAILED   {name}")
            problems += 1
    print("\nThe file was not changed.")
    return 1 if problems else 0


# One key per run, so the owner can test the program that uses it.
def cmd_switch(path: Path, name: str) -> int:
    """Swap one plain line for a Keychain lookup and undo it if the test fails."""
    entry = single(path, name)
    if entry is None:
        return 1
    if entry.from_keychain:
        print(f"ALREADY  {name}")
        return 0
    if entry.value is None:
        print(f"STOP     {name}: not a plain value; change it by hand")
        return 1
    if keychain_get(name) != entry.value:
        print(f"STOP     {name}: run copy first; Keychain does not hold the same value")
        return 1
    if shell_value(path, name) != entry.value:
        print(f"STOP     {name}: another line changes it, so the result could not be checked")
        return 1
    old = replace_line(path, entry.index, lookup_line(name, entry.prefix, entry.suffix))
    if shell_value(path, name) == entry.value:
        print(f"SWITCHED {name}: a new terminal gets the same value. Now test the program that uses it.")
        return 0
    replace_line(path, entry.index, old)
    print(f"UNDONE   {name}: the test failed, so the original line was put back")
    return 1


# Copy and switch in one command, with the state shown before and after.
def cmd_move(path: Path, name: str) -> int:
    """Add one key to Keychain, then replace its line with a checked lookup."""
    entry = single(path, name)
    if entry is None:
        return 1
    print(f"BEFORE   {name}: {state(entry)}")
    if not entry.from_keychain and cmd_copy(path, [name]) != 0:
        return 1
    result = cmd_switch(path, name)
    print(f"AFTER    {name}: {state(parse(path, [name])[0])}")
    return result


# The way back.
def cmd_restore(path: Path, name: str) -> int:
    """Write the Keychain value back into the file as plain text."""
    entry = single(path, name)
    value = keychain_get(name)
    if entry is None:
        return 1
    if not entry.from_keychain or value is None:
        print(f"STOP     {name}: the line is not a Keychain lookup, or Keychain has no value")
        return 1
    quote = '"' if not re.search(r'["$`\\]', value) else "'"
    if quote in value:
        print(f"STOP     {name}: the value has mixed quotes; restore it by hand")
        return 1
    replace_line(path, entry.index, f"{entry.prefix}{name}={quote}{value}{quote}")
    print(f"RESTORED {name}: the value is plain text in the file again. The Keychain copy was kept.")
    return 0


# The value is typed by the owner and never shown.
def ask_value(name: str) -> Optional[str]:
    """Return a value typed twice at a hidden prompt, or None."""
    if not sys.stdin.isatty():
        print("STOP     run this yourself in a terminal; the value is typed at a hidden prompt")
        return None
    value = getpass.getpass(f"Value for {name} (hidden): ")
    if not re.fullmatch(r"[ -~]+", value) or len(value) > MAX_LENGTH:
        print(f"STOP     {name}: empty, too long, or has characters outside plain ASCII")
        return None
    if getpass.getpass("Same value again: ") != value:
        print(f"STOP     {name}: the two values did not match")
        return None
    return value


# Deleting needs a person who types the name.
def confirm(name: str, what: str) -> bool:
    """Return True only when the owner types the exact name in a terminal."""
    if not sys.stdin.isatty():
        print("STOP     run this yourself in a terminal; it asks you to type the name")
        return False
    print(f"This permanently deletes {what}. It cannot be undone.")
    return input(f"Type {name} to delete: ").strip() == name


# Create.
def cmd_add(path: Path, name: str) -> int:
    """Store a new key and append its lookup line."""
    if parse(path, [name]) or keychain_get(name) is not None:
        print(f"STOP     {name}: already exists; use update, or copy and switch")
        return 1
    value = ask_value(name)
    if value is None:
        return 1
    if not keychain_add(name, value):
        print(f"FAILED   {name}: Keychain did not store it; the file was not changed")
        return 1
    lines = read_lines(path)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    write_lines(path, lines + [lookup_line(name) + "\n"])
    if shell_value(path, name) != value:
        print(f"CHECK    {name}: saved, but a new terminal does not get the value yet")
        return 1
    print(f"ADDED    {name}: open a new terminal to use it")
    return 0


# Update. The lookup line never changes, so only Keychain is written.
def cmd_update(path: Path, name: str) -> int:
    """Change the value held in Keychain."""
    if keychain_get(name) is None:
        print(f"STOP     {name}: not in Keychain; use add, or copy")
        return 1
    if any(not e.from_keychain for e in parse(path, [name])):
        print(f"STOP     {name}: the file does not read this key from Keychain; run switch first")
        return 1
    value = ask_value(name)
    if value is None:
        return 1
    if not keychain_add(name, value, replace=True):
        print(f"FAILED   {name}: Keychain does not hold the new value; run update again")
        return 1
    print(f"UPDATED  {name}: open a new terminal and restart programs that use it")
    return 0


# Delete. Refuses to leave a broken lookup or to drop the only copy by accident.
def cmd_remove(path: Path, name: str, place: str) -> int:
    """Delete the startup-file line, the Keychain entry, or both."""
    entries, stored = parse(path, [name]), keychain_get(name)
    from_file, from_keychain = place in ("file", "both"), place in ("keychain", "both")
    if (from_file and not entries and place == "file") or (place == "keychain" and stored is None):
        print(f"STOP     {name}: not found there")
        return 1
    if not entries and stored is None:
        print(f"STOP     {name}: not found")
        return 1
    if place == "keychain" and any(e.from_keychain for e in entries):
        print(f"STOP     {name}: the file still reads it from Keychain; use --from both, or restore first")
        return 1
    if place == "file" and any(not e.from_keychain and (e.value is None or e.value != stored) for e in entries):
        print(f"STOP     {name}: Keychain has no matching copy; run copy first, or use --from both")
        return 1
    what = {"file": "its line in the startup file", "keychain": "its Keychain entry",
            "both": "its line and its Keychain entry"}[place]
    if not confirm(name, what):
        print(f"KEPT     {name}: nothing was deleted")
        return 1
    if from_file and entries:
        skip = {e.index for e in entries}
        write_lines(path, [line for i, line in enumerate(read_lines(path)) if i not in skip])
    if from_keychain and stored is not None:
        keychain_delete(name)
        if keychain_get(name) is not None:
            print(f"FAILED   {name}: the Keychain entry is still there")
            return 1
    print(f"REMOVED  {name}: {what}")
    return 0


# Real Keychain, fake keys, temporary file.
def cmd_selftest() -> int:
    """Run copy, switch and restore on fake keys, then remove them."""
    clash = [n for n in FAKE_KEYS if keychain_get(n) is not None]
    if clash:
        print("STOP     fake test entries already exist in Keychain: " + ", ".join(clash))
        return 1
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "zshrc"
        original = "# before\n" + "".join(f'export {n}="{v}"\n' for n, v in FAKE_KEYS.items()) + "# after\n"
        path.write_text(original, encoding="utf-8")
        try:
            ok = cmd_copy(path, None) == 0 and path.read_text(encoding="utf-8") == original
            ok = all([cmd_switch(path, n) == 0 for n in FAKE_KEYS]) and ok
            ok = not any(v in path.read_text(encoding="utf-8") for v in FAKE_KEYS.values()) and ok
            ok = all([shell_value(path, n) == v for n, v in FAKE_KEYS.items()]) and ok
            ok = all([cmd_restore(path, n) == 0 for n in FAKE_KEYS]) and ok
            ok = path.read_text(encoding="utf-8") == original and ok
        finally:
            for name in FAKE_KEYS:
                keychain_delete(name)
    ok = all([keychain_get(n) is None for n in FAKE_KEYS]) and ok
    print("\nSELFTEST " + ("PASSED" if ok else "FAILED") + ". Fake keys removed; your file was not touched.")
    return 0 if ok else 1


# Command line.
def main(argv: Optional[list[str]] = None) -> int:
    """Parse arguments and run one command."""
    parser = argparse.ArgumentParser(description="Move keys from a shell startup file into macOS Keychain, or Windows encryption in WSL.")
    parser.add_argument("--file", type=Path, default=Path.home() / STARTUP_FILE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("selftest")
    copy = commands.add_parser("copy")
    copy.add_argument("names", nargs="*")
    copy.add_argument("--all", action="store_true")
    for command in ("switch", "move", "restore", "add", "update", "remove"):
        commands.add_parser(command).add_argument("name")
    commands.choices["remove"].add_argument("--from", dest="place", required=True,
                                            choices=("file", "keychain", "both"))
    args = parser.parse_args(argv)
    names = getattr(args, "names", None) or ([args.name] if hasattr(args, "name") else [])
    if any(not VALID_NAME.fullmatch(n) for n in names):
        parser.error("give variable names only, never values")
    if args.command == "copy" and bool(args.names) == args.all:
        parser.error("copy needs key names, or --all")
    if sys.platform != "darwin" and not WSL:
        print("ERROR: this script is for macOS and WSL. See references/platforms.md.", file=sys.stderr)
        return 2
    if args.command == "selftest":
        return cmd_selftest()
    if not args.file.is_file():
        parser.error(f"file not found: {args.file}")
    if args.command == "list":
        return cmd_list(args.file)
    if args.command == "copy":
        return cmd_copy(args.file, None if args.all else args.names)
    if args.command == "remove":
        return cmd_remove(args.file, args.name, args.place)
    single_key = {"switch": cmd_switch, "move": cmd_move, "restore": cmd_restore,
                  "add": cmd_add, "update": cmd_update}
    return single_key[args.command](args.file, args.name)


if __name__ == "__main__":
    sys.exit(main())
