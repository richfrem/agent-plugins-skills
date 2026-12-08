#!/usr/bin/env python3
"""
Graph Runner for Agent Orchestration
====================================

Deterministic executor for compiled graph-manifest.json files.
Features:
- Integrated manifest validation at startup
- Manifest SHA256 integrity binding (--expect-manifest-sha256)
- Workspace confinement (--worktree, --create-worktree, --no-workspace)
- Approval gates (--approval none | prompt) with fail-closed non-interactive prompt
- Strict null-byte delimited git status parsing for mutation_targets and forbidden_paths
- Non-mutation node immutability enforcement (HEAD and porcelain check)
- Verifier integrity (verifier_hash binds the script file named in the command, else the command string)
- Main-thread rollback after thread pool drain; destructive rollback is disabled for --no-workspace runs
- Append-only receipts (<git-common-dir>/graph-run/<graph_id>/<run_id>/receipts.jsonl) anchored outside worktree
- Pure Python standard library (zero external packages)
"""

import sys
import os
import re
import json
import shlex
import shutil
import argparse
import subprocess
import signal
import time
import hashlib
import fnmatch
import datetime
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Set, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

# Ensure script dir in sys.path to import validate_manifest
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_manifest import load_schema, validate_schema, validate_graph_topology


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, env: Optional[Dict[str, str]] = None, timeout: Optional[int] = None) -> Tuple[int, str, str]:
    """Execute subprocess with timeout and process group cleanup; return exit_code, stdout, stderr."""
    try:
        kwargs: Dict[str, Any] = {
            "cwd": cwd,
            "env": env or os.environ.copy(),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
        }
        if os.name == "posix":
            kwargs["start_new_session"] = True

        p = subprocess.Popen(cmd, **kwargs)
        try:
            stdout, stderr = p.communicate(timeout=timeout)
            out_str = stdout if isinstance(stdout, str) else (stdout.decode("utf-8", errors="replace") if stdout else "")
            err_str = stderr if isinstance(stderr, str) else (stderr.decode("utf-8", errors="replace") if stderr else "")
            return p.returncode, out_str, err_str
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(os.getpgid(p.pid), signal.SIGKILL)
                except (ProcessLookupError, OSError):
                    pass
            else:
                p.kill()
            try:
                out_raw, err_raw = p.communicate(timeout=5)
            except Exception:
                out_raw, err_raw = "", ""
            out_str = out_raw if isinstance(out_raw, str) else (out_raw.decode("utf-8", errors="replace") if out_raw else "")
            err_str = err_raw if isinstance(err_raw, str) else (err_raw.decode("utf-8", errors="replace") if err_raw else "")
            return 124, out_str, f"Execution timed out after {timeout} seconds\n{err_str}"
        except (KeyboardInterrupt, SystemExit, BaseException):
            if os.name == "posix":
                try:
                    os.killpg(os.getpgid(p.pid), signal.SIGKILL)
                except (ProcessLookupError, OSError):
                    pass
            else:
                p.kill()
            raise
    except Exception as e:
        return 1, "", str(e)


def replace_with_retry(source: Path, target: Path, attempts: int = 20, delay: float = 0.05) -> None:
    """os.replace that waits out a brief Windows sharing violation (scanner or reader on the target)."""
    for attempt in range(1, attempts + 1):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts:
                raise
            time.sleep(delay)


def find_bash() -> str:
    """Return the bash to run node commands with; on Windows prefer Git's over the WSL launcher."""
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            # git may resolve to <root>/cmd, <root>/bin or <root>/mingw64/bin.
            for folder in list(Path(git).resolve().parents)[1:3]:
                git_bash = folder / "bin" / "bash.exe"
                if git_bash.is_file():
                    return str(git_bash)
    return "bash"


def compute_sha256(data: str) -> str:
    """Compute hex SHA256 digest of string data."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def compute_file_sha256(path: Path) -> str:
    """Compute hex SHA256 digest of file content."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def parse_git_diff_z(workdir: Path, ref_range: str) -> List[str]:
    """Parse git diff --name-only -z ref_range into list of changed file paths."""
    rc, out, _ = run_cmd(["git", "diff", "--name-only", "-z", ref_range], cwd=workdir)
    if rc != 0 or not out:
        return []
    return [p for p in out.split("\0") if p]


def parse_git_status_z(workdir: Path) -> List[str]:
    """Parse git status --porcelain=v1 -z --untracked-files=all into changed paths."""
    rc, out, _ = run_cmd(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=workdir)
    if rc != 0 or not out:
        return []

    changed_files = []
    # Null-delimited entries
    raw_entries = out.split("\0")
    idx = 0
    while idx < len(raw_entries):
        entry = raw_entries[idx]
        if not entry:
            idx += 1
            continue
        # Format: XY <path>
        status = entry[:2]
        path = entry[3:]  # Exactly after 'XY ' without stripping
        changed_files.append(path)
        # If rename or copy, the next entry is the original path
        if "R" in status or "C" in status:
            idx += 1
            if idx < len(raw_entries) and raw_entries[idx]:
                orig_path = raw_entries[idx]
                changed_files.append(orig_path)
        idx += 1
    return changed_files


