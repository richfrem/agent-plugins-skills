"""
Purpose:
    Safe YAML loader that rejects duplicate mapping keys instead of silently
    overwriting earlier entries, preserving exact line and column diagnostics.

Key Input Dependencies:
    - PyYAML (`requirements.txt`).

Usage:
    from yaml_loader import DuplicateKeyError, load_yaml_file, load_yaml_text
    doc = load_yaml_file(Path("ontology.yaml"))

Index:
    DuplicateKeyError                  raised on repeated YAML mapping keys
    UniqueKeySafeLoader                SafeLoader subclass rejecting duplicates
    load_yaml_text                     parse YAML text with duplicate-key checks
    load_yaml_file                     read and parse a UTF-8 YAML file
"""

from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


# Raised when a YAML mapping declares the same key more than once.
class DuplicateKeyError(Exception):
    """Error carrying the duplicate key name and 1-based line/column."""

    def __init__(self, key: Any, line: int, column: int) -> None:
        """Initialize with the offending key and source position."""
        self.key = key
        self.line = line
        self.column = column
        super().__init__(
            f"duplicate YAML key {key!r} at line {line}, column {column}"
        )


if yaml is not None:
    # SafeLoader subclass that fails on duplicate keys in any YAML mapping.
    class UniqueKeySafeLoader(yaml.SafeLoader):
        """YAML SafeLoader that raises DuplicateKeyError on duplicate keys."""

        # Override mapping construction to verify key uniqueness.
        def construct_mapping(
            self, node: yaml.MappingNode, deep: bool = False
        ) -> dict[Any, Any]:
            """Construct a mapping while rejecting duplicate keys."""
            mapping: dict[Any, Any] = {}
            for key_node, value_node in node.value:
                key = self.construct_object(key_node, deep=deep)
                if isinstance(key_node, yaml.ScalarNode) and key_node.value == "on" and key is True:
                    key = "on"
                try:
                    exists = key in mapping
                except TypeError as exc:
                    mark = key_node.start_mark
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"found unhashable key ({exc})",
                        mark,
                    ) from exc
                if exists:
                    mark = key_node.start_mark
                    raise DuplicateKeyError(key, mark.line + 1, mark.column + 1)
                mapping[key] = self.construct_object(value_node, deep=deep)
            return mapping
else:  # pragma: no cover
    UniqueKeySafeLoader = None


# Parse YAML text using UniqueKeySafeLoader.
def load_yaml_text(text: str) -> Any:
    """Parse YAML text while rejecting duplicate mapping keys."""
    if yaml is None:
        raise ImportError("PyYAML is required: pip install -r requirements.txt")
    return yaml.load(text, Loader=UniqueKeySafeLoader)


# Read a UTF-8 file and parse it with duplicate-key protection.
def load_yaml_file(path: Path) -> Any:
    """Read `path` as UTF-8 and parse YAML with duplicate-key checks."""
    return load_yaml_text(path.read_text(encoding="utf-8"))
