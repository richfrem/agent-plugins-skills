#!/usr/bin/env python3
"""
Purpose:
    Create Microsoft Word (.docx) BAE/SME override templates, extract edited
    tables from .docx back into schema-validated domain-keyed `overrides.json`,
    and validate override records. Uses Python standard library only (zipfile +
    xml.etree.ElementTree) — zero third-party dependencies.

Key Input Dependencies:
    - constants.py and validate_ontology.py in this folder.

Usage:
    python3 overrides.py create-docx --out assets/override-template.docx --domain jag-cso-alz
    python3 overrides.py extract-docx --docx edited.docx --out overrides.json [--domain jag-cso-alz]
    python3 overrides.py validate --overrides overrides.json

Index:
    DOCX_HEADERS                       column order for the BAE Word table
    _xml_escape                        escape XML text safely
    _build_document_xml                build OOXML word/document.xml with table
    create_docx_template               write a valid .docx file editable in Word
    extract_docx_rows                  parse table rows from a .docx archive
    validate_overrides_doc             validate overrides.json against schema
    merge_domain_overrides             save extracted rows into domain-keyed JSON
    build_parser, main                 command line interface
"""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from constants import (
    EXAMPLE_ASSERTION_PREFIX,
    EXIT_ERRORS,
    EXIT_OK,
    OVERRIDE_STATUSES,
    SAMPLE_OVERRIDE_AUTHOR,
    SAMPLE_OVERRIDE_STATUS,
)
from validate_ontology import is_non_empty_str, is_valid_date, is_valid_id

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCX_HEADERS = (
    "Override ID",
    "Domain",
    "Target Concept ID",
    "Supersedes Assertion IDs (comma-separated)",
    "Authoritative BAE Statement",
    "Rationale",
    "Decided By",
    "Decided On (YYYY-MM-DD)",
    "Status (active|superseded|withdrawn)",
)

_CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)

_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    "</Relationships>"
)


