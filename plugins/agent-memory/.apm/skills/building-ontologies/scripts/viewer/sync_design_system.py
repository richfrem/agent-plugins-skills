#!/usr/bin/env python3
"""Copy the pinned B.C. Design System assets the report viewer needs.

Usage:
    python3 sync_design_system.py --from <bc-gov-design-system>/assets [--commit <sha>]

Copies `colors_and_type.css`, BC Sans Regular and Bold (woff2), the font licence and the logo
into `vendor/bc-gov-design-system/`, then writes `VERSION.json`. Offline: no network access.

Index:
    sync: copy the files, print a sha256 for each, write VERSION.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor" / "bc-gov-design-system"
FILES = {
    "colors_and_type.css": "colors_and_type.css",
    "fonts/BCSans-Regular.woff2": "fonts/BCSans-Regular.woff2",
    "fonts/BCSans-Bold.woff2": "fonts/BCSans-Bold.woff2",
    "fonts/LICENSE": "fonts/LICENSE",
    "icons/bc-logo.png": "icons/bc-logo.png",
}


# Copy each pinned file and return {relative path: sha256}.
def sync(source: Path) -> dict[str, str]:
    """Copy `FILES` from `source` into the vendor folder and return their digests."""
    digests: dict[str, str] = {}
    for src_rel, dst_rel in FILES.items():
        src, dst = source / src_rel, VENDOR / dst_rel
        if not src.is_file():
            raise FileNotFoundError(f"missing design system file: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        digests[dst_rel] = hashlib.sha256(dst.read_bytes()).hexdigest()
    return digests


# Read the tokens and components versions out of the CSS header comment when present.
def _versions(css: str) -> dict[str, str]:
    """Return `{tokens, components}` parsed from the vendored CSS, or 'unknown'."""
    comps = re.search(r"(\d+\.\d+\.\d+)\s+components", css, re.I)
    tokens = re.search(r"(\d+\.\d+\.\d+)\s+tokens", css, re.I)
    return {"tokens": tokens.group(1) if tokens else "unknown", "components": comps.group(1) if comps else "unknown"}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--from", dest="source", required=True, type=Path, help="design system assets dir")
    parser.add_argument("--commit", default="unknown", help="upstream commit SHA to record")
    args = parser.parse_args(argv)
    digests = sync(args.source)
    css = (VENDOR / "colors_and_type.css").read_text(encoding="utf-8")
    meta = {"repo": "richfrem/bc-gov-design-system", "commit": args.commit, **_versions(css),
            "synced": dt.date.today().isoformat(), "sha256": digests}
    (VENDOR / "VERSION.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    for rel, digest in digests.items():
        print(f"{digest}  {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
