#!/usr/bin/env python3
"""List and clone Copilot Studio agents (YAML code) from a Dataverse environment with the Power Platform CLI.

    python download_agents.py list  --environment <ENV-ID-or-URL> [--login]
    python download_agents.py clone --environment <ENV-ID-or-URL> --all   --output-dir <dir> [--execute]
    python download_agents.py clone --environment <ENV-ID-or-URL> --bot <id-or-schema> [--bot ...] --output-dir <dir> [--execute]

Read-only against the tenant (`pac copilot list` / `pac copilot clone`); never pushes, publishes or deletes.
`clone` is a dry run (prints the pac commands) until --execute is given. The environment is always
required and never inferred.

Dependencies
  * Python 3.9+ (standard library only).
  * Power Platform CLI `pac` 2.x with the `pac copilot` commands (tested 2.16.1; needs the .NET 10 SDK
    for the dotnet-tool install). Install: `dotnet tool install --global Microsoft.PowerApps.CLI.Tool`
    (see references/deploy-with-pac.md section 3). Verify: `pac copilot --help`.
  * A Microsoft Entra account with access to the environment (interactive browser sign-in).

The environment ID is in the Copilot Studio URL:
  https://copilotstudio.microsoft.com/environments/<ENV-ID>/agents
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROW = re.compile(r"^(?P<name>.+?)\s+(?P<id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s", re.I)


def pac(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    exe = shutil.which("pac")
    if not exe:
        sys.exit("pac not found. Install: dotnet tool install --global Microsoft.PowerApps.CLI.Tool "
                 "(then open a NEW terminal). See references/deploy-with-pac.md section 3.")
    return subprocess.run([exe, *args], text=True, capture_output=capture)


def ensure_auth(environment: str, login: bool) -> None:
    if login:
        if pac("auth", "create", "--environment", environment).returncode != 0:
            sys.exit("pac auth create failed.")
        return
    out = pac("auth", "list", capture=True).stdout or ""
    if not re.search(r"https?://", out):
        sys.exit("No pac auth profile found. Re-run with --login.")


def list_agents(environment: str) -> list[tuple[str, str]]:
    r = pac("copilot", "list", "--environment", environment, capture=True)
    if r.returncode != 0:
        sys.exit(f"pac copilot list failed:\n{r.stdout}\n{r.stderr}")
    return [(m["name"].strip(), m["id"]) for m in map(ROW.match, r.stdout.splitlines()) if m]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["list", "clone"])
    ap.add_argument("--environment", required=True, help="Dataverse environment GUID or https URL (never inferred)")
    ap.add_argument("--login", action="store_true", help="run `pac auth create` first (interactive)")
    ap.add_argument("--all", action="store_true", help="clone every agent in the environment")
    ap.add_argument("--bot", action="append", default=[], help="agent id or schema name (repeatable)")
    ap.add_argument("--output-dir", default="copilot-studio-agents")
    ap.add_argument("--execute", action="store_true", help="actually clone (default: print commands only)")
    a = ap.parse_args()

    ensure_auth(a.environment, a.login)

    if a.command == "list":
        for name, bid in list_agents(a.environment):
            print(f"{bid}  {name}")
        return 0

    if not a.all and not a.bot:
        ap.error("clone needs --all or --bot")
    bots = [i for _, i in list_agents(a.environment)] if a.all else a.bot
    out = Path(a.output_dir).resolve()
    print(f"{len(bots)} agent(s) -> {out}")
    failed = 0
    for b in bots:
        cmd = ["copilot", "clone", "--bot", b, "--output-dir", str(out), "--environment", a.environment]
        if not a.execute:
            print("[DRY RUN] pac " + " ".join(cmd))
            continue
        out.mkdir(parents=True, exist_ok=True)
        if pac(*cmd).returncode != 0:
            failed += 1
            print(f"WARNING: clone of {b} failed", file=sys.stderr)
    if not a.execute:
        print("Dry run only. Add --execute to clone.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
