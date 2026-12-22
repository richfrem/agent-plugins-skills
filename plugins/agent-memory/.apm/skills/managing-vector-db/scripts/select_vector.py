"""Purpose: Preview a workload decision or save a new, separate selection record.

Uses only argparse, json, pathlib and this skill's constants. No model imports,
network, ingestion, runtime profile edits or implicit backend migrations.

Key Input Dependencies: Python standard library and constants.
"""
import argparse
import json
from pathlib import Path

from constants import (
    COLLECTION, FASTEMBED, FILES, FILTERED, FLOAT32_BYTES, INTERVIEW, LEXICAL,
    LOCAL, LONG, MIB, MODEL_OPTIONS, MULTI, MULTILINGUAL, PROFILE_VERSION,
    RECORDS, RELATIONAL, REVIEW, ROWS, SENTENCE_TRANSFORMERS, SNAPSHOT, SQL,
)


def positive(value: str) -> int:
    """Reject invalid sizes rather than guessing the available memory."""
    size = int(value)
    if size < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return size


def storage(args: argparse.Namespace, fits: bool) -> tuple[str, str]:
    """Choose a candidate only when all required capabilities can coexist."""
    if args.access == MULTI:
        if args.deployment == LOCAL or args.search != FILTERED:
            return REVIEW, "Concurrent writers require a compatible service or serialized writes."
        return COLLECTION, "A localhost collection service can coordinate writers."
    if args.search == FILTERED:
        return COLLECTION, "Test filtered approximate retrieval against exact neighbors."
    causes = [text for true, text in (
        (args.search == SQL, "the search answer was 'sql'"), (args.updates == ROWS, "the updates answer was 'row-updates'"),
        (not fits, "the vectors do not fit the memory budget")) if true]
    if causes:
        return RELATIONAL, f"Because {' and '.join(causes)}. Check that this is right; otherwise NPZ is simpler."
    return SNAPSHOT, "One writer can replace a snapshot and the exact matrix fits its budget."


def recommend(args: argparse.Namespace) -> dict:
    """Separate model suitability from storage and estimate raw matrix size."""
    inputs = {key: getattr(args, key) for key in INTERVIEW}
    inputs.update(records=args.records, matrix_mib=args.matrix_mib)
    # The input and the embedding library are free choices: every combination works with every store.
    result = dict(version=PROFILE_VERSION, inputs=inputs, input=getattr(args, "input", RECORDS),
                  provider=getattr(args, "provider", FASTEMBED), model=None, backend=None)
    if args.matching == LEXICAL:
        return dict(result, reason="Exact terms suffice. Keep lexical retrieval.")
    if args.language == MULTILINGUAL and args.passage == LONG:
        return dict(result, backend=REVIEW, reason="Test shorter chunks or qualify a long multilingual model.")
    key = LONG if args.passage == LONG else args.language
    model, dimensions = MODEL_OPTIONS[key]
    size = args.records * dimensions * FLOAT32_BYTES
    backend, reason = storage(args, size <= args.matrix_mib * MIB)
    return dict(result, backend=backend, model=model, dimensions=dimensions,
                matrix_bytes=size, reason=reason,
                next_step="Show the user this recommendation, the answers behind it and the other stores. Build only after they choose")


def main() -> None:
    """Print JSON by default. Explicit saves never replace existing files."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name, choices in INTERVIEW.items():
        parser.add_argument("--" + name, choices=choices, required=True)
    parser.add_argument("--records", type=positive, required=True)
    parser.add_argument("--matrix-mib", type=positive, required=True)
    parser.add_argument("--input", choices=(FILES, RECORDS), required=True,
                        help="Project files chosen by a manifest, or prepared JSONL records")
    parser.add_argument("--provider", choices=(FASTEMBED, SENTENCE_TRANSFORMERS), default=FASTEMBED,
                        help="Embedding library. sentence-transformers adds PyTorch and can use a GPU")
    parser.add_argument("--save", type=Path, help="New decision file in an existing local directory")
    args = parser.parse_args()
    report = json.dumps(recommend(args), indent=2, sort_keys=True)
    if args.save:
        try:
            with args.save.open("x", encoding="utf-8") as stream:
                stream.write(report + "\n")
        except OSError as exc:
            parser.error(str(exc))
    print(report)


if __name__ == "__main__":
    main()
