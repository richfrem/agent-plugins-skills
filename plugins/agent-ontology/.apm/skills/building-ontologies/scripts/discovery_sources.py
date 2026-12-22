"""Read sanitized local artifacts as inert evidence. Never execute their contents."""

import hashlib
import re
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from constants import DISCOVERY_TEXT


def sha(raw: bytes) -> str:
    """Return the SHA-256 hex digest."""
    return hashlib.sha256(raw).hexdigest()


def extract(path: Path) -> tuple[dict[str, str], list[str]]:
    """Return exact addressable blocks and conservative extraction warnings."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        raw = subprocess.run(
            ["pdftotext", "-layout", str(path.resolve()), "-"],
            capture_output=True,
            timeout=30,
            check=True,
        )
        pages = raw.stdout.decode().rstrip("\n").split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        blocks = {f"page={i}": p for i, p in enumerate(pages, 1)}
        issues = (
            ["OCR or page review required"]
            if not pages or any(not p.strip() for p in pages) or raw.stderr
            else []
        )
        return blocks, issues
    if suffix == ".docx":
        with zipfile.ZipFile(path) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 16000000:
                raise ValueError
            root = ET.fromstring(z.read(info))
            warnings = (
                ["review tracked changes, figures or omitted content"]
                if any(
                    root.findall(".//{*}" + k)
                    for k in ("ins", "del", "drawing", "pict", "object", "altChunk")
                )
                or any("vbaProject" in n for n in z.namelist())
                else []
            )

        def text(e: ET.Element) -> str:
            """Return the visible text of one element."""
            return " ".join(n.text or "" for n in e.findall(".//{*}t"))

        blocks = {
            f"paragraph={i}": text(p)
            for i, p in enumerate(root.findall("./{*}body/{*}p"), 1)
        }
        for i, t in enumerate(root.findall("./{*}body/{*}tbl"), 1):
            for j, row in enumerate(t.findall("./{*}tr"), 1):
                for k, cell in enumerate(row.findall("./{*}tc"), 1):
                    blocks[f"table={i}/row={j}/cell={k}"] = text(cell)
        return blocks, warnings
    if suffix not in DISCOVERY_TEXT:
        return {}, ["convert or inspect unsupported format locally"]
    text = path.read_text(encoding="utf8")
    if re.search(
        r"(?i)\binsert\s+into\b|\bcopy\b.*\bfrom stdin\b|BEGIN .*PRIVATE KEY|password\s*=",
        text,
    ):
        return {}, ["sanitize source before use"]
    return {f"L{i}": v for i, v in enumerate(text.splitlines(), 1)}, []


def inspect_source(
    area: Path, src: dict[str, Any], cache: dict[tuple, tuple] | None = None
) -> dict[str, Any]:
    """Check one local locator without exposing raw extraction or absolute paths."""
    try:
        name, loc = src["locator"].split("#", 1)
        path = (area / name).resolve()
        if not path.is_relative_to(area.resolve()) or not path.is_file():
            return {"quality": "missing"}
        # Cache only for this analysis. Each locator gets its own quality flags.
        if cache is None:
            cache = {}
        stat = path.stat()
        fingerprint = (path, stat.st_size, stat.st_mtime_ns, stat.st_ino)
        if fingerprint not in cache:
            cache[fingerprint] = (*extract(path), sha(path.read_bytes()))
        blocks, warnings, original = cache[fingerprint]
        issues = list(warnings)
        first = loc.split("/section=")[0]
        span = re.fullmatch(r"L(\d+)-L(\d+)", first)
        if span:
            start, end = map(int, span.groups())
            if not 0 < start <= end <= len(blocks):
                raise ValueError
            passage = " ".join(blocks[f"L{i}"] for i in range(start, end + 1))
        else:
            passage = blocks.get(first, "")
        passage = " ".join(passage.split())
        if "/section=" in loc and "Section " + loc.split("/section=")[1] not in passage:
            issues.append("section mismatch")
        if not passage:
            issues.append("empty or missing locator")
        return {
            "quality": "partial" if issues else "located",
            "issues": issues,
            "original": original,
            "derived": sha(passage.encode()),
            "method": "pdftotext"
            if path.suffix.lower() == ".pdf"
            else "OOXML"
            if path.suffix.lower() == ".docx"
            else "UTF-8",
            "passage": passage,
        }
    except (
        OSError,
        ValueError,
        ET.ParseError,
        zipfile.BadZipFile,
        RuntimeError,
        KeyError,
        subprocess.SubprocessError,
    ):
        return {
            "quality": "unreadable",
            "issues": ["check converter, encryption, scan or locator"],
        }
