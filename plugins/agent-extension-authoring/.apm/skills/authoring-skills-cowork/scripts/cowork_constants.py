"""
Cowork Authoring Constants
==========================

Purpose:
    Centralize Cowork limits, M365 manifest constraints, allowed companion file
    extensions, icon dimensions, and path-hygiene patterns.

Key Input Dependencies:
    None.

Key Functions:
    None.

Output:
    Imported constants used by scaffold, audit, and package scripts.
"""

from typing import Dict, FrozenSet, Tuple

# --- Per-skill Cowork upload & package limits ---
MAX_COMPANION_FILES = 20
MAX_COMPANION_FILE_BYTES = 5 * 1024 * 1024
MAX_COMPANION_TOTAL_BYTES = 10 * 1024 * 1024
SKILL_LEAN_LINES = 60
SKILL_STRICT_MAX_LINES = 100
SKILL_NAME_MAX = 64
SKILL_DESCRIPTION_MAX = 1024
SKILL_NAME_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"

# --- Source-only and ignored paths ---
NON_PACKAGE_DIRS: FrozenSet[str] = frozenset(("evals", "tests"))
IGNORED_DIRS: FrozenSet[str] = frozenset(("__pycache__",))
IGNORED_SUFFIXES: FrozenSet[str] = frozenset((".pyc",))

# --- Security & portability hygiene ---
SENSITIVE_NAMES: FrozenSet[str] = frozenset(("credentials.json", "secrets.json"))
SENSITIVE_SUFFIXES: FrozenSet[str] = frozenset((".env", ".key", ".pem", ".p12", ".pfx", ".token"))
FORBIDDEN_LOCAL_PATH_PREFIXES: Tuple[str, ...] = ("/Users/", "/home/", "C:\\Users\\", "C:/Users/")

# --- Cowork / M365 Copilot supported companion extensions ---
SUPPORTED_EXTENSIONS: FrozenSet[str] = frozenset((
    ".js", ".jsx", ".tsx", ".py", ".java", ".cs", ".cpp", ".c", ".h", ".php",
    ".dart", ".css", ".lua", ".rs", ".pl", ".sql", ".bash", ".sh",
    ".json", ".xml", ".yaml", ".yml", ".ini", ".config", ".utf8",
    ".docx", ".doc", ".docm", ".pdf", ".txt", ".rtf", ".md", ".html", ".htm",
    ".pptx", ".ppt", ".ppsm", ".xlsx", ".xls", ".xlsm", ".csv", ".tsv",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".log", ".loop", ".fluid",
))

# --- M365 plugin manifest rules ---
MANIFEST_FILE_NAME = "manifest.json"
SKILL_FILE_NAME = "SKILL.md"
SKILLS_DIR_NAME = "skills"
COLOR_ICON_NAME = "color.png"
OUTLINE_ICON_NAME = "outline.png"
ICON_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    COLOR_ICON_NAME: (192, 192),
    OUTLINE_ICON_NAME: (32, 32),
}
GUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
SEMVER_PATTERN = r"^\d+\.\d+\.\d+$"
HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
DEFAULT_ACCENT_COLOR = "#2B579A"
DEFAULT_APP_VERSION = "1.0.0"
APP_ID_NAMESPACE = "https://learn.microsoft.com/copilot/cowork/app-id"

NAME_SHORT_MAX = 30
NAME_FULL_MAX = 100
DESC_SHORT_MAX = 80
DESC_FULL_MAX = 4000
DEVELOPER_NAME_MAX = 32

# --- PNG binary header constants ---
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IHDR_TYPE = b"IHDR"
PNG_MIN_HEADER_LEN = 24
