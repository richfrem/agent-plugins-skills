#!/usr/bin/env python3
"""Push locally edited Copilot Studio agent workspaces (cloned with download_agents.py) back to the
environment they came from, with the Power Platform CLI. Companion to download_agents.py.

    python push_agents.py --environment <ENV-ID> --path <folder-of-clones> --all                 # dry run
    python push_agents.py --environment <ENV-ID> --path <folder-of-clones> --agent SourceAgent    # dry run
    python push_agents.py ... --execute --confirm-token PUSH-COPILOT-AGENTS [--publish] [--overwrite]

WRITES TO THE TENANT. Dry run by default (lists each workspace, checks it, prints the pac command).
A live push needs --execute AND --confirm-token PUSH-COPILOT-AGENTS; the environment owner runs it
after reviewing the dry run.

Per-workspace safety checks (a failure skips that agent only):
  * the folder is a workspace: settings.mcs.y(a)ml and .mcs/conn.json exist;
  * .mcs/conn.json EnvironmentId equals --environment (a clone is only pushed back to the environment it
    came from, so a wrong environment is refused).
`pac copilot push` stops if the server changed since your last pull: re-run download_agents.py, re-apply
your edit, push again. --overwrite replaces cloud copies that changed since your pull (use with care).
After a push check the agent in Copilot Studio (knowledge Ready, run the tests); --publish also runs
`pac copilot publish`. Never treat the push output alone as proof the agent works.

Dependencies: Python 3.9+ (standard library only); Power Platform CLI `pac` 2.x with `pac copilot push|publish`
(see references/deploy-with-pac.md section 3); a pac sign-in with maker access (`pac auth create`).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOKEN = "PUSH-COPILOT-AGENTS"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--environment", required=True, help="Dataverse environment GUID; must match each clone")
    ap.add_argument("--path", default="copilot-studio-agents", help="folder holding the agent clones")
    ap.add_argument("--agent", action="append", default=[], help="clone folder name (repeatable)")
    ap.add_argument("--all", action="store_true", help="every clone under --path")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--confirm-token", default="")
    a = ap.parse_args()

    if not a.all and not a.agent:
        ap.error("give --agent <folder> (repeatable) or --all")
    if re.search(r"[<>]", a.environment + a.path):
        sys.exit("Replace the <placeholders> with real values.")
    if a.execute and a.confirm_token != TOKEN:
        sys.exit(f"--execute needs --confirm-token {TOKEN}")
    exe = shutil.which("pac")
    if not exe:
        sys.exit("pac not found. Install: dotnet tool install --global Microsoft.PowerApps.CLI.Tool "
                 "(then open a NEW terminal). See references/deploy-with-pac.md section 3.")
    auth = subprocess.run([exe, "auth", "list"], text=True, capture_output=True).stdout or ""
    if not re.search(r"https?://", auth):
        sys.exit(f"No pac auth profile. Run: pac auth create --environment {a.environment}")

    root = Path(a.path).resolve()
    if not root.is_dir():
        sys.exit(f"Path not found: {root}")
    folders = sorted(p for p in root.iterdir() if p.is_dir()) if a.all else [root / n for n in a.agent]
    missing = [f for f in folders if not f.is_dir()]
    if missing:
        sys.exit(f"Agent folder not found: {missing[0]}")

    if not a.execute:
        print("DRY RUN: nothing in the environment will change.\n")
    ok = skipped = failed = 0
    for f in folders:
        conn = f / ".mcs" / "conn.json"
        if not conn.is_file() or not list(f.glob("settings.mcs.y*ml")):
            print(f"SKIP {f.name}: not a Copilot Studio workspace (no .mcs/conn.json or settings.mcs.yml)", file=sys.stderr)
            skipped += 1
            continue
        c = json.loads(conn.read_text(encoding="utf-8-sig"))
        if c.get("EnvironmentId") != a.environment:
            print(f"SKIP {f.name}: cloned from environment {c.get('EnvironmentId')}, not {a.environment}", file=sys.stderr)
            skipped += 1
            continue
        push = [exe, "copilot", "push", "--project-dir", str(f)] + (["--overwrite"] if a.overwrite else [])
        pub = [exe, "copilot", "publish", "--bot", c.get("AgentId", ""), "--environment", a.environment]
        if not a.execute:
            print(f"[DRY RUN] {f.name}: " + " ".join(push))
            if a.publish:
                print(f"[DRY RUN] {f.name}: " + " ".join(pub))
            ok += 1
            continue
        print(f"Pushing {f.name}...")
        if subprocess.run(push).returncode != 0:
            print(f"WARNING: push of {f.name} failed. If the server changed: re-download, re-apply your edit, push again.",
                  file=sys.stderr)
            failed += 1
            continue
        if a.publish and subprocess.run(pub).returncode != 0:
            print(f"WARNING: publish of {f.name} failed.", file=sys.stderr)
            failed += 1
            continue
        ok += 1
    print(f"\n{ok} ok, {skipped} skipped, {failed} failed.")
    if not a.execute:
        print(f"Dry run only. To push add: --execute --confirm-token {TOKEN}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
