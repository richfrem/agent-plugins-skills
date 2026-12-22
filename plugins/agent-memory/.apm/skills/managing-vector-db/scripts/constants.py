"""
Purpose:
    Constants and consumer-project discovery for managing-vector-db.

Key Input Dependencies:
    - Caller working directory and optional consumer-project environment override.
    - Python standard-library os and pathlib.
"""
import os
from pathlib import Path

SKILL_NAME = "managing-vector-db"
PROJECT_ROOT_ENV = "AGENT_MEMORY_PROJECT_ROOT"
PROJECT_MARKERS = (".git", ".agent", "apm.yml")
VECTOR_QUERY_ENV = "AGENT_MEMORY_VECTOR_QUERY"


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
LOCAL_PROVIDER = "fastembed"
LOCAL_FORMAT = "vector-records-v1"
LOCAL_SUFFIX = {SNAPSHOT: ".npz", RELATIONAL: ".sqlite"}
MODEL_PREFIXES = {
    MODEL_OPTIONS[ENGLISH][0]: ("", ""),
    MODEL_OPTIONS[MULTILINGUAL][0]: ("query: ", "passage: "),
    MODEL_OPTIONS[LONG][0]: ("search_query: ", "search_document: "),
}
LOCAL_BATCH = 64
MODEL_CACHE_ENV = "FASTEMBED_CACHE_PATH"
LEGACY_COMMANDS = {
    "ingest": "ingest.py", "query": "query.py",
    "audit": "audit_vector.py", "cleanup": "cleanup.py",
}
PROFILE_SCHEMA = 2
DEFAULT_LIMIT = 5
