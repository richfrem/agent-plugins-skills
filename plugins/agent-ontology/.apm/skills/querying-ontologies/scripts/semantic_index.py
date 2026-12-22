"""
semantic_index.py
=================

Purpose:
    Build and read two local vector indexes for a knowledge area:
    claims.npz (evidence) and questions.npz (saved questions). They are kept
    apart because saved answers are not evidence. Optional: keyword matching
    works without them. Embedding runs on this machine; no text is sent anywhere.

Key Input Dependencies:
    requirements-semantic.txt (fastembed, numpy). Imported only when used.

Usage:
    python3 semantic_index.py --manifest <area>/ontology-area.yaml [--index-dir DIR] [--download-model]

Script/Function Index:
    IndexUnavailable    reason the index cannot be used
    index_path          where an area's index lives
    corpus_digest       hash of the exact text that was embedded
    embed               turn text into unit vectors with the local model
    _reusable_vectors   vectors already stored for unchanged passages
    _keep_out_of_git    ignore the index without touching existing ignore rules
    build_index         embed new or changed passages and write one file atomically
    score_claims        best cosine score per claim for a query
    score_texts         the same for a small set, embedding anything missing in memory
    main                build command
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

MODEL_NAME = "BAAI/bge-small-en-v1.5"
INDEX_FORMAT = 2
SEARCH_DIR = "search-index"
INDEX_FILE = "claims.npz"
QUESTIONS_FILE = "questions.npz"
MODEL_CACHE = Path(os.environ.get("ONTOLOGY_MODEL_CACHE", Path.home() / ".cache" / "ontology-search"))


class IndexUnavailable(Exception):
    """The vector index or its model cannot be used; the message says why."""


# Keep local search files in one ignored folder, apart from the ontology and its report.
def index_path(area_dir: Path, index_dir: Path | None = None, name: str = INDEX_FILE) -> Path:
    """Return the index file path for an area."""
    return (index_dir or area_dir / SEARCH_DIR) / name


# A text, visibility or model-name change gives a different digest.
def corpus_digest(passages: dict[str, list[str]], ceiling: str) -> str:
    """Return a SHA-256 over claim IDs, their passages, the ceiling and the model name."""
    payload = json.dumps([INDEX_FORMAT, MODEL_NAME, ceiling, sorted(passages.items())], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# Load the model from the local cache; download only on explicit request.
def _load_model(download: bool = False) -> Any:
    """Return a fastembed model or raise IndexUnavailable."""
    try:
        from fastembed import TextEmbedding
    except ImportError as exc:
        raise IndexUnavailable("optional packages from requirements-semantic.txt are not installed") from exc
    try:
        return TextEmbedding(MODEL_NAME, cache_dir=str(MODEL_CACHE), local_files_only=not download)
    except Exception as exc:
        raise IndexUnavailable("the embedding model is not available locally; build with --download-model") from exc


# Hash the weights so vectors from two different model files are never compared.
def _model_sha256() -> str:
    """Return a hash over every cached ONNX file."""
    files = sorted(MODEL_CACHE.rglob("*.onnx"))
    if not files:
        raise IndexUnavailable("the embedding model is not available locally; build with --download-model")
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.read_bytes())
    return digest.hexdigest()


def embed(model: Any, texts: list[str], is_query: bool = False) -> Any:
    """Return an array of unit vectors, one row per text."""
    import numpy as np

    rows = np.asarray(list(model.query_embed(texts) if is_query else model.embed(texts)), dtype=np.float32)
    return rows / np.clip(np.linalg.norm(rows, axis=1, keepdims=True), 1e-12, None)


# Key by passage text: a claim whose wording and evidence are unchanged keeps its vector.
def _reusable_vectors(target: Path, model_sha: str) -> dict[str, Any]:
    """Return `{passage_hash: vector}` from the current index if the same model built it."""
    import numpy as np

    try:
        with np.load(target, allow_pickle=False) as data:
            meta = json.loads(str(data["meta"]))
            if (meta.get("format"), meta.get("model"), meta.get("model_sha256")) != (INDEX_FORMAT, MODEL_NAME, model_sha):
                return {}
            return dict(zip(data["hashes"].tolist(), data["vectors"]))
    except Exception:  # no index yet, or an unreadable one: embed everything
        return {}


def _keep_out_of_git(folder: Path, name: str) -> None:
    """Add an ignore rule for the index, preserving any existing `.gitignore`."""
    ignore = folder / ".gitignore"
    current = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    if not {"*", name} & {line.strip() for line in current.splitlines()}:
        gap = "\n" if current and not current.endswith("\n") else ""
        ignore.write_text(f"{current}{gap}{name}\n" if current else "*\n", encoding="utf-8")


# Write to a temporary file first so an interrupted build leaves the old index intact.
def build_index(passages: dict[str, list[str]], ceiling: str, target: Path, download: bool = False) -> dict[str, Any]:
    """Embed new or changed passages, reuse the rest, and replace the index at `target`."""
    model = _load_model(download)
    import numpy as np

    model_sha = _model_sha256()
    owners = [aid for aid in sorted(passages) for _ in passages[aid]]
    texts = [text for aid in sorted(passages) for text in passages[aid]]
    hashes = [hashlib.sha256(text.encode("utf-8")).hexdigest() for text in texts]
    known = _reusable_vectors(target, model_sha)
    todo = {key: text for key, text in zip(hashes, texts) if key not in known}
    if todo:
        known.update(zip(todo, embed(model, list(todo.values()))))
    vectors = np.array([known[key] for key in hashes], dtype=np.float32)
    if len(vectors) != len(owners) or not np.isfinite(vectors).all():
        raise IndexUnavailable("the model returned missing or invalid vectors")
    meta = {"format": INDEX_FORMAT, "model": MODEL_NAME, "model_sha256": model_sha,
            "digest": corpus_digest(passages, ceiling), "claims": len(passages), "vectors": len(owners), "embedded": len(todo)}
    target.parent.mkdir(parents=True, exist_ok=True)
    _keep_out_of_git(target.parent, target.name)
    handle, tmp = tempfile.mkstemp(dir=target.parent, suffix=".npz")
    os.close(handle)
    try:
        np.savez(tmp, vectors=vectors, owners=np.array(owners), hashes=np.array(hashes), meta=np.array(json.dumps(meta)))
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return meta


# Refuse an index that does not match today's visible claims before scoring anything.
def score_claims(query: str, passages: dict[str, list[str]], ceiling: str, target: Path) -> dict[str, float]:
    """Return `{claim_id: best cosine}` for every claim."""
    if not target.exists():
        raise IndexUnavailable("no vector index has been built for this area")
    try:
        import numpy as np
    except ImportError as exc:
        raise IndexUnavailable("optional packages from requirements-semantic.txt are not installed") from exc
    try:
        with np.load(target, allow_pickle=False) as data:
            meta, owners, vectors = json.loads(str(data["meta"])), data["owners"], data["vectors"]
    except Exception as exc:
        raise IndexUnavailable("the vector index is unreadable; build it again") from exc
    if meta.get("digest") != corpus_digest(passages, ceiling) or len(owners) != len(vectors):
        raise IndexUnavailable("the vector index does not match the current claims; build it again")
    model = _load_model()
    if meta.get("model_sha256") != _model_sha256():
        raise IndexUnavailable("the vector index was built with different model files; build it again")
    best: dict[str, float] = {}
    for aid, score in zip(owners.tolist(), (vectors @ embed(model, [query], is_query=True)[0]).tolist()):
        best[aid] = max(score, best.get(aid, -1.0))
    return best


# Saved questions are few, so a missing or outdated index costs little: embed the gap in memory.
def score_texts(query: str, passages: dict[str, list[str]], target: Path) -> dict[str, float]:
    """Return `{id: best cosine}`; reads `target` for known vectors and writes nothing."""
    model = _load_model()
    known = _reusable_vectors(target, _model_sha256())
    keys = {text: hashlib.sha256(text.encode("utf-8")).hexdigest() for texts in passages.values() for text in texts}
    todo = [text for text, key in keys.items() if key not in known]
    if todo:
        known.update(zip((keys[t] for t in todo), embed(model, todo)))
    asked = embed(model, [query], is_query=False)[0]
    return {aid: max(float(known[keys[t]] @ asked) for t in texts) for aid, texts in passages.items() if texts}


def main(argv: list[str] | None = None) -> int:
    """Build both indexes for one area."""
    from claim_search import load_corpus
    from saved_answers import refresh_questions

    parser = argparse.ArgumentParser(description="Build the optional local vector indexes for claims and saved questions.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--index-dir", type=Path, help="Default: <area>/search-index")
    parser.add_argument("--download-model", action="store_true", help="Allow the public model to be downloaded once")
    args = parser.parse_args(argv)
    corpus, err = load_corpus(manifest=args.manifest)
    if err is not None or corpus is None:
        print(f"ERROR ({(err or {}).get('status')}): {(err or {}).get('message')}", file=sys.stderr)
        return 1
    target = index_path(corpus["manifest"].parent, args.index_dir)
    try:
        meta = build_index(corpus["passages"], corpus["ceiling"], target, args.download_model)
    except IndexUnavailable as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Indexed {meta['claims']} claims ({meta['vectors']} vectors, {meta['embedded']} newly embedded) in {target}")
    try:
        questions = refresh_questions(corpus, args.index_dir)
    except (OSError, ValueError) as exc:
        questions = f"not refreshed: {exc}"
    print(f"Saved questions: {questions}")
    if not questions.startswith("refreshed"):
        print(f"ERROR: saved questions {questions}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
