"""Purpose: Check phrase priority without turning semantic leads into evidence.

Key Input Dependencies: claim_search and a synthetic in-memory collection.
"""
from claim_search import quoted_matches


def test_phrase_boundaries() -> None:
    """Quote matches preserve order, stop words and field boundaries."""
    fields = {"one": ["Terms OF  use"], "two": ["terms", "of use"], "three": ["terms of users"]}
    assert quoted_matches('Where are “terms of use” defined?', fields) == {"one"}
    assert not quoted_matches('"terms use"', fields)
    assert not quoted_matches("terms of use", fields)