# Escape text for inclusion inside OOXML <w:t> elements.
def _xml_escape(text: str) -> str:
    """Escape XML special characters."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# Construct a minimal, Word-compatible OOXML document.xml containing a styled table.
def _build_document_xml(domain: str, rows: list[tuple[str, ...]]) -> str:
    """Build `word/document.xml` with title, instructions, and override table."""
    def cell_xml(text: str, bold: bool = False) -> str:
        rpr = "<w:rPr><w:b/></w:rPr>" if bold else ""
        return (
            f"<w:tc><w:p><w:r>{rpr}<w:t xml:space=\"preserve\">{_xml_escape(text)}</w:t></w:r></w:p></w:tc>"
        )

    header_row = "<w:tr>" + "".join(cell_xml(h, bold=True) for h in DOCX_HEADERS) + "</w:tr>"
    data_rows = "".join(
        "<w:tr>" + "".join(cell_xml(c) for c in row) + "</w:tr>" for row in rows
    )
    intro = (
        f"BAE / SME Knowledge Overrides ({domain}) — "
        "Human-validated statements in this table take precedence over manuals, code parsers, and agent proposals. "
        "Edit or add rows below, then run `python3 scripts/overrides.py extract-docx`."
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}"><w:body>'
        f'<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>{_xml_escape(intro)}</w:t></w:r></w:p>'
        f"<w:tbl><w:tblPr><w:tblBorders>"
        '<w:top w:val="single" w:sz="4"/><w:left w:val="single" w:sz="4"/>'
        '<w:bottom w:val="single" w:sz="4"/><w:right w:val="single" w:sz="4"/>'
        '<w:insideH w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/>'
        f"</w:tblBorders></w:tblPr>{header_row}{data_rows}</w:tbl>"
        "</w:body></w:document>"
    )


# Generate a valid Word .docx override template on disk.
def create_docx_template(
    out_path: Path,
    domain: str = "example-domain",
    sample_rows: list[tuple[str, ...]] | None = None,
) -> Path:
    """Create a `.docx` file with the BAE override table."""
    rows = sample_rows or [
        (
            "OVR-001",
            domain,
            "resource:AzureBastion",
            "ASN-EXAMPLE-001",
            "In our TEST landing zone, Bastion Standard with jumpbox automation is mandatory for private endpoint access.",
            "Confirmed with platform architect; supersedes older manual reference.",
            SAMPLE_OVERRIDE_AUTHOR,
            "2026-12-06",
            SAMPLE_OVERRIDE_STATUS,
        )
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", _RELS_XML)
        zf.writestr("word/document.xml", _build_document_xml(domain, rows))
    return out_path


# Extract override records from the first OOXML table in a .docx file.
def extract_docx_rows(docx_path: Path, default_domain: str | None = None) -> list[dict[str, Any]]:
    """Parse table rows from `docx_path` into structured override dicts."""
    with zipfile.ZipFile(docx_path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    table = root.find(f".//{{{W_NS}}}tbl")
    if table is None:
        raise ValueError(f"no table found in {docx_path}")
    records: list[dict[str, Any]] = []
    for ridx, tr in enumerate(table.findall(f"{{{W_NS}}}tr")):
        cells = [
            "".join(t.text or "" for t in tc.findall(f".//{{{W_NS}}}t")).strip()
            for tc in tr.findall(f"{{{W_NS}}}tc")
        ]
        if ridx == 0 or not any(cells):
            continue
        while len(cells) < 9:
            cells.append("")
        sup_raw = [s.strip() for s in cells[3].split(",") if s.strip()]
        records.append({
            "id": cells[0],
            "domain": cells[1] or (default_domain or "default"),
            "target_id": cells[2],
            "supersedes_assertion_ids": sup_raw,
            "statement": cells[4],
            "rationale": cells[5],
            "authority_role": "human_override",
            "decided_by": cells[6],
            "decided_on": cells[7],
            "status": (cells[8] or "active").lower(),
        })
    return records


# Validate an overrides.json document and return a list of error dicts.
def validate_overrides_doc(doc: Any) -> list[dict[str, str]]:
    """Validate `overrides.json` schema, ids, dates, statuses and required fields."""
    errors: list[dict[str, str]] = []
    if not isinstance(doc, dict) or not isinstance(doc.get("overrides"), list):
        return [{"where": "overrides", "message": "overrides.json must contain an `overrides` list"}]
    seen: set[str] = set()
    for idx, raw in enumerate(doc["overrides"]):
        where = f"overrides[{idx}]"
        if not isinstance(raw, dict):
            errors.append({"where": where, "message": "override entry must be a mapping"})
            continue
        oid = raw.get("id")
        if not is_valid_id(oid):
            errors.append({"where": where, "message": "missing or invalid override `id`"})
            continue
        if oid in seen:
            errors.append({"where": f"{where} ({oid})", "message": "duplicate override id"})
            continue
        seen.add(oid)
        label = f"{where} ({oid})"
        for req in ("domain", "target_id", "statement", "rationale", "decided_by"):
            if not is_non_empty_str(raw.get(req)):
                errors.append({"where": label, "message": f"missing `{req}`"})
        if not is_valid_date(raw.get("decided_on")):
            errors.append({"where": label, "message": "`decided_on` must be YYYY-MM-DD"})
        if raw.get("status") not in OVERRIDE_STATUSES:
            errors.append({"where": label, "message": f"`status` must be in {sorted(OVERRIDE_STATUSES)}"})
        superseded = raw.get("supersedes_assertion_ids") or []
        if raw.get("status") == "active" and any(str(a).startswith(EXAMPLE_ASSERTION_PREFIX) for a in superseded):
            errors.append({"where": label, "message": "active override still names an example assertion id"})
    return errors


# Merge extracted overrides into a domain-keyed `overrides.json` file.
def merge_domain_overrides(
    out_json: Path,
    new_records: list[dict[str, Any]],
    domain_filter: str | None = None,
) -> dict[str, Any]:
    """Upsert `new_records` into `out_json` preserving overrides from other domains."""
    existing: list[dict[str, Any]] = []
    if out_json.exists():
        raw = json.loads(out_json.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("overrides"), list):
            existing = list(raw["overrides"])
    target_domains = {domain_filter} if domain_filter else {r["domain"] for r in new_records}
    preserved = [r for r in existing if r.get("domain") not in target_domains]
    by_id: dict[str, dict[str, Any]] = {r["id"]: r for r in preserved if isinstance(r.get("id"), str)}
    for rec in new_records:
        by_id[rec["id"]] = rec
    merged = {
        "schema_version": "1.0.0",
        "overrides": sorted(by_id.values(), key=lambda r: (str(r.get("domain", "")), str(r.get("id", "")))),
    }
    errors = validate_overrides_doc(merged)
    if errors:
        raise ValueError(f"override validation failed: {errors}")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return merged


# Build the command line parser.
def build_parser() -> argparse.ArgumentParser:
    """Return CLI parser with create-docx, extract-docx, and validate subcommands."""
    parser = argparse.ArgumentParser(description="Manage BAE/SME knowledge overrides (Word .docx <-> JSON).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create-docx", help="generate a Word .docx override template")
    p_create.add_argument("--out", required=True, help="output .docx path")
    p_create.add_argument("--domain", default="example-domain", help="domain identifier")

    p_ext = sub.add_parser("extract-docx", help="extract edited .docx table into overrides.json")
    p_ext.add_argument("--docx", required=True, help="input edited .docx path")
    p_ext.add_argument("--out", required=True, help="output overrides.json path")
    p_ext.add_argument("--domain", default=None, help="optional default/filter domain")

    p_val = sub.add_parser("validate", help="validate an overrides.json file")
    p_val.add_argument("--overrides", required=True, help="overrides.json path")
    return parser


# Command line entry point.
def main(argv: list[str] | None = None) -> int:
    """Execute override subcommand and emit JSON status."""
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "create-docx":
            path = create_docx_template(Path(args.out), domain=args.domain)
            print(json.dumps({"ok": True, "docx": str(path)}, indent=2))
            return EXIT_OK
        if args.cmd == "extract-docx":
            rows = extract_docx_rows(Path(args.docx), default_domain=args.domain)
            merged = merge_domain_overrides(Path(args.out), rows, domain_filter=args.domain)
            print(json.dumps({"ok": True, "count": len(merged["overrides"]), "out": args.out}, indent=2))
            return EXIT_OK
        doc = json.loads(Path(args.overrides).read_text(encoding="utf-8"))
        errors = validate_overrides_doc(doc)
        print(json.dumps({"ok": not errors, "errors": errors}, indent=2))
        return EXIT_ERRORS if errors else EXIT_OK
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_ERRORS


if __name__ == "__main__":
    sys.exit(main())
