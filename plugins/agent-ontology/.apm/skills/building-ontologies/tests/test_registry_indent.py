"""Purpose: Check ingestion with existing block and inline source lists.

Key Input Dependencies: PyYAML and the source registry merge helper.
"""
import yaml

from ingest_claims import _append_registry_entry


def test_append_source_without_damaging_existing_records() -> None:
    """A new source preserves siblings, nested indentation and existing values."""
    for original in ("sources:\n  - id: first", "sources:\n- id: first\n", "sources: [{id: first}]"):
        for suffix in ("", "\nother: keep\n"):
            before = original + suffix
            expected = yaml.safe_load(before)
            expected["sources"].append({"id": "second"})
            assert yaml.safe_load(_append_registry_entry(before, {"id": "second"})) == expected
