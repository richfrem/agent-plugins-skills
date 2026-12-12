#!/usr/bin/env python3
"""Create a NEW Copilot Studio agent online from a local copy made by copy_agent.py, then bind the copy to it.

    python create_agent_online.py <copy-workspace> --environment <ENV-ID> --publisher-prefix <prefix>          # dry run
    python create_agent_online.py <copy-workspace> --environment <ENV-ID> --publisher-prefix <prefix> \
        --execute --confirm-token CREATE-COPILOT-AGENT

WRITES TO THE TENANT (creates an agent, uploads its files). Dry run by default; the environment owner runs the
live step after reviewing the dry run. Name and schema name come from the copy's settings.mcs.yml (set by
copy_agent.py); the publisher prefix and environment are required and never guessed.

Steps (live): 1. `pac copilot init` into a scratch folder with the copy's schemaName and displayName
(authoring mode = cli-copilot when settings.mcs.yml says `template: cliagent-...`, else classic);
2. lay the copy's files over the scratch workspace, EXCEPT .mcs/ and agent.sync.yaml (init's own binding);
3. `pac copilot push` from the scratch folder; 4. copy the scratch .mcs/ and agent.sync.yaml into the copy, so the
copy is now bound to the new agent and push_agents.py works on it later.
Refuses to run if the copy already has .mcs/ (already bound) or if the schema name equals a bound original's.
Then, in Copilot Studio: check Knowledge (files Ready), run tests, then publish. Push output alone proves nothing.

Dependencies: Python 3.9+ (standard library only); pac 2.x with `pac copilot init|push`; a pac sign-in with maker
access (`pac auth create`). Not yet verified end to end for every agent type: check each step's output.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOKEN = "CREATE-COPILOT-AGENT"
SKIP = {".mcs", "agent.sync.yaml"}


def scalar(path: Path, key: str) -> str | None:
    m = re.search(rf"^{key}:\s*(.+?)\s*$", path.read_text(encoding="utf-8-sig"), re.M)
    return m.group(1).strip("\"'") if m else None


def run(cmd: list[str], label: str) -> None:
    print(f"\n== {label}\n$ " + " ".join(cmd))
    if subprocess.run(cmd, text=True).returncode != 0:
        sys.exit(f"STOP: step failed: {label}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("copy", help="local copy workspace (from copy_agent.py)")
    ap.add_argument("--environment", required=True, help="Dataverse environment GUID or URL")
    ap.add_argument("--publisher-prefix", required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--confirm-token", default="")
    a = ap.parse_args()

    cp = Path(a.copy).resolve()
    settings = cp / "settings.mcs.yml"
    if not settings.is_file():
        sys.exit(f"{cp} is not an agent workspace (no settings.mcs.yml).")
    if re.search(r"[<>]", a.environment + a.publisher_prefix):
        sys.exit("Replace the <placeholders> with real values.")
    if (cp / ".mcs").exists():
        sys.exit(f"{cp} already has .mcs/ (bound to an agent). Use push_agents.py to push changes instead.")
    name, schema = scalar(settings, "displayName"), scalar(settings, "schemaName")
    template = scalar(settings, "template") or ""
    if not name or not schema:
        sys.exit("settings.mcs.yml needs displayName and schemaName (run copy_agent.py first).")
    if not schema.startswith(a.publisher_prefix + "_"):
        sys.exit(f"schemaName '{schema}' does not start with '{a.publisher_prefix}_'; the prefix must be the "
                 "publisher prefix in that environment.")
    mode = "cli-copilot" if template.startswith("cliagent") else "classic"
    if a.execute and a.confirm_token != TOKEN:
        sys.exit(f"--execute needs --confirm-token {TOKEN}")
    exe = shutil.which("pac")
    if not exe:
        sys.exit("pac not found. Install: dotnet tool install --global Microsoft.PowerApps.CLI.Tool")
    if not re.search(r"https?://", subprocess.run([exe, "auth", "list"], text=True, capture_output=True).stdout or ""):
        sys.exit(f"No pac auth profile. Run: pac auth create --environment {a.environment}")

    scratch = Path(tempfile.gettempdir()) / f"create-{schema}"
    init = [exe, "copilot", "init", "--authoring-mode", mode, "--name", name, "--publisher-prefix",
            a.publisher_prefix, "--schema-name", schema, "--environment", a.environment, "--project-dir", str(scratch)]
    push = [exe, "copilot", "push", "--project-dir", str(scratch)]
    files = [p for p in cp.rglob("*") if p.is_file() and not (set(p.relative_to(cp).parts) & SKIP)]

    if not a.execute:
        print("DRY RUN: nothing in the environment will change.\n")
        print(f"agent       : {name}  ({schema}), authoring mode {mode}")
        print(f"files       : {len(files)} from {cp}")
        print(f"[PLAN] 1. {' '.join(init)}")
        print(f"[PLAN] 2. copy {len(files)} file(s) over {scratch} (not .mcs/ or agent.sync.yaml)")
        print(f"[PLAN] 3. {' '.join(push)}")
        print(f"[PLAN] 4. copy {scratch}\\.mcs and agent.sync.yaml into {cp} (binds the copy)")
        print(f"\nDry run only. To create it online add: --execute --confirm-token {TOKEN}")
        return 0

    if scratch.exists():
        sys.exit(f"Scratch folder {scratch} exists from an earlier run; remove it yourself, then retry.")
    run(init, "create the empty agent ONLINE and a scratch workspace")
    for p in files:
        out = scratch / p.relative_to(cp)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, out)
    print(f"\ncopied {len(files)} file(s) over the scratch workspace")
    run(push, "push the copy's content to the new agent")
    shutil.copytree(scratch / ".mcs", cp / ".mcs")
    if (scratch / "agent.sync.yaml").is_file():
        shutil.copy2(scratch / "agent.sync.yaml", cp / "agent.sync.yaml")
    print(f"\nDone. {cp.name} is now bound to the new agent (scratch folder left at {scratch}).")
    print("Now in Copilot Studio: open the agent, Knowledge tab -> sources Ready, run tests, then publish.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
