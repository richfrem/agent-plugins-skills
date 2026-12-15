#!/usr/bin/env python3
"""Redeploy a factory bundle (unzipped) over an EXISTING Copilot Studio agent.

Runs the safe round-trip sequence in one command:
  1. Pre-flight validate the bundle's overlay/ (local only; stops on errors)
  2. Pull latest cloud state into --workdir (or clone if --workdir is empty)
  3. Check for pull conflict markers and preview/apply the overlay
  4. Copy knowledge-documents/*.md into knowledge/files/ (if present)
  5. Validate the merged workspace (stops before push on errors)
  6. Push to the environment
  7. Optional: publish using the agent GUID from .mcs/conn.json (or --bot)

Usage:
    python redeploy_existing.py <bundle-dir> --workdir <workspace-dir>                         # dry run
    python redeploy_existing.py <bundle-dir> --workdir <workspace-dir> --execute \\
        --confirm-token PUSH-COPILOT-AGENT [--publish]                                       # live

If --workdir is empty (not yet cloned), pass --environment <ENV-ID> and --bot <AGENT-GUID-OR-SCHEMA>.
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
    for d in (bundle / "scripts", HERE):
        if (d / name).exists():
            return str(d / name)
    sys.exit(f"{name} not found in {bundle / 'scripts'} or {HERE}")


def has_workspace(d: Path) -> bool:
    return d.is_dir() and any(d.glob("agent.mcs.y*ml"))


def read_conn_info(work: Path) -> tuple[str | None, str | None]:
    """Return (bot_id, environment_id) from .mcs/conn.json if present."""
    conn = work / ".mcs" / "conn.json"
    if not conn.is_file():
        return None, None
    try:
        data = json.loads(conn.read_text(encoding="utf-8"))
        bot_id = data.get("AgentId") or data.get("botId") or data.get("BotId") or data.get("agentId")
        env_id = data.get("environmentId") or data.get("EnvironmentId")
        return bot_id, env_id
    except Exception:
        return None, None


def read_schema_name(work: Path, bundle: Path) -> str | None:
    for p in (work / "settings.mcs.yml", work / "settings.mcs.yaml"):
        if p.is_file():
            m = re.search(r"(?m)^schemaName:\s*['\"]?([^\s'\"#]+)", p.read_text(encoding="utf-8"))
            if m:
                return m.group(1)
    design = bundle / "agent-design.yaml"
    if design.is_file():
        m = re.search(r"(?m)^\s*schema_name:\s*['\"]?([^\s'\"#]+)", design.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", help="unzipped factory bundle folder")
    ap.add_argument("--workdir", required=True, help="existing workspace folder, or empty folder to clone into")
    ap.add_argument("--bot", default="", help="agent GUID (preferred) or schema name; auto-read from .mcs/conn.json if present")
    ap.add_argument("--environment", default="", help="Dataverse environment GUID; auto-read from .mcs/conn.json if present")
    ap.add_argument("--schema-name", default="", help="agent schema name; auto-read from settings.mcs.yml or agent-design.yaml")
    ap.add_argument("--login", action="store_true", help="run `pac auth create` first (interactive)")
    ap.add_argument("--publish", action="store_true", help="run `pac copilot publish` after push")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--confirm-token", default="")
    a = ap.parse_args()

    bundle, work = Path(a.bundle).resolve(), Path(a.workdir).resolve()
    overlay, know = bundle / "overlay", bundle / "knowledge-documents"
    if not overlay.is_dir():
        sys.exit(f"{overlay} not found: pass the UNZIPPED bundle folder (the zip itself cannot be deployed).")
    if work == bundle or bundle in work.parents:
        sys.exit("--workdir must be a DIFFERENT folder from the bundle (outside it).")

    live = a.execute
    if live and a.confirm_token != TOKEN:
        sys.exit(f"--execute needs --confirm-token {TOKEN}")

    conn_bot, conn_env = read_conn_info(work)
    bot_id = a.bot or conn_bot or ""
    env_id = a.environment or conn_env or ""
    schema_name = a.schema_name or read_schema_name(work, bundle) or ""
    if not schema_name:
        sys.exit("Could not determine --schema-name from settings.mcs.yml or agent-design.yaml; pass --schema-name explicitly.")
    if re.search(r"[<>]", " ".join([env_id, bot_id, schema_name])):
        sys.exit("Replace any <placeholders> with real values.")

    py = sys.executable
    exe = pac_exe()
    if not live:
        print("DRY RUN: nothing in the environment will change.")

    # 1. Pre-flight build check on overlay/ (local only)
    run([py, helper(bundle, "validate_agent.py"), str(overlay), "--schema-name", schema_name],
        "1. pre-flight validate bundle overlay (local only)")

    if a.login and live:
        if not env_id:
            sys.exit("--login requires --environment <ENV-ID> (or .mcs/conn.json with environmentId).")
        run([exe, "auth", "create", "--environment", env_id], "sign in")

    # 2. Pull (if workspace exists) or Clone (if empty)
    if has_workspace(work):
        cmd = [exe, "copilot", "pull", "--project-dir", str(work)]
        if live:
            run(cmd, "2. pull latest cloud state")
        else:
            print("\n[PLAN] 2. pull latest cloud state\n$ " + " ".join(cmd))
    else:
        target_bot = bot_id or schema_name
        if not env_id:
            sys.exit("--workdir has no workspace yet; pass --environment <ENV-ID> (and --bot <AGENT-GUID>) to clone.")
        cmd = [exe, "copilot", "clone", "--bot", target_bot, "--environment", env_id, "--output-dir", str(work)]
        if live:
            run(cmd, "2. clone existing agent")
            if not has_workspace(work):
                sub = [p for p in work.rglob("agent.mcs.y*ml")]
                if sub:
                    sys.exit(f"Clone placed the workspace in {sub[0].parent}; re-run with --workdir {sub[0].parent}.")
        else:
            print("\n[PLAN] 2. clone existing agent\n$ " + " ".join(cmd))

    # Refresh conn info after clone/pull
    if not bot_id or not env_id:
        c_bot, c_env = read_conn_info(work)
        bot_id = bot_id or c_bot or ""
        env_id = env_id or c_env or ""

    # 3. Preview / apply overlay (checks for conflict markers and stale files)
    apply = helper(bundle, "apply_to_workspace.py")
    if has_workspace(work):
        run([py, apply, str(overlay), str(work), "--schema-name", schema_name, "--dry-run"],
            "3. preview overlay & check conflicts/stale files")
        if live:
            run([py, apply, str(overlay), str(work), "--schema-name", schema_name],
                "3b. apply overlay (local only)")
    else:
        print("\n[PLAN] 3. preview + apply overlay (after clone)")

    # 4. Knowledge files
    files = sorted(know.glob("*.md")) if know.is_dir() else []
    if files:
        dest = work / "knowledge" / "files"
        if live:
            dest.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(f, dest / f.name)
            print(f"\n== 4. copied {len(files)} knowledge file(s) -> {dest}")
        else:
            print(f"\n[PLAN] 4. copy {len(files)} knowledge file(s) -> {dest}")

    # 5. Validate merged workspace (only after live overlay; in dry-run the overlay was not written)
    if has_workspace(work) and live:
        run([py, helper(bundle, "validate_agent.py"), str(work), "--schema-name", schema_name],
            "5. validate merged workspace")
    else:
        print("\n[PLAN] 5. validate merged workspace (runs after overlay in --execute mode)")

    # 6. Push (+ optional publish)
    push = [exe, "copilot", "push", "--project-dir", str(work)]
    pub_target = bot_id or schema_name
    pub = [exe, "copilot", "publish", "--bot", pub_target] + (["--environment", env_id] if env_id else [])
    if live:
        run(push, "6. push to environment")
        if a.publish:
            run(pub, "7. publish agent")
        print("\nDone. Open Copilot Studio: confirm Knowledge sources are Ready, select the model, and run tests.csv.")
    else:
        print("\n[PLAN] 6. $ " + " ".join(push))
        if a.publish:
            print("[PLAN] 7. $ " + " ".join(pub))
        print(f"\nDry run only. To redeploy live, add: --execute --confirm-token {TOKEN}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
