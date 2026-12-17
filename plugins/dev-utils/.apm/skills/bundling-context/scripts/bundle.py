#!/usr/bin/env python
"""
bundle.py (CLI)
=====================================

Purpose:
    Reads a JSON manifest file and concatenates file contents into a single 
    Markdown artifact for LLM context sharing.

Layer: Context / Technical Documentation

Usage Examples:
    python bundle.py --manifest manifest.json --bundle output.md

Supported Object Types:
    Files (text, markdown, code), Directories (recursive)

CLI Arguments:
    --manifest: Path to the JSON manifest file
    --bundle: Output path for the generated Markdown bundle

Input Files:
    - JSON manifest specifying files/directories to include
    - .gitignore (for default exclusion logic)

Output:
    - Single Markdown file with title, metadata, index, and fenced code blocks

Key Functions:
    - bundle_files(): Primary orchestrator for resolution and bundling
    - load_gitignore_patterns(): Parses exclusion rules
    - is_ignored(): Validates files against glob patterns
    - _is_default_excluded(): Filters lockfiles, minified assets, and vendor dirs
    - _guard_base64(): Strips or flags long embedded data:base64 payloads
    - _signal_sort_key(): Orders bundled files by architectural signal tier

Script Dependencies:
    - Python 3.8+ Standard Library only (os, sys, re, json, argparse, fnmatch, pathlib)

Consumed by:
    - Context Bundler Plugin
    - Technical Review Sub-agents
"""


import os
import re
import sys
import json
import argparse
import fnmatch
from pathlib import Path
from datetime import datetime

# Windows encoding safety: ensures emojis/unicode don't crash the console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, Exception):
        pass

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB safety limit
DEFAULT_MAX_FILE_TOKENS = 25000
DEFAULT_MAX_FILE_BYTES = 100000
DEFAULT_BASE64_MIN_CHARS = 500
DEFAULT_EXCLUDED_FILES = frozenset({
    'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'Cargo.lock', 'poetry.lock'
})
DEFAULT_EXCLUDED_SUFFIXES = ('.min.js', '.min.css')
DEFAULT_EXCLUDED_DIRS = frozenset({'vendor', 'third_party'})
BASE64_DATA_URI_RE = re.compile(
    rf'data:([a-zA-Z0-9.+_-]+/[a-zA-Z0-9.+_-]+);base64,[A-Za-z0-9+/=]{{{DEFAULT_BASE64_MIN_CHARS},}}'
)


def _is_default_excluded(file_path: Path) -> bool:
    """Return True if file_path is a lockfile, minified/bundle asset, or inside a vendor dir."""
    name = file_path.name
    if name in DEFAULT_EXCLUDED_FILES:
        return True
    if name.endswith(DEFAULT_EXCLUDED_SUFFIXES) or '.bundle.' in name:
        return True
    return any(part in DEFAULT_EXCLUDED_DIRS for part in file_path.parts[:-1])


def _guard_base64(content: str, mode: str = 'strip') -> tuple:
    """Handle long embedded data:<mime>;base64,... URIs according to mode ('strip', 'skip', 'keep')."""
    if mode == 'keep' or not BASE64_DATA_URI_RE.search(content):
        return content, False
    if mode == 'skip':
        return '', True
    stripped = BASE64_DATA_URI_RE.sub(r'data:\1;base64,[BASE64_OMITTED]', content)
    return stripped, True


def _signal_sort_key(entry: dict) -> tuple:
    """Return (tier, path) so core docs, specs, evals, and source precede tests and assets."""
    path_str = entry.get('path', '').replace('\\', '/')
    parts = [p.lower() for p in Path(path_str).parts]
    name = parts[-1] if parts else ''
    if name == 'prompt.md':
        return (0, path_str)
    if name in ('skill.md', 'readme.md'):
        return (1, path_str)
    if any(p in ('references', 'docs') for p in parts):
        return (2, path_str)
    if 'evals' in parts:
        return (3, path_str)
    if 'scripts' in parts:
        is_test = name.startswith('test_') or name.endswith('_test.py') or '.test.' in name
        return (5 if is_test else 4, path_str)
    if 'tests' in parts or name.startswith('test_') or '.test.' in name:
        return (5, path_str)
    if any(p in ('assets', 'examples') for p in parts):
        return (6, path_str)
    return (7, path_str)


