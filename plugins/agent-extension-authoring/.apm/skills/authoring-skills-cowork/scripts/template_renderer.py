"""
Deterministic Template Renderer
===============================

Purpose:
    Render Jinja2-style templates (``{{ var }}`` and ``{% if var %}...{% endif %}``)
    using ``jinja2`` when installed, with a zero-dependency Python fallback so
    scaffolding works identically inside Cowork's offline Python 3.12 sandbox.

Key Input Dependencies:
    Template text files under ``assets/templates/``.

Key Functions:
    - render_template_text: Render a template string with a context mapping.
    - render_template_file: Read a template file and return rendered text.

Output:
    Rendered UTF-8 text string.
"""

import re
from pathlib import Path
from typing import Any, Mapping

_IF_BLOCK_RE = re.compile(r"\{%\s*if\s+([a-zA-Z0-9_]+)\s*%\}(.*?)\{%\s*endif\s*%\}", re.DOTALL)
_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def _render_fallback(template_text: str, context: Mapping[str, Any]) -> str:
    """Render simple Jinja-style conditionals and variables without jinja2.

    Args:
        template_text: Raw template string.
        context: Mapping of template variable names to values.

    Returns:
        Rendered string with placeholders substituted.
    """
    def replace_if(match: re.Match[str]) -> str:
        key = match.group(1)
        body = match.group(2)
        return body if bool(context.get(key)) else ""

    rendered = _IF_BLOCK_RE.sub(replace_if, template_text)

    def replace_var(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise KeyError(f"Missing template variable: {key}")
        return str(context[key])

    return _VAR_RE.sub(replace_var, rendered)


def render_template_text(template_text: str, context: Mapping[str, Any]) -> str:
    """Render a template string using jinja2 if available, else fallback.

    Args:
        template_text: Raw template string.
        context: Mapping of variable names to values.

    Returns:
        Rendered UTF-8 string.
    """
    try:
        from jinja2 import StrictUndefined, Template  # type: ignore

        tmpl = Template(template_text, undefined=StrictUndefined, keep_trailing_newline=True)
        return tmpl.render(**context)
    except ImportError:
        return _render_fallback(template_text, context)


def render_template_file(template_path: Path, context: Mapping[str, Any]) -> str:
    """Load a template file and render it with the given context.

    Args:
        template_path: Path to the template file.
        context: Mapping of variable names to values.

    Returns:
        Rendered UTF-8 string.
    """
    raw = template_path.read_text(encoding="utf-8")
    return render_template_text(raw, context)
