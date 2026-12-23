#!/usr/bin/env python3
"""Pin the inputs to an independent claim review and check whether it can be reused."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

VERDICTS = {
    "supported", "contradicted", "unsupported", "overreach",
    "wrong_node", "wrong_relationship", "wrong_role",
}


def read_json(path: Path) -> dict:
    """Read a JSON object."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return data


def fingerprint(repo_root: Path, extraction: Path, data: dict) -> dict[str, str]:
    """Bind the whole source context, extraction and review rubric."""
    root = repo_root.resolve()
    source = (root / data["path"]).resolve()
    source.relative_to(root)
    references = Path(__file__).resolve().parents[1] / "references"
    return {
        "path": source.relative_to(root).as_posix(),
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "extraction_sha256": sha256(extraction.read_bytes()).hexdigest(),
        "rubric_sha256": sha256(
            (references / "claim-review-prompt.md").read_bytes()
            + b"\0" + (references / "relationship-labels.md").read_bytes()
        ).hexdigest(),
    }


def review_digest(review: Path, extraction: dict, source_text: str) -> str:
    """Check verdict coverage and verbatim quotes, then bind the review bytes."""
    raw = review.read_bytes()
    data = json.loads(raw)
    findings = data["findings"]
    if data["path"] != extraction["path"] or len(findings) != len(extraction["claims"]):
        raise ValueError("review does not cover the extraction")
    for index, finding in enumerate(findings):
        if finding["claim_index"] != index or finding["verdict"] not in VERDICTS:
            raise ValueError(f"invalid review finding at index {index}")
        quote = finding.get("source_quote", "")
        if not isinstance(quote, str) or (quote and quote not in source_text):
            raise ValueError(f"source_quote is not verbatim at claim index {index}")
    return sha256(raw).hexdigest()


def write_json(path: Path, data: dict) -> None:
    """Write local review metadata beside its companion artifacts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    """Pin before dispatch, record after review, or check for reuse."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("pin", "record", "status"))
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--extraction", required=True, type=Path)
    parser.add_argument("--review", required=True, type=Path)
    args = parser.parse_args()
    pin_path = args.review.with_suffix(".pin.json")
    receipt_path = args.review.with_suffix(".receipt.json")
    try:
        extraction = read_json(args.extraction)
        inputs = fingerprint(args.repo_root, args.extraction, extraction)
        if args.action == "pin":
            if args.review.exists() or receipt_path.exists():
                raise ValueError("archive the previous review and receipt before pinning a new one")
            write_json(pin_path, inputs)
            return 0
        if args.action == "record" and read_json(pin_path) != inputs:
            raise ValueError("review inputs changed since dispatch")
        source_text = (args.repo_root / inputs["path"]).read_bytes().decode("utf-8")
        digest = review_digest(args.review, extraction, source_text)
        if args.action == "record" and not receipt_path.exists():
            write_json(receipt_path, {
                "inputs": inputs,
                "review_sha256": digest,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            })
        receipt = read_json(receipt_path)
        if receipt.get("inputs") != inputs or receipt.get("review_sha256") != digest:
            raise ValueError("review or its inputs changed")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(json.dumps({"reusable": False, "reason": str(error)}))
        return 1
    print(json.dumps({"reusable": True, "recorded_at": receipt["recorded_at"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
