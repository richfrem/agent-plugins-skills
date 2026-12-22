"""Purpose: Check phrase priority without turning semantic leads into evidence.

Key Input Dependencies: claim_search and a synthetic in-memory collection.
"""
from claim_search import _rank, quoted_matches


def test_phrase_boundaries() -> None:
    """Quote matches preserve order, stop words and field boundaries."""
    fields = {"one": ["Terms OF  use"], "two": ["terms", "of use"], "three": ["terms of users"]}
    assert quoted_matches('Where are “terms of use” defined?', fields) == {"one"}
    assert not quoted_matches('"terms use"', fields)
    assert not quoted_matches("terms of use", fields)


def test_punctuation_inside_the_quotes_is_ignored() -> None:
    """Sentence punctuation beside a quote mark is not part of the phrase."""
    fields = {"one": ["The closure policy applies"], "two": ["closure"]}
    for query in ('"closure policy."', '"closure policy," please', "“closure policy?”", '"(closure policy)"'):
        assert quoted_matches(query, fields) == {"one"}
    assert not quoted_matches('What does "..." mean?', fields)
    assert quoted_matches('"use C++."', {"cpp": ["We use C++ here"], "c": ["We use C here"]}) == {"cpp"}


def test_exact_id_is_found_beside_punctuation() -> None:
    """An ID stays first when it is quoted, bracketed or ends a question."""
    corpus = {"claims": {"ASN-1": {}, "ASN-10": {}}, "terms": {"ASN-1": ["x"], "ASN-10": ["closure"]}, "fields": {}}
    for query in ("closure ASN-1?", "closure (asn-1)", 'closure "ASN-1".', "closure ASN-1"):
        ranked, _detail, _strategy, _reason = _rank(query, corpus, "lexical", None)
        assert [row[0] for row in ranked] == ["ASN-1", "ASN-10"]