# Logic: Resolves .gitignore patterns to avoid bundling system junk
def load_gitignore_patterns(project_root: Path) -> list:
    """
    Parses the local .gitignore file and adds common system defaults.
    
    Args:
        project_root: The base directory of the repository.
        
    Returns:
        List of glob patterns to ignore.
    """

    patterns = ['.git', '__pycache__', 'node_modules', '.env']
    gi_path = project_root / '.gitignore'
    if gi_path.exists():
        try:
            with open(gi_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        patterns.append(line)
        except Exception:
            pass
    return patterns


# Logic: Determines if a file should be excluded from the bundle
def is_ignored(file_path: Path, project_root: Path, patterns: list) -> bool:
    """
    Checks a file path against a list of ignore patterns.
    
    Args:
        file_path: Absolute path to the file.
        project_root: Root directory for relative path calculation.
        patterns: List of fnmatch-compatible patterns.
        
    Returns:
        True if the file matches any ignore pattern.
    """

    try:
        rel_path = str(file_path.relative_to(project_root)).replace('\\', '/')
    except ValueError:
        return False

    ignored = False
    for pattern in patterns:
        negate = pattern.startswith('!')
        clean_pattern = pattern.lstrip('!').strip('/')
        if (fnmatch.fnmatch(rel_path, clean_pattern) or
                fnmatch.fnmatch(rel_path, f"{clean_pattern}/*") or
                fnmatch.fnmatch(rel_path, f"*/{clean_pattern}/*") or
                fnmatch.fnmatch(rel_path, f"*/{clean_pattern}")):
            ignored = not negate
    return ignored


def _load_manifest(manifest_path: Path) -> dict:
    """Load and parse the JSON manifest file; exits with code 1 on failure."""
    try:
        with open(manifest_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Error loading manifest '{manifest_path}': {e}")
        sys.exit(1)


def _process_resolved_file(file_path: Path, reported_path: str, note: str,
                            dir_source_path: str | None,
                            project_root: Path, seen_real_paths: dict,
                            max_file_tokens: int = DEFAULT_MAX_FILE_TOKENS,
                            max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                            base64_mode: str = 'strip') -> dict:
    """Process one resolved file: dedup, size/token cap, base64 guard, read content, symlink note."""
    real_path = os.path.realpath(file_path)
    is_symlink = file_path.is_symlink()

    if real_path in seen_real_paths:
        return {'path': reported_path, 'note': note, 'symlink_to': seen_real_paths[real_path]}

    seen_real_paths[real_path] = reported_path
    file_size = file_path.stat().st_size
    if file_size > MAX_FILE_SIZE_BYTES:
        return {'path': reported_path, 'note': note, 'too_large': True,
                'skip_reason': f'~{file_size // 4:,} tokens — exceeds 5MB hard limit'}

    try:
        with open(file_path, 'r', encoding='utf-8') as peek:
            content = peek.read()
    except UnicodeDecodeError:
        return {'path': reported_path, 'note': note, 'binary': True}

    content, had_base64 = _guard_base64(content, base64_mode)
    if had_base64 and base64_mode == 'skip':
        return {'path': reported_path, 'note': note, 'too_large': True,
                'skip_reason': 'embedded base64 payload'}

    tokens = len(content) // 4
    content_bytes = len(content.encode('utf-8'))
    if (max_file_tokens > 0 and tokens > max_file_tokens) or (max_file_bytes > 0 and content_bytes > max_file_bytes):
        est_tokens = max(tokens, file_size // 4)
        return {'path': reported_path, 'note': note, 'too_large': True,
                'skip_reason': f'~{est_tokens:,} tokens — exceeds per-file cap'}

    file_note = f"{note} (from {dir_source_path})" if (dir_source_path is not None and note) else (f"from {dir_source_path}" if dir_source_path is not None else note)
    if had_base64:
        file_note = f"{file_note} [base64 stripped]" if file_note else "[base64 stripped]"
    if is_symlink:
        real_rel = str(Path(real_path).relative_to(project_root)).replace('\\', '/') \
            if Path(real_path).is_relative_to(project_root) else real_path
        file_note = f"{file_note} [symlink → {real_rel}]" if file_note else f"[symlink → {real_rel}]"

    return {'path': reported_path, 'note': file_note, 'tokens': tokens, 'content': content}


def _resolve_directory_entry(actual_path: Path, path_str: str, note: str, project_root: Path,
                              ignore_patterns: list, seen_real_paths: dict,
                              include_generated: bool = False,
                              max_file_tokens: int = DEFAULT_MAX_FILE_TOKENS,
                              max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                              base64_mode: str = 'strip') -> list:
    """Walk a directory manifest entry and process each contained file. Returns list of entry dicts."""
    results = []
    for file_path in sorted(actual_path.rglob('*')):
        if not file_path.is_file():
            continue
        if is_ignored(file_path, project_root, ignore_patterns):
            continue
        if not include_generated and _is_default_excluded(file_path):
            continue

        rel_path = str(file_path.relative_to(project_root)).replace('\\', '/') \
            if file_path.is_relative_to(project_root) else str(file_path).replace('\\', '/')

        results.append(_process_resolved_file(
            file_path, rel_path, note, path_str, project_root, seen_real_paths,
            max_file_tokens=max_file_tokens, max_file_bytes=max_file_bytes, base64_mode=base64_mode,
        ))
    return results


def _resolve_single_file_entry(actual_path: Path, path_str: str, note: str,
                                project_root: Path, seen_real_paths: dict,
                                max_file_tokens: int = DEFAULT_MAX_FILE_TOKENS,
                                max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                                base64_mode: str = 'strip') -> dict:
    """Process a direct (non-directory) manifest file entry. Explicit entries always bypass gitignore."""
    return _process_resolved_file(
        actual_path, path_str, note, None, project_root, seen_real_paths,
        max_file_tokens=max_file_tokens, max_file_bytes=max_file_bytes, base64_mode=base64_mode,
    )


def _resolve_all_files(manifest: dict, project_root: Path,
                       include_generated: bool = False,
                       max_file_tokens: int = DEFAULT_MAX_FILE_TOKENS,
                       max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                       base64_mode: str = 'strip',
                       signal_sort: bool = True) -> tuple:
    """Resolve every manifest file/directory entry into bundle entries.

    Returns (resolved_files, total_tokens, valid_file_count).
    """
    files = manifest.get('files', [])

    ignore_patterns = load_gitignore_patterns(project_root)
    ignore_patterns.extend(manifest.get('excludes', []))

    resolved_files = []
    seen_real_paths: dict = {}

    print("🔍 Resolving files and calculating token budgets...")

    for entry in files:
        path_str = entry.get('path', '').strip()
        note = entry.get('note', '')

        if not path_str:
            print(f"⚠️  Skipping manifest entry with empty 'path' — possible key typo: {entry}")
            resolved_files.append({'path': '(empty path — skipped)', 'note': str(entry), 'missing': True})
            continue

        actual_path = project_root / path_str

        if actual_path.is_dir():
            resolved_files.extend(
                _resolve_directory_entry(
                    actual_path, path_str, note, project_root, ignore_patterns, seen_real_paths,
                    include_generated=include_generated, max_file_tokens=max_file_tokens,
                    max_file_bytes=max_file_bytes, base64_mode=base64_mode,
                )
            )
        elif not actual_path.exists():
            resolved_files.append({'path': path_str, 'note': note, 'missing': True})
        else:
            resolved_files.append(
                _resolve_single_file_entry(
                    actual_path, path_str, note, project_root, seen_real_paths,
                    max_file_tokens=max_file_tokens, max_file_bytes=max_file_bytes, base64_mode=base64_mode,
                )
            )

    if signal_sort:
        resolved_files.sort(key=_signal_sort_key)

    total_tokens = sum(e.get('tokens', 0) for e in resolved_files)
    valid_file_count = sum(1 for e in resolved_files if 'tokens' in e)
    return resolved_files, total_tokens, valid_file_count


def _write_bundle_header(out, title: str, description: str, valid_file_count: int, total_tokens: int) -> None:
    """Write the bundle title, generated timestamp, description, and metadata section."""
    out.write(f"# {title}\n")
    out.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

    if description:
        out.write(f"{description}\n\n")

    out.write("### 📊 Bundle Metadata\n")
    out.write(f"- **Total Files:** {valid_file_count}\n")
    out.write(f"- **Estimated Tokens:** ~{total_tokens:,}\n")
    if total_tokens > 100000:
        out.write("- ⚠️ *Warning: This bundle is extremely large. Ensure your target LLM supports 100k+ context windows.*\n")
    out.write("\n---\n\n")


def _write_bundle_index(out, resolved_files: list) -> None:
    """Write the numbered index section listing each file's status and token count."""
    out.write("## 📑 Index\n")
    cumulative_tokens = 0
    for idx, entry in enumerate(resolved_files, 1):
        path_str = entry.get('path', '')
        note = entry.get('note', '')

        if entry.get('missing'):
            out.write(f"{idx}. ❌ `{path_str}` - *FILE NOT FOUND*\n")
        elif entry.get('binary'):
            out.write(f"{idx}. 🗜️ `{path_str}` - *[Binary File Skipped]*\n")
        elif entry.get('too_large'):
            reason = entry.get('skip_reason', 'Exceeds per-file cap')
            out.write(f"{idx}. ⚠️ `{path_str}` - *[Skipped: {reason}]*\n")
        elif entry.get('symlink_to'):
            out.write(f"{idx}. 🔗 `{path_str}` - *[Symlink — content already included from `{entry['symlink_to']}`]*\n")
        else:
            tokens = entry.get('tokens', 0)
            cumulative_tokens += tokens
            out.write(f"{idx}. `{path_str}` ({tokens:,} tokens | {cumulative_tokens:,} total)")
            if note:
                out.write(f" - {note}")
            out.write("\n")

    out.write("\n---\n\n")


# Map common extensions to markdown fence languages
LANG_MAP = {
    'md': 'markdown', 'mdx': 'markdown', 'py': 'python', 'json': 'json',
    'ts': 'typescript', 'tsx': 'typescript', 'js': 'javascript', 'jsx': 'javascript',
    'yml': 'yaml', 'yaml': 'yaml', 'toml': 'toml', 'sql': 'sql', 'sh': 'bash',
    'bash': 'bash', 'html': 'html', 'css': 'css', 'go': 'go', 'rs': 'rust',
    'cpp': 'cpp', 'c': 'c', 'h': 'c', 'java': 'java'
}


def _write_bundle_content(out, resolved_files: list) -> None:
    """Write each successfully-read file's content as a fenced code block."""
    for entry in resolved_files:
        if entry.get('missing') or entry.get('binary') or entry.get('too_large') or entry.get('symlink_to'):
            continue

        path_str = entry.get('path', '')
        note = entry.get('note', '')
        content = entry.get('content', '')

        out.write(f"## File: `{path_str}`\n")
        if note:
            out.write(f"> Note: {note}\n\n")

        ext = Path(path_str).suffix.lower().strip('.')
        lang = LANG_MAP.get(ext, ext if ext else 'text')

        if lang == 'markdown':
            out.write("````markdown\n")
            out.write(content if content.endswith('\n') else content + '\n')
            out.write("````\n\n")
        else:
            out.write(f"```{lang}\n")
            out.write(content if content.endswith('\n') else content + '\n')
            out.write("```\n\n")

        out.write("---\n\n")


# Logic: Primary orchestration of the bundling process
def bundle_files(manifest_path: Path, output_path: Path,
                 include_generated: bool = False,
                 max_file_tokens: int = DEFAULT_MAX_FILE_TOKENS,
                 max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                 base64_mode: str = 'strip',
                 signal_sort: bool = True) -> None:
    """
    Reads the manifest, resolves all files (handling symlinks), and writes the Markdown bundle.

    Args:
        manifest_path: Path to the JSON manifest.
        output_path: Destination path for the .md bundle.
        include_generated: Include lockfiles, minified assets, and vendor dirs when True.
        max_file_tokens: Per-file token cap (0 disables).
        max_file_bytes: Per-file byte cap (0 disables).
        base64_mode: Handling for long data:base64 URIs ('strip', 'skip', or 'keep').
        signal_sort: Order files by architectural signal tier when True.
    """
    manifest = _load_manifest(manifest_path)

    title = manifest.get('title', 'Context Bundle')
    description = manifest.get('description', '')
    project_root = Path.cwd()

    resolved_files, total_tokens, valid_file_count = _resolve_all_files(
        manifest, project_root,
        include_generated=include_generated,
        max_file_tokens=max_file_tokens,
        max_file_bytes=max_file_bytes,
        base64_mode=base64_mode,
        signal_sort=signal_sort,
    )

    with open(output_path, 'w', encoding='utf-8') as out:
        _write_bundle_header(out, title, description, valid_file_count, total_tokens)
        _write_bundle_index(out, resolved_files)
        _write_bundle_content(out, resolved_files)

    print(f"✅ Context successfully bundled into -> {output_path}")
    print(f"📊 Processed {valid_file_count} files (~{total_tokens:,} tokens).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a markdown context bundle from a JSON manifest.")
    parser.add_argument("--manifest", required=True, type=Path, help="Path to the JSON manifest.")
    parser.add_argument("--bundle", required=True, type=Path, help="Output path for the Markdown file.")
    parser.add_argument("--include-generated", "--no-default-excludes", dest="include_generated", action="store_true",
                        help="Include lockfiles, minified assets, and vendor directories.")
    parser.add_argument("--max-file-tokens", type=int, default=DEFAULT_MAX_FILE_TOKENS,
                        help=f"Per-file token cap (default: {DEFAULT_MAX_FILE_TOKENS}; 0 disables).")
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES,
                        help=f"Per-file byte cap (default: {DEFAULT_MAX_FILE_BYTES}; 0 disables).")
    parser.add_argument("--base64-mode", choices=("strip", "skip", "keep"), default="strip",
                        help="Handling for long data:base64 URIs (default: strip).")
    parser.add_argument("--no-signal-sort", dest="signal_sort", action="store_false",
                        help="Preserve manifest/alphabetical order instead of architectural signal ordering.")
    args = parser.parse_args()
    bundle_files(
        args.manifest, args.bundle,
        include_generated=args.include_generated,
        max_file_tokens=args.max_file_tokens,
        max_file_bytes=args.max_file_bytes,
        base64_mode=args.base64_mode,
        signal_sort=args.signal_sort,
    )