GRAPH_ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def is_linked_worktree(directory: Path) -> bool:
    """True when directory is a linked worktree (its git-dir differs from the shared common dir)."""
    rc_gd, git_dir, _ = run_cmd(["git", "rev-parse", "--absolute-git-dir"], cwd=directory)
    rc_cd, common_dir, _ = run_cmd(["git", "rev-parse", "--git-common-dir"], cwd=directory)
    if rc_gd != 0 or rc_cd != 0:
        return False
    common = Path(common_dir.strip())
    if not common.is_absolute():
        common = (directory / common).resolve()
    return Path(git_dir.strip()).resolve() != common.resolve()


class GraphRunner:
    def __init__(self, manifest_path: Path, workdir: Path, approval_mode: str,
                 run_id: Optional[str] = None, run_dir: Optional[Path] = None,
                 expected_manifest_sha: Optional[str] = None,
                 parsed_manifest: Optional[Tuple[Dict[str, Any], bytes]] = None,
                 destructive_rollback: bool = True,
                 control_plane_task: Optional[str] = None,
                 progress_file: Optional[Path] = None,
                 skills_root: Optional[Path] = None):
        self.manifest_path = manifest_path.resolve()
        if parsed_manifest:
            self.manifest, manifest_bytes = parsed_manifest
            self.manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
        else:
            manifest_bytes = self.manifest_path.read_bytes()
            self.manifest = json.loads(manifest_bytes.decode("utf-8"))
            self.manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

        if not isinstance(self.manifest, dict):
            self.manifest = {}
        raw_graph_id = self.manifest.get("graph_id")
        # graph_id becomes a directory name before validation runs; never let it escape run_dir
        self.graph_id = raw_graph_id if isinstance(raw_graph_id, str) and GRAPH_ID_PATTERN.match(raw_graph_id) else "invalid-graph-id"
        self.run_id = run_id or f"run_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        self.workdir = workdir.resolve()
        self.approval_mode = approval_mode
        self.expected_manifest_sha = expected_manifest_sha
        # When False (--no-workspace runs in the caller's own checkout), failures halt without
        # git reset/clean so concurrent work in that checkout is never destroyed.
        self.destructive_rollback = destructive_rollback

        self.budget = self.manifest.get("budget", {})
        self.max_concurrency = self.budget.get("max_parallel_concurrency", 4)
        self.max_retries = self.budget.get("max_retries_per_node", 2)

        raw_nodes = self.manifest.get("nodes", [])
        self.nodes_list: List[Dict[str, Any]] = [
            n for n in (raw_nodes if isinstance(raw_nodes, list) else [])
            if isinstance(n, dict) and isinstance(n.get("id"), str)
        ]
        self.nodes: Dict[str, Dict[str, Any]] = {n["id"]: n for n in self.nodes_list}

        # Anchor run directory outside the worktree mutation tree to survive git clean
        if run_dir:
            self.run_dir = run_dir.resolve() / self.graph_id / self.run_id
        else:
            # Default: place in .git/graph-run if git repo, else parent/.graph-run
            git_common = self.find_git_common_dir(self.workdir)
            if git_common:
                self.run_dir = git_common / "graph-run" / self.graph_id / self.run_id
            else:
                self.run_dir = self.workdir.parent / ".graph-run" / self.graph_id / self.run_id

        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.receipts_file = self.run_dir / "receipts.jsonl"
        self.state_file = self.run_dir / "state.json"
        self.scratch_base = self.run_dir / "scratch"
        self.scratch_base.mkdir(parents=True, exist_ok=True)

        self.start_sha: Optional[str] = None
        self.is_git_repo = False
        self.completed_nodes: Set[str] = set()
        self.failed_nodes: Set[str] = set()
        self.substituted_nodes: Dict[str, str] = {}  # primary_id -> fallback_id that replaced it
        self.has_prompted_mutation = False
        self.prompt_lock = threading.Lock()
        self.state_lock = threading.Lock()
        self.active_nodes: Dict[str, Dict[str, Any]] = {}
        self.progress_file: Optional[Path] = progress_file.resolve() if progress_file else None
        self.control_plane_task = control_plane_task
        self.skills_root = skills_root.resolve() if skills_root else Path(__file__).resolve().parents[2]
        self._last_status = "initializing"

        # Identify fallback nodes (only nodes declaring role='fallback')
        self.fallback_nodes: Set[str] = {n["id"] for n in self.nodes_list if n.get("role") == "fallback"}

    def find_git_common_dir(self, directory: Path) -> Optional[Path]:
        """Find the real git directory/common-dir so receipts are not wiped by git clean."""
        rc, out, _ = run_cmd(["git", "rev-parse", "--git-common-dir"], cwd=directory)
        if rc == 0 and out.strip():
            p = Path(out.strip())
            return p if p.is_absolute() else (directory / p).resolve()
        rc, out, _ = run_cmd(["git", "rev-parse", "--git-dir"], cwd=directory)
        if rc == 0 and out.strip():
            p = Path(out.strip())
            return p if p.is_absolute() else (directory / p).resolve()
        return None

    def validate_manifest_integrity(self) -> None:
        """Verify manifest SHA and run structural and topological validation."""
        # 1. Check SHA256 binding
        actual_sha = self.manifest_sha
        if self.expected_manifest_sha:
            if actual_sha != self.expected_manifest_sha:
                raise RuntimeError(
                    f"Manifest SHA256 mismatch: expected '{self.expected_manifest_sha}', got '{actual_sha}'"
                )

        gated = [n for n in self.nodes_list
                 if n.get("type") == "sequential_mutation" or n.get("reversible") is False]
        if gated and self.approval_mode == "none" and not self.expected_manifest_sha:
            raise RuntimeError(
                "Approval invariant: Running a graph with mutation or irreversible nodes under --approval none "
                "requires --expect-manifest-sha256 to cryptographically bind the approved manifest."
            )

        # 2. Structural & Topological validation
        schema = load_schema()
        schema_errs = validate_schema(self.manifest, schema)
        if schema_errs:
            raise RuntimeError("Manifest schema validation failed:\n  " + "\n  ".join(schema_errs))

        topo_errs = validate_graph_topology(self.manifest, check_approval_none=(self.approval_mode == "none"))
        if topo_errs:
            raise RuntimeError("Manifest topology validation failed:\n  " + "\n  ".join(topo_errs))

    def record_receipt(self, node_id: str, attempt: int, exit_code: int, contract_ok: bool,
                       diff_hash: str, commit_sha: Optional[str] = None,
                       stdout_hash: str = "", stderr_hash: str = "") -> None:
        """Append an attempt receipt to receipts.jsonl."""
        entry = {
            "node_id": node_id,
            "attempt": attempt,
            "exit_code": exit_code,
            "contract_ok": contract_ok,
            "diff_hash": diff_hash,
            "commit_sha": commit_sha,
            "stdout_hash": stdout_hash,
            "stderr_hash": stderr_hash,
            "timestamp": datetime.datetime.now().isoformat()
        }
        with open(self.receipts_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def emit_progress(self, event: str, **fields: Any) -> None:
        """Append a newline-JSON observability event to --progress-file if configured (L1/A4)."""
        if not self.progress_file:
            return
        payload = {
            "event": event,
            "graph_id": self.graph_id,
            "run_id": self.run_id,
            "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            **fields,
        }
        self.progress_file.parent.mkdir(parents=True, exist_ok=True)
        with self.state_lock:
            with open(self.progress_file, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload) + "\n")

    def save_state(self, status: str, error: Optional[str] = None) -> None:
        """Write current runner state atomically to state.json, including active_nodes (L1/L2/A4)."""
        with self.state_lock:
            self._last_status = status
            state = {
                "graph_id": self.graph_id,
                "run_id": self.run_id,
                "status": status,
                "start_sha": self.start_sha,
                "active_nodes": sorted(self.active_nodes.values(), key=lambda x: x["id"]),
                "completed_nodes": sorted(self.completed_nodes),
                "failed_nodes": sorted(self.failed_nodes),
                "substituted_nodes": self.substituted_nodes,
                "error": error,
                "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            tmp = self.state_file.with_name(f".state.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
            replace_with_retry(tmp, self.state_file)

    def _verify_control_plane_gate(self) -> Optional[str]:
        """Opt-in S7 hook: if a control-plane task is named (flag or manifest block with
        require_approved_signature != False), re-verify Gate 1 APPROVED via the sibling
        running-control-plane verifier before any mutation runs."""
        cp_block = self.manifest.get("control_plane") if isinstance(self.manifest.get("control_plane"), dict) else None
        block_task = cp_block.get("task_id") if cp_block else None
        require_sig = cp_block.get("require_approved_signature", True) if cp_block else True

        task_id = self.control_plane_task or (block_task if require_sig else None)
        if not task_id:
            return None
        if self.control_plane_task and block_task and self.control_plane_task != block_task:
            print(
                f"[CONTROL-PLANE] --control-plane-task '{self.control_plane_task}' overrides "
                f"manifest control_plane.task_id '{block_task}'.",
                file=sys.stderr,
            )

        verifier = self.skills_root / "running-control-plane" / "scripts" / "verify_gate_evidence.py"
        if not verifier.is_file():
            return (
                f"Sibling control-plane verifier not found at {verifier}. "
                "Install agent-agentic-os beside orchestrating-agent-work."
            )

        git_common = self.find_git_common_dir(self.workdir)
        repo_root = git_common.parent if git_common else self.workdir
        cmd = [
            sys.executable,
            str(verifier),
            "--repo-root",
            str(repo_root),
            "--task-id",
            task_id,
            "--gate",
            "APPROVED",
            "--manifest-sha256",
            self.manifest_sha,
            "--json",
        ]
        rc, out, err = run_cmd(cmd, cwd=repo_root, timeout=60)
        if rc != 0:
            detail = (out or err or f"exit {rc}").strip()
            return f"Control-plane APPROVED gate verification failed (exit {rc}): {detail}"
        return None

    def verify_clean_git(self) -> None:
        """Verify worktree exists, is clean, and capture start SHA."""
        rc, out, _ = run_cmd(["git", "rev-parse", "--is-inside-work-tree"], cwd=self.workdir)
        if rc != 0 or out.strip() != "true":
            self.is_git_repo = False
            return

        self.is_git_repo = True
        rc, out, _ = run_cmd(["git", "status", "--porcelain=v1"], cwd=self.workdir)
        # A clean tree is only needed when failure handling may reset it; a non-destructive
        # (--no-workspace) read-only run compares porcelain hashes against the starting state instead.
        if out.strip() and self.destructive_rollback:
            raise RuntimeError(
                f"Target worktree '{self.workdir}' has uncommitted changes. "
                "Clean working tree is strictly required before starting graph run."
            )

        rc, out, _ = run_cmd(["git", "rev-parse", "HEAD"], cwd=self.workdir)
        if rc == 0:
            self.start_sha = out.strip()

    def get_porcelain_hash(self) -> str:
        """Calculate SHA256 of git status --porcelain, failing closed on git error."""
        if not self.is_git_repo:
            return ""
        rc, out, err = run_cmd(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=self.workdir)
        if rc != 0:
            raise RuntimeError(f"git status failed with exit code {rc}: {err}")
        return compute_sha256(out)

    def get_current_head(self) -> str:
        """Get current HEAD commit SHA."""
        if not self.is_git_repo:
            return ""
        rc, out, err = run_cmd(["git", "rev-parse", "HEAD"], cwd=self.workdir)
        if rc != 0:
            raise RuntimeError(f"git rev-parse HEAD failed with exit code {rc}: {err}")
        return out.strip()

    def rollback_and_halt(self, reason: str) -> None:
        """Reset worktree to start SHA and clean untracked files created during run (main thread only)."""
        print(f"\n[TRIGGER] Rollback and halt: {reason}", file=sys.stderr)
        if not self.destructive_rollback:
            changed = parse_git_status_z(self.workdir) if self.is_git_repo else []
            print("Non-destructive mode (--no-workspace): working tree left untouched.", file=sys.stderr)
            if changed:
                print("Paths currently differing from HEAD (inspect manually):", file=sys.stderr)
                for path in changed:
                    print(f"  {path}", file=sys.stderr)
            self.save_state("halted", error=reason)
            return
        if self.is_git_repo and self.start_sha:
            # Delta 9: preserve failed-node diff BEFORE rollback so work is never silently lost
            rc_diff, diff_out, _ = run_cmd(["git", "diff", "HEAD"], cwd=self.workdir)
            if rc_diff == 0 and diff_out:
                patch_path = self.run_dir / "failed-diff.patch"
                patch_path.write_text(diff_out, encoding="utf-8")
                print(f"Saved pre-rollback diff to {patch_path}", file=sys.stderr)
            run_cmd(["git", "reset", "--hard", self.start_sha], cwd=self.workdir)
            run_cmd(["git", "clean", "-fd"], cwd=self.workdir)
            print(f"Worktree rolled back to start commit {self.start_sha[:8]}", file=sys.stderr)
        self.emit_progress("halt", status="rolled_back", reason=reason)
        self.save_state("rolled_back", error=reason)

    def prompt_human(self, prompt_text: str) -> bool:
        """Prompt user for confirmation; fail closed if non-interactive."""
        if not sys.stdin.isatty():
            print(f"Non-interactive stdin detected; rejecting prompt for: {prompt_text}", file=sys.stderr)
            return False
        # Serialize prompts: irreversible parallel_read nodes may prompt from worker threads
        with self.prompt_lock:
            print(f"\n[APPROVAL PROMPT] {prompt_text} (y/N): ", end="", flush=True)
            try:
                line = sys.stdin.readline()
                if not line:
                    # Windows reports the null device as a terminal, so end of input lands here.
                    print(f"Non-interactive stdin detected; rejecting prompt for: {prompt_text}", file=sys.stderr)
                    return False
                return line.strip().lower() in ("y", "yes")
            except Exception:
                return False

    def verify_verifier_hash(self, node: Dict[str, Any]) -> None:
        """Check verifier_hash if declared."""
        expected_hash = node.get("verifier_hash")
        if not expected_hash:
            return

        cmd = node.get("command_or_eval", "")
        # Bind the first command token naming a file in the workdir (e.g. the script in
        # `python3 scripts/verify.py`), so editing the script cannot keep a stale hash valid.
        # Commands that name no file fall back to hashing the command string itself.
        try:
            tokens = shlex.split(cmd)
        except ValueError:
            tokens = cmd.split()
        file_path = next(
            (self.workdir / t for t in tokens if not t.startswith("-") and (self.workdir / t).is_file()),
            None,
        )
        if file_path:
            actual_hash = compute_file_sha256(file_path)
        else:
            actual_hash = compute_sha256(cmd)

        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Verifier hash mismatch for node '{node['id']}': expected {expected_hash}, got {actual_hash}"
            )

    def enforce_mutation_boundaries(self, node: Dict[str, Any], pre_node_head: str) -> None:
        """Verify status and diff only touch mutation_targets and zero forbidden_paths."""
        if not self.is_git_repo:
            return

        status_files = parse_git_status_z(self.workdir)
        diff_files = []
        if pre_node_head:
            diff_files = parse_git_diff_z(self.workdir, f"{pre_node_head}..HEAD")

        all_changed_files = sorted(set(status_files + diff_files))
        mutation_targets = node.get("mutation_targets", [])
        forbidden_paths = node.get("forbidden_paths", [])

        for path in all_changed_files:
            # Check forbidden paths
            for pattern in forbidden_paths:
                if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, f"*/{pattern}"):
                    raise RuntimeError(f"Mutation node '{node['id']}' modified forbidden path '{path}' (pattern: '{pattern}')")

            # Check mutation targets
            if mutation_targets is not None:
                matched = False
                for target in mutation_targets:
                    if target in ("*", "**"):
                        raise RuntimeError(f"Bare wildcard '{target}' in mutation_targets is prohibited.")
                    if path == target or fnmatch.fnmatch(path, target):
                        matched = True
                        break
                if not matched:
                    raise RuntimeError(f"Mutation node '{node['id']}' modified unauthorized path '{path}' (outside mutation_targets)")

    def execute_node(self, node_id: str) -> bool:
        """Execute a single node with retries and failure escalation (never calls rollback_and_halt)."""
        node = self.nodes[node_id]
        node_type = node.get("type")
        is_mutation = (node_type == "sequential_mutation")
        reversible = node.get("reversible", True)
        timeout = node.get("timeout_seconds", 300)

        # 1. Approval prompt check
        if is_mutation:
            if self.approval_mode == "prompt" and not self.has_prompted_mutation:
                confirmed = self.prompt_human(f"Authorize initial repository mutation (Node '{node_id}')")
                if not confirmed:
                    print(f"[REJECTED] User rejected mutation approval for node '{node_id}'", file=sys.stderr)
                    return False
                self.has_prompted_mutation = True

        if not reversible and self.approval_mode == "prompt":
            confirmed = self.prompt_human(f"Authorize IRREVERSIBLE external action (Node '{node_id}')")
            if not confirmed:
                print(f"[REJECTED] User rejected irreversible node '{node_id}'", file=sys.stderr)
                return False

        # 2. Scratch dir setup
        scratch_dir = self.scratch_base / node_id
        scratch_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["GRAPH_SCRATCH_DIR"] = str(scratch_dir)
        env["GRAPH_NODE_ID"] = node_id
        env["GRAPH_RUN_ID"] = self.run_id

        # 3. Verifier hash pre-check
        try:
            self.verify_verifier_hash(node)
        except Exception as e:
            self.record_receipt(node_id, attempt=1, exit_code=1, contract_ok=False, diff_hash="")
            print(f"[ERROR] Verifier integrity check failed for node '{node_id}': {e}", file=sys.stderr)
            return False

        # Record pre-node state
        pre_node_head = self.get_current_head()
        pre_node_hash = self.get_porcelain_hash()

        # 4. Attempt loop
        attempts = 0
        cmd = node.get("command_or_eval", "")

        while attempts <= self.max_retries:
            attempts += 1
            print(f"[NODE {node_id}] Attempt {attempts}/{self.max_retries + 1}: {cmd}")

            # Reset working tree only for sequential mutation nodes (never for concurrent read nodes)
            if attempts > 1 and is_mutation and self.is_git_repo and pre_node_head:
                self.emit_progress("retry", node_id=node_id, attempt=attempts)
                run_cmd(["git", "reset", "--hard", pre_node_head], cwd=self.workdir)
                run_cmd(["git", "clean", "-fd"], cwd=self.workdir)

            # L1/L2/A4: mark node active in state.json and emit progress event
            stdout_path = scratch_dir / f"attempt_{attempts}_stdout.log"
            stderr_path = scratch_dir / f"attempt_{attempts}_stderr.log"
            with self.state_lock:
                self.active_nodes[node_id] = {
                    "id": node_id,
                    "type": node_type,
                    "label": node.get("label") or node_id,
                    "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "pid": os.getpid(),
                    "transcript_path": str(stdout_path),
                }
            self.save_state("running")
            self.emit_progress("node_started", node_id=node_id, label=node.get("label") or node_id, attempt=attempts)

            try:
                rc, stdout, stderr = run_cmd([find_bash(), "-c", cmd], cwd=self.workdir, env=env, timeout=timeout)
            finally:
                with self.state_lock:
                    self.active_nodes.pop(node_id, None)
                self.save_state("running")
                self.emit_progress("node_finished", node_id=node_id, attempt=attempts)

            # Persist stdout and stderr logs to scratch
            stdout_path.write_text(stdout, encoding="utf-8")
            stderr_path.write_text(stderr, encoding="utf-8")
            stdout_hash = compute_sha256(stdout)
            stderr_hash = compute_sha256(stderr)

            diff_hash = self.get_porcelain_hash()
            post_cmd_head = self.get_current_head()
            contract_ok = (rc == 0)

            # Invariant: Non-mutation nodes must never alter HEAD or working tree status
            if not is_mutation and self.is_git_repo:
                if post_cmd_head != pre_node_head:
                    print(f"[ERROR] Non-mutation node '{node_id}' moved HEAD autonomously!", file=sys.stderr)
                    contract_ok = False
                    rc = 1
                if diff_hash != pre_node_hash:
                    print(f"[ERROR] Non-mutation node '{node_id}' modified tracked or untracked files!", file=sys.stderr)
                    contract_ok = False
                    rc = 1

            # Invariant: Mutation nodes must NEVER commit by themselves (runner owns commits)
            if is_mutation and self.is_git_repo and post_cmd_head != pre_node_head:
                print(f"[ERROR] Mutation node '{node_id}' moved HEAD autonomously (self-committing is prohibited)!", file=sys.stderr)
                contract_ok = False
                rc = 1

            # Enforce mutation boundaries over status AND diff paths
            if rc == 0 and is_mutation and contract_ok:
                try:
                    self.enforce_mutation_boundaries(node, pre_node_head)
                except Exception as e:
                    print(f"[ERROR] Mutation boundary violated: {e}", file=sys.stderr)
                    contract_ok = False
                    rc = 1

            commit_sha = None
            if rc == 0 and is_mutation and contract_ok and self.is_git_repo:
                run_cmd(["git", "add", "."], cwd=self.workdir)
            # A mutation that leaves the tree unchanged (already in the desired state) succeeds
            # without a commit instead of failing on "nothing to commit".
            nothing_staged = False
            if rc == 0 and is_mutation and contract_ok and self.is_git_repo:
                rc_staged, _, _ = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=self.workdir)
                nothing_staged = (rc_staged == 0)
                if nothing_staged:
                    print(f"[NODE {node_id}] No changes produced; nothing to commit")
            if rc == 0 and is_mutation and contract_ok and self.is_git_repo and not nothing_staged:
                commit_msg = (
                    f"graph({self.graph_id}): node {node_id} success\n\n"
                    "Evolution-Check: none\n"
                    "Justification: automated graph node mutation commit"
                )
                commit_cmd = ["git", "commit", "-m", commit_msg]
                rc_commit, commit_out, commit_err = run_cmd(commit_cmd, cwd=self.workdir)
                if rc_commit != 0:
                    print(f"[ERROR] git commit failed for node '{node_id}': {commit_err or commit_out}", file=sys.stderr)
                    contract_ok = False
                    rc = 1
                else:
                    commit_sha = self.get_current_head()

            self.record_receipt(
                node_id, attempt=attempts, exit_code=rc, contract_ok=contract_ok,
                diff_hash=diff_hash, commit_sha=commit_sha,
                stdout_hash=stdout_hash, stderr_hash=stderr_hash
            )

            if rc == 0 and contract_ok:
                print(f"[NODE {node_id}] SUCCESS")
                self.completed_nodes.add(node_id)
                return True

            print(f"[NODE {node_id}] Attempt {attempts} failed with exit code {rc}")
            if attempts > self.max_retries:
                break

        # Node exhausted retries
        self.failed_nodes.add(node_id)
        escalation = node.get("failure_escalation", "rollback_and_halt")
        print(f"[NODE {node_id}] Failure escalation: {escalation}", file=sys.stderr)

        if escalation == "fallback_node":
            fb_id = node.get("fallback_node_id")
            if fb_id and fb_id in self.nodes:
                unmet = [d for d in self.nodes[fb_id].get("depends_on", []) if d not in self.completed_nodes]
                if unmet:
                    print(f"Fallback node '{fb_id}' cannot run: unmet dependencies {unmet}", file=sys.stderr)
                    return False
                print(f"[FALLBACK] Resetting debris and substituting node '{node_id}' with fallback node '{fb_id}'")
                if is_mutation and self.is_git_repo and pre_node_head:
                    run_cmd(["git", "reset", "--hard", pre_node_head], cwd=self.workdir)
                    run_cmd(["git", "clean", "-fd"], cwd=self.workdir)

                fb_success = self.execute_node(fb_id)
                if fb_success:
                    self.failed_nodes.discard(node_id)
                    self.substituted_nodes[node_id] = fb_id
                    self.completed_nodes.add(node_id)  # Mark original as substituted
                    return True
            print(f"Fallback node '{fb_id}' failed or missing", file=sys.stderr)
            return False
        else:
            print(f"Node '{node_id}' exhausted all {self.max_retries} retries", file=sys.stderr)
            return False

    def run(self) -> int:
        """Execute the DAG with deterministic manifest-order scheduling and main-thread rollback."""
        print(f"=== Starting Graph Run: {self.graph_id} ({self.run_id}) ===")
        print(f"Workdir: {self.workdir} | Approval: {self.approval_mode} | Receipts: {self.receipts_file}")

        try:
            self.validate_manifest_integrity()
            self.verify_clean_git()
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1

        cp_err = self._verify_control_plane_gate()
        if cp_err:
            print(f"ERROR: {cp_err}", file=sys.stderr)
            self.emit_progress("halt", status="control_plane_gate_failed", reason=cp_err)
            self.save_state("control_plane_gate_failed", error=cp_err)
            return 1

        self.save_state("running")
        success = False

        try:
            # Separate primary nodes and fallback nodes
            primary_nodes = {nid: n for nid, n in self.nodes.items() if nid not in self.fallback_nodes}

            # Validate workspace requirement
            mutations = [n for n in primary_nodes.values() if n.get("type") == "sequential_mutation"]
            if mutations and not self.is_git_repo:
                print("ERROR: Mutations require a git workspace. Use --worktree or --create-worktree.", file=sys.stderr)
                self.rollback_and_halt("Mutations require a git workspace")
                return 1

            # Manifest-order execution loop
            remaining = set(primary_nodes.keys())
            while remaining:
                ready_nodes = [
                    n["id"] for n in self.nodes_list
                    if n["id"] in remaining and all(dep in self.completed_nodes for dep in n.get("depends_on", []))
                ]

                if not ready_nodes:
                    self.rollback_and_halt("Deadlock detected: No eligible nodes ready to run")
                    return 1

                parallel_reads = [nid for nid in ready_nodes if primary_nodes[nid].get("type") == "parallel_read"]
                other_ready = [nid for nid in ready_nodes if primary_nodes[nid].get("type") != "parallel_read"]

                if parallel_reads:
                    pre_hash = self.get_porcelain_hash()
                    pre_head = self.get_current_head()
                    batch = parallel_reads[:self.max_concurrency]
                    print(f"[PARALLEL BATCH] Running {len(batch)} parallel read node(s)...")

                    batch_failed = False
                    with ThreadPoolExecutor(max_workers=self.max_concurrency) as pool:
                        futures = {pool.submit(self.execute_node, nid): nid for nid in batch}
                        for f in as_completed(futures):
                            nid = futures[f]
                            try:
                                res = f.result()
                                if not res:
                                    batch_failed = True
                                else:
                                    remaining.remove(nid)
                            except Exception as e:
                                print(f"[ERROR] Worker exception on node '{nid}': {e}", file=sys.stderr)
                                batch_failed = True

                    if batch_failed:
                        self.rollback_and_halt("Parallel read node failed execution")
                        return 1

                    # Barrier check post parallel batch
                    post_hash = self.get_porcelain_hash()
                    post_head = self.get_current_head()
                    if pre_hash != post_hash or pre_head != post_head:
                        self.rollback_and_halt("Barrier integrity check failed: Parallel read phase modified tracked files or moved HEAD.")
                        return 1

                elif other_ready:
                    nid = other_ready[0]
                    node_ok = self.execute_node(nid)
                    if not node_ok:
                        self.rollback_and_halt(f"Node '{nid}' execution failed")
                        return 1
                    remaining.remove(nid)

            success = True
            self.save_state("success")
            print(f"=== Graph Run SUCCESS: All {len(primary_nodes)} primary nodes completed. ===")
            print(f"Receipts saved to: {self.receipts_file}")
            return 0
        except BaseException as e:
            if not success:
                self.rollback_and_halt(f"Run aborted due to exception: {e}")
            raise


