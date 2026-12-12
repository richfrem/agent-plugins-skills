"""Shared helpers for the Copilot Studio agent factory.

Pure standard library + PyYAML + Jinja2 (both present in Cowork and most Python installs).
"""
from __future__ import annotations

import hashlib
import json
import re
import string
from pathlib import Path

import yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = SKILL_DIR / "assets" / "schema" / "bot.schema.yaml-authoring.json"
JINJA_DIR = SKILL_DIR / "assets" / "templates" / "jinja"

# --------------------------------------------------------------------------------------
# Naming
# --------------------------------------------------------------------------------------

def pascal(name: str) -> str:
    """'Filing deadlines (civil)' -> 'FilingDeadlinesCivil'."""
    parts = re.findall(r"[A-Za-z0-9]+", name or "")
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Unnamed"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-") or "agent"


def default_schema_name(prefix: str, display_name: str) -> str:
    """Mirrors `pac copilot init` derivation: {publisher-prefix}_{sanitized-name}."""
    return f"{prefix}_{re.sub(r'[^A-Za-z0-9]', '', display_name)}"


# --------------------------------------------------------------------------------------
# Stable unique node ids  (<nodeType>_<6 chars>)
# --------------------------------------------------------------------------------------

_ALPHABET = string.ascii_letters + string.digits


class IdFactory:
    """Deterministic ids: rebuilding the same design gives the same ids (clean diffs),
    while every id in a file stays unique."""

    def __init__(self, seed: str):
        self.seed = seed
        self.used: set[str] = set()
        self.counter = 0

    def new(self, node_type: str) -> str:
        while True:
            self.counter += 1
            h = hashlib.sha256(f"{self.seed}|{node_type}|{self.counter}".encode()).digest()
            suffix = "".join(_ALPHABET[b % len(_ALPHABET)] for b in h[:6])
            nid = f"{node_type}_{suffix}"
            if nid not in self.used:
                self.used.add(nid)
                return nid

    def reserve(self, nid: str):
        self.used.add(nid)


# --------------------------------------------------------------------------------------
# YAML output in Copilot Studio style (indented lists, literal blocks for multi-line)
# --------------------------------------------------------------------------------------

class _Dumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):  # indent "- item" under parent key
        return super().increase_indent(flow, False)


def _str_rep(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_rep)


def dump_yaml(obj) -> str:
    return yaml.dump(obj, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=False)


def load_yaml(path_or_text):
    if isinstance(path_or_text, Path) or (isinstance(path_or_text, str) and "\n" not in path_or_text and Path(path_or_text).exists()):
        return yaml.safe_load(Path(path_or_text).read_text(encoding="utf-8"))
    return yaml.safe_load(path_or_text)


def yaml_scalar(value) -> str:
    """Jinja filter: render any value as a safe inline YAML scalar."""
    if value is None:
        return "null"
    if isinstance(value, str) and "\n" in value:
        raise ValueError("use the |indent block form for multi-line text")
    out = yaml.safe_dump(value, default_flow_style=True, allow_unicode=True, width=10000).strip()
    if out.endswith("\n..."):
        out = out[:-4].strip()
    if out.endswith("..."):
        out = out[:-3].strip()
    return out


def jinja_env():
    from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

    # Templates render YAML/Markdown, never HTML: HTML-escaping would corrupt them. Escaping stays
    # on for any .html/.xml template added later. Values are made YAML-safe by the `y` filter.
    env = Environment(loader=FileSystemLoader(str(JINJA_DIR)), undefined=StrictUndefined,
                      autoescape=select_autoescape(enabled_extensions=("html", "htm", "xml"), default=False),
                      keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True)
    env.filters["y"] = yaml_scalar
    env.filters["pascal"] = pascal
    return env


# --------------------------------------------------------------------------------------
# Schema access
# --------------------------------------------------------------------------------------

_schema_cache = None


def schema():
    global _schema_cache
    if _schema_cache is None:
        _schema_cache = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return _schema_cache


def all_kinds() -> set[str]:
    kinds = set()
    for d in schema()["definitions"].values():
        k = (d.get("properties") or {}).get("kind", {})
        if "const" in k:
            kinds.add(k["const"])
    return kinds


# Power Fx functions Copilot Studio supports (Microsoft skills-for-copilot-studio int-reference)
POWERFX_FUNCTIONS = set("""
Abs Acos Acot Asin Atan Atan2 Cos Cot Degrees Exp Int Ln Log Mod Pi Power Radians Rand RandBetween Round RoundDown
RoundUp Sin Sqrt Sum Tan Trunc Char Concat Concatenate EncodeHTML EncodeUrl EndsWith Find Left Len Lower Match
MatchAll Mid PlainText Proper Replace Right Search Split StartsWith Substitute Text Trim TrimEnds UniChar Upper Value
Date DateAdd DateDiff DateTime DateTimeValue DateValue Day EDate EOMonth Hour IsToday Minute Month Now Second Time
TimeValue TimeZoneOffset Today Weekday WeekNum Year And Coalesce If IfError IsBlank IsBlankOrError IsEmpty IsError
IsMatch IsNumeric IsType Not Or Switch AddColumns Column ColumnNames Count CountA CountIf CountRows Distinct
DropColumns Filter First FirstN ForAll Index Last LastN LookUp Patch Refresh RenameColumns Sequence ShowColumns
Shuffle Sort SortByColumns Summarize Table Average Max Min StdevP VarP AsType Boolean Dec2Hex Decimal Float GUID
Hex2Dec JSON ParseJSON Blank ColorFade ColorValue Error Language OptionSetInfo RGBA Trace With
""".split())

ENTITY_BY_TYPE = {
    "text": "StringPrebuiltEntity",
    "string": "StringPrebuiltEntity",
    "number": "NumberPrebuiltEntity",
    "boolean": "BooleanPrebuiltEntity",
    "yesno": "BooleanPrebuiltEntity",
    "date": "DateTimePrebuiltEntity",
    "datetime": "DateTimePrebuiltEntity",
    "email": "EMailPrebuiltEntity",
    "phone": "PhoneNumberPrebuiltEntity",
    "money": "MoneyPrebuiltEntity",
    "age": "AgePrebuiltEntity",
    "url": "URLPrebuiltEntity",
}

SYSTEM_TRIGGERS = {
    "start": "OnConversationStart",
    "fallback": "OnUnknownIntent",
    "escalate": "OnEscalate",
    "error": "OnError",
    "signin": "OnSignIn",
}
TRIGGERS = dict(SYSTEM_TRIGGERS, intent="OnRecognizedIntent", redirect="OnRedirect")
