"""
Purpose:
    Constants and consumer-project discovery for managing-vector-db.

Key Input Dependencies:
    - Caller working directory and optional consumer-project environment override.
    - Python standard-library os and pathlib.
"""
import os
from pathlib import Path

PROJECT_ROOT_ENV = "AGENT_MEMORY_PROJECT_ROOT"
PROJECT_MARKERS = (".git", ".agent", "apm.yml", "vector_profiles.json")


def consumer_project_root() -> Path:
    """Resolve an explicit consumer root or the nearest caller workspace."""
    override = os.environ.get(PROJECT_ROOT_ENV)
    if override:
        return Path(override).expanduser().resolve()
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if any((candidate / marker).exists() for marker in PROJECT_MARKERS):
            return candidate
    return current


def profiles_path(root: Path) -> Path:
    """Return the settings file. New ones go beside the project's other files; an existing hidden one still works."""
    visible, default = root / VISIBLE_PROFILE_PATH, root / PROFILE_PATH
    if visible.exists() and default.exists():
        raise ValueError(f"Two settings files found. Keep one: {visible} or {default}")
    return default if default.exists() else visible


def model_cache() -> Path:
    """Return the model folder. FastEmbed's own default is the temp folder, which the system purges."""
    override = os.environ.get(MODEL_CACHE_ENV)
    return Path(override).expanduser() if override else Path.home() / ".cache" / "fastembed"


# Ordered workload choices. The first applicable storage constraint wins.
PROFILE_VERSION = 1
FLOAT32_BYTES = 4
MIB = 1024 ** 2
SNAPSHOT = "numpy-npz"
RELATIONAL = "sqlite"
COLLECTION = "chroma"
REVIEW = "review"
ENGLISH = "english"
MULTILINGUAL = "multilingual"
LONG = "long"
LEXICAL = "lexical"
PARAPHRASES = "paraphrases"
SQL = "sql"
MULTI = "multi-writer"
FILTERED = "filtered-ann"
ROWS = "row-updates"
EXACT = "exact"
BATCH = "batch"
SHORT = "short"
SINGLE = "single-writer"
LOCAL = "local-only"
SERVICE = "localhost-allowed"
INTERVIEW = {
    "language": (ENGLISH, MULTILINGUAL),
    "passage": (SHORT, LONG),
    "matching": (LEXICAL, PARAPHRASES),
    "updates": (BATCH, ROWS),
    "access": (SINGLE, MULTI),
    "search": (EXACT, SQL, FILTERED),
    "deployment": (LOCAL, SERVICE),
}
MODEL_OPTIONS = {
    ENGLISH: ("BAAI/bge-small-en-v1.5", 384),
    MULTILINGUAL: ("intfloat/multilingual-e5-large", 1024),
    LONG: ("nomic-ai/nomic-embed-text-v1.5", 768),
}
PROFILE_PATH = Path(".agent/learning/vector_profiles.json")
VISIBLE_PROFILE_PATH = Path("vector_profiles.json")
# Default places inside the project folder. Only the settings, manifest and decision belong in Git.
MANIFEST_NAME = "vector_manifest.json"
DECISION_NAME = "vector_decision.json"
QUESTIONS_NAME = "vector_questions.json"
INDEX_FOLDER = "search-index"
# The same name in every project, so nobody has to invent one.
FILES_PROFILE = "source-files"
PROFILE_SCHEMA = 3
DEFAULT_LIMIT = 5

# Input kinds, embedding libraries and store kinds, as written in a profile.
FILES = "files"
RECORDS = "records"
FASTEMBED = "fastembed"
SENTENCE_TRANSFORMERS = "sentence-transformers"
STORE_SUFFIX = {SNAPSHOT: ".npz", RELATIONAL: ".sqlite"}

# Pinned model files: (Hugging Face repository, commit). Neither library runs code from a repository.
MODEL_PINS = {
    (FASTEMBED, MODEL_OPTIONS[ENGLISH][0]): (
        "Qdrant/bge-small-en-v1.5-onnx-Q", "aa8f8b060edb00e03bfdd08813a2949946c8ba55"),
    (FASTEMBED, MODEL_OPTIONS[MULTILINGUAL][0]): (
        "Qdrant/multilingual-e5-large-onnx", "ac6781cd1cf88b8306a536d7c9d18a5bd57cc14b"),
    (FASTEMBED, MODEL_OPTIONS[LONG][0]): (
        MODEL_OPTIONS[LONG][0], "e9b6763023c676ca8431644204f50c2b100d9aab"),
    (SENTENCE_TRANSFORMERS, MODEL_OPTIONS[ENGLISH][0]): (
        MODEL_OPTIONS[ENGLISH][0], "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"),
    (SENTENCE_TRANSFORMERS, MODEL_OPTIONS[MULTILINGUAL][0]): (
        MODEL_OPTIONS[MULTILINGUAL][0], "3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3"),
    (SENTENCE_TRANSFORMERS, MODEL_OPTIONS[LONG][0]): (
        MODEL_OPTIONS[LONG][0], "e9b6763023c676ca8431644204f50c2b100d9aab"),
}
# Text each model expects before a query and before a document.
MODEL_PREFIXES = {
    MODEL_OPTIONS[ENGLISH][0]: ("", ""),
    MODEL_OPTIONS[MULTILINGUAL][0]: ("query: ", "passage: "),
    MODEL_OPTIONS[LONG][0]: ("search_query: ", "search_document: "),
}
EMBED_BATCH = 64
# These may change where or how fast work happens, never what an index is.
MODEL_CACHE_ENV = "FASTEMBED_CACHE_PATH"
DEVICE_ENV = "VECTOR_DEVICE"