def create_isolated_worktree(base: str) -> Tuple[Path, str]:
    """Create a linked worktree under <repo-root>/.worktrees/ and return (path, run_id); exit on failure."""
    run_id = f"run_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    rc_top, top_out, top_err = run_cmd(["git", "rev-parse", "--show-toplevel"])
    if rc_top != 0 or not top_out.strip():
        print(f"ERROR: --create-worktree must run inside a git repository: {top_err}", file=sys.stderr)
        sys.exit(1)
    worktree_path = Path(top_out.strip()) / ".worktrees" / f"graph-{run_id}"
    worktree_path.parent.mkdir(parents=True, exist_ok=True)
    rc, _, err = run_cmd(["git", "worktree", "add", "-b", f"graph-{run_id}", str(worktree_path), base])
    if rc != 0:
        print(f"ERROR: Failed to create git worktree at {worktree_path}: {err}", file=sys.stderr)
        sys.exit(1)
    print(f"Created isolated worktree at: {worktree_path}")
    return worktree_path, run_id


def resolve_workspace(args: argparse.Namespace, has_mutations: bool) -> Tuple[Path, Optional[str], bool]:
    """Pick the workdir from CLI flags; return (workdir, run_id, destructive_rollback); exit on misuse.

    Runs in the caller's own checkout (--no-workspace or no flag) never reset or clean it on failure.
    """
    if args.no_workspace and not has_mutations:
        return Path.cwd(), None, False
    if args.create_worktree and not args.no_workspace:
        workdir, run_id = create_isolated_worktree(args.base)
        return workdir, run_id, True
    if args.worktree and not args.no_workspace:
        workdir = Path(args.worktree)
        if not workdir.is_dir():
            print(f"ERROR: Specified worktree directory does not exist: {workdir}", file=sys.stderr)
            sys.exit(1)
        if has_mutations and not is_linked_worktree(workdir):
            print(f"WARNING: --worktree '{workdir}' is not a linked git worktree (it may be your main checkout). "
                  "Failure handling runs git reset --hard and git clean -fd there.", file=sys.stderr)
        return workdir, None, True
    if has_mutations:
        if args.no_workspace:
            print("ERROR: --no-workspace is prohibited for graphs containing sequential_mutation nodes. "
                  "Mutations require an isolated git worktree.", file=sys.stderr)
        else:
            print("ERROR: Manifest contains mutations. You must specify --worktree <path> or --create-worktree.", file=sys.stderr)
        sys.exit(1)
    return Path.cwd(), None, False


