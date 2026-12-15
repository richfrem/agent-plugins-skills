#!/usr/bin/env python3
"""Deploy a factory bundle (unzipped) to a Copilot Studio environment with the Power Platform CLI.

Automates deploy-with-pac.md Option A in one command: init (or clone) -> apply overlay -> copy knowledge
files -> validate -> push -> optional publish.

    python deploy_agent.py <bundle-dir> --environment <ENV-ID> --name "<Agent Name>" \
        --publisher-prefix <prefix> --schema-name <schema> --workdir <empty-dir>            # dry run
    python deploy_agent.py ... --execute --confirm-token PUSH-COPILOT-AGENT [--publish]    # live

<bundle-dir> is the UNZIPPED factory bundle (contains overlay/, optional knowledge-documents/, scripts/).

SAFETY
  * Dry run by default: prints the plan and, if --workdir already holds a workspace, runs the local-only
    steps (overlay --dry-run, validate). It makes no tenant calls.
  * Live run changes the environment (creates the agent, uploads topics and knowledge). It needs
    --execute AND --confirm-token PUSH-COPILOT-AGENT, and is for the environment owner to run: the
    factory skill never runs it for them. Environment, name, prefix and schema name are required
    and never guessed (the prefix is the publisher prefix in that environment).
  * Stops before the push if validation reports errors. Fix the design and rebuild; never hand-edit YAML.
  * If the agent already exists, use --existing: it clones it into --workdir instead of `init`.
  * pac push stops if the server changed; then re-run with --existing (pull, re-apply, push).

Dependencies: Python 3.9+, PyYAML (pip install pyyaml; used by apply/validate), Power Platform CLI `pac`
2.x (`dotnet tool install --global Microsoft.PowerApps.CLI.Tool`, needs the .NET 10 SDK; see
references/deploy-with-pac.md section 3), maker access to the environment, a pac sign-in
(`pac auth create`, or --login).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOKEN = "PUSH-COPILOT-AGENT"
HERE = Path(__file__).resolve().parent


def pac_exe() -> str:
    exe = shutil.which("pac")
    if not exe:
        sys.exit("pac not found. Install: dotnet tool install --global Microsoft.PowerApps.CLI.Tool "
                 "(then open a NEW terminal). See references/deploy-with-pac.md section 3.")
    return exe


def run(cmd: list[str], label: str) -> None:
    print(f"\n== {label}\n$ " + " ".join(cmd))
    if subprocess.run(cmd, text=True).returncode != 0:
        sys.exit(f"STOP: step failed: {label}")


def helper(bundle: Path, name: str) -> str:
    """Prefer the bundle's own copy of a helper, else this skill's."""
    for d in (bundle / "scripts", HERE):
        if (d / name).exists():
            return str(d / name)
    sys.exit(f"{name} not found in {bundle / 'scripts'} or {HERE}")


def read_agent_id(work: Path) -> str | None:
    conn = work / ".mcs" / "conn.json"
    if not conn.is_file():
        return None
    try:
        data = json.loads(conn.read_text(encoding="utf-8"))
        return data.get("AgentId") or data.get("botId") or data.get("BotId") or data.get("agentId")
    except Exception:
        return None


def has_workspace(d: Path) -> bool:
    return d.is_dir() and any(d.glob("agent.mcs.y*ml"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", help="unzipped factory bundle folder")
    ap.add_argument("--environment", required=True, help="Dataverse environment GUID or https URL")
    ap.add_argument("--name", required=True, help="agent display name")
    ap.add_argument("--publisher-prefix", required=True)
    ap.add_argument("--schema-name", required=True)
    ap.add_argument("--workdir", required=True, help="workspace folder; must be empty/new unless --existing")
    ap.add_argument("--existing", action="store_true", help="agent already exists online: clone instead of init")
    ap.add_argument("--login", action="store_true", help="run `pac auth create` first (interactive)")
    ap.add_argument("--publish", action="store_true", help="also run `pac copilot publish` after the push")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--confirm-token", default="")
    a = ap.parse_args()

    bundle, work = Path(a.bundle).resolve(), Path(a.workdir).resolve()
    overlay, know = bundle / "overlay", bundle / "knowledge-documents"
    if not overlay.is_dir():
        sys.exit(f"{overlay} not found: pass the UNZIPPED bundle folder (the zip itself cannot be deployed).")
    if re.search(r"[<>]", " ".join([a.environment, a.name, a.publisher_prefix, a.schema_name])):
        sys.exit("Replace the <placeholders> with real values.")
    if work.resolve() == bundle or bundle in work.parents:
        sys.exit("--workdir must be a DIFFERENT folder from the bundle (outside it).")
    live = a.execute
    if live and a.confirm_token != TOKEN:
        sys.exit(f"--execute needs --confirm-token {TOKEN}")

    py = sys.executable
    exe = pac_exe()
    if not live:
        print("DRY RUN: nothing in the environment will change.")

    # 0. pre-flight: validate the bundle overlay BEFORE any online init/clone
    run([py, helper(bundle, "validate_agent.py"), str(overlay), "--schema-name", a.schema_name],
        "pre-flight validate bundle overlay (local only)")

    # 1. sign in check
    if a.login and live:
        run([exe, "auth", "create", "--environment", a.environment], "sign in")

    # 2. create or clone the workspace
    if has_workspace(work):
        print(f"\n== workspace exists: {work} (init/clone skipped)")
    else:
        if a.existing:
            cmd = [exe, "copilot", "clone", "--bot", a.schema_name, "--environment", a.environment,
                   "--output-dir", str(work)]
            label = "clone the existing agent (read-only)"
        else:
            if work.exists() and any(work.iterdir()):
                sys.exit(f"--workdir {work} is not empty; use an empty folder, or --existing.")
            cmd = [exe, "copilot", "init", "--authoring-mode", "classic", "--name", a.name,
                   "--publisher-prefix", a.publisher_prefix, "--schema-name", a.schema_name,
                   "--environment", a.environment, "--project-dir", str(work)]
            label = "create the empty agent ONLINE and the local workspace"
        if live:
            run(cmd, label)
            if not a.existing:
                run([exe, "copilot", "pull", "--project-dir", str(work)],
                    "pull cloud defaults (prevents 'server changed' on first push)")
        else:
            print(f"\n[PLAN] {label}\n$ " + " ".join(cmd))
            if not a.existing:
                print(f"\n[PLAN] pull cloud defaults\n$ {exe} copilot pull --project-dir {work}")
    if a.existing and live and not has_workspace(work):
        # clone may nest the agent in a sub-folder named after it; point the user there
        sub = [p for p in work.rglob("agent.mcs.y*ml")]
        if sub:
            sys.exit(f"Clone placed the workspace in {sub[0].parent}; re-run with --workdir {sub[0].parent}.")

    can_local = has_workspace(work)

    # 3. overlay (preview always; apply when live)
    apply = helper(bundle, "apply_to_workspace.py")
    if can_local:
        run([py, apply, str(overlay), str(work), "--schema-name", a.schema_name, "--dry-run"], "preview overlay")
        if live:
            run([py, apply, str(overlay), str(work), "--schema-name", a.schema_name], "apply overlay (local only)")
    else:
        print("\n[PLAN] preview + apply overlay (needs the workspace from the step above)")

    # 4. knowledge files (uploaded-file knowledge): pull, then copy into knowledge/files
    files = sorted(know.glob("*.md")) if know.is_dir() else []
    if files:
        if live:
            run([exe, "copilot", "pull", "--project-dir", str(work)], "pull (so knowledge/ exists)")
            dest = work / "knowledge" / "files"
            dest.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(f, dest / f.name)
            print(f"copied {len(files)} knowledge file(s) -> {dest}")
        else:
            print(f"\n[PLAN] pull, then copy {len(files)} knowledge file(s) into {work / 'knowledge' / 'files'}")

    # 5. validate (blocks the push)
    if can_local:
        run([py, helper(bundle, "validate_agent.py"), str(work), "--schema-name", a.schema_name], "validate workspace")
    else:
        print("\n[PLAN] validate workspace (must show 0 errors before the push)")

    # 6. push (+ publish)
    push = [exe, "copilot", "push", "--project-dir", str(work)]
    pub_target = read_agent_id(work) or a.schema_name
    pub = [exe, "copilot", "publish", "--bot", pub_target, "--environment", a.environment]
    if live:
        run(push, "push to the environment")
        if a.publish:
            pub_target = read_agent_id(work) or a.schema_name
            pub = [exe, "copilot", "publish", "--bot", pub_target, "--environment", a.environment]
            run(pub, "publish")
        print("\nDone. Now in Copilot Studio: Knowledge tab -> every file Ready, run tests.csv, then confirm the "
              "agent is operational. Do not call it operational from this output alone.")
    else:
        print("\n[PLAN] $ " + " ".join(push))
        if a.publish:
            print("[PLAN] $ " + " ".join(pub))
        print(f"\nDry run only. To deploy, add: --execute --confirm-token {TOKEN}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