def main() -> None:
    """Parse CLI arguments, resolve the workspace, and run the graph."""
    parser = argparse.ArgumentParser(description="Deterministic Graph Manifest Runner")
    parser.add_argument("manifest", nargs="?", help="Path to graph-manifest.json file")
    parser.add_argument("--status", metavar="RUN_DIR", help="Print live status and active_nodes of a run directory and exit")
    parser.add_argument("--json", action="store_true", help="JSON output for --status")
    parser.add_argument("--worktree", help="Path to existing git worktree directory")
    parser.add_argument("--create-worktree", action="store_true", help="Create new git worktree and run in it")
    parser.add_argument("--base", default="HEAD", help="Base git ref for --create-worktree (default: HEAD)")
    parser.add_argument("--no-workspace", action="store_true", help="Run in current directory (read-only DAGs only)")
    parser.add_argument("--approval", choices=["prompt", "none"], default="prompt",
                        help="Approval mode: 'prompt' (interactive) or 'none' (requires --expect-manifest-sha256 for mutations)")
    parser.add_argument("--expect-manifest-sha256", help="Expected SHA256 hex digest of approved manifest")
    parser.add_argument("--run-dir", help="Directory where graph-run receipt and state records are stored "
                                          "(default: <git-common-dir>/graph-run)")
    parser.add_argument("--control-plane-task", default=None, help="Opt-in control-plane task ID to verify Gate 1 APPROVED before mutations")
    parser.add_argument("--progress-file", default=None, help="Optional newline-JSON progress event file")
    parser.add_argument("--skills-root", default=None, help="Override installed skills root (for sibling verifier lookup)")

    args = parser.parse_args()
    if args.status:
        run_dir = Path(args.status)
        state_file = run_dir / "state.json"
        if not state_file.is_file():
            print(f"ERROR: state.json not found in {run_dir}", file=sys.stderr)
            sys.exit(1)
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if args.json:
            print(json.dumps(state, indent=2))
        else:
            print(f"Graph: {state.get('graph_id')}  Run: {state.get('run_id')}  Status: {state.get('status')}")
            active = state.get("active_nodes") or []
            print(f"Active nodes ({len(active)}): " + (", ".join(f"{n['id']}[{n.get('label', n['id'])}]" for n in active) or "none"))
            print(f"Completed: {len(state.get('completed_nodes') or [])}  Failed: {len(state.get('failed_nodes') or [])}")
        sys.exit(0)

    if not args.manifest:
        parser.print_help()
        sys.exit(2)
    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        print(f"ERROR: Manifest file not found: {manifest_path}", file=sys.stderr)
        sys.exit(1)

    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except Exception as e:
        print(f"ERROR: Failed to read or parse manifest {manifest_path}: {e}", file=sys.stderr)
        sys.exit(1)

    raw_nodes = manifest.get("nodes", []) if isinstance(manifest, dict) else []
    mutations = [n for n in (raw_nodes if isinstance(raw_nodes, list) else [])
                 if isinstance(n, dict) and n.get("type") == "sequential_mutation"]
    workdir, run_id, destructive_rollback = resolve_workspace(args, bool(mutations))

    custom_run_dir = Path(args.run_dir) if args.run_dir else None

    runner = GraphRunner(
        manifest_path=manifest_path,
        workdir=workdir,
        approval_mode=args.approval,
        run_id=run_id,
        run_dir=custom_run_dir,
        expected_manifest_sha=args.expect_manifest_sha256,
        parsed_manifest=(manifest, manifest_bytes),
        destructive_rollback=destructive_rollback,
        control_plane_task=args.control_plane_task,
        progress_file=Path(args.progress_file) if args.progress_file else None,
        skills_root=Path(args.skills_root) if args.skills_root else None,
    )
    exit_code = runner.run()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
