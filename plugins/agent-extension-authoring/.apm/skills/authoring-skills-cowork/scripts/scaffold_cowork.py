"""
Cowork Skill & Plugin Scaffolder
================================

Purpose:
    Deterministically scaffold a Cowork-compliant skill folder or an
    ``appPackage/`` Cowork plugin (with ``manifest.json``, 192x192 ``color.png``,
    32x32 ``outline.png``, and initial skill) from templates.

Key Input Dependencies:
    - ``cowork_constants.py`` and ``template_renderer.py`` in ``scripts/``.
    - Template files in ``../assets/templates/``.

Key Functions:
    - create_png_bytes: Generate a minimal valid RGBA PNG icon without Pillow.
    - scaffold_skill: Create a standalone Cowork skill directory.
    - scaffold_plugin: Create an ``appPackage/`` directory with manifest, icons, and skill.
    - main: CLI entry point.

Output:
    Scaffolded directory on disk and JSON receipt on stdout.
"""

import argparse
import json
import re
import struct
import sys
import uuid
import zlib
from pathlib import Path
from typing import Any, Dict, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
TEMPLATES_DIR = SKILL_ROOT / "assets" / "templates"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cowork_constants as cc  # noqa: E402
from template_renderer import render_template_file  # noqa: E402


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """Build a single PNG chunk with length and CRC32."""
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def create_png_bytes(width: int, height: int, rgba: Tuple[int, int, int, int]) -> bytes:
    """Generate a deterministic solid-color RGBA PNG using only stdlib zlib.

    Args:
        width: Image width in pixels.
        height: Image height in pixels.
        rgba: Tuple of (R, G, B, A) values 0-255.

    Returns:
        Raw PNG file bytes.
    """
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + (bytes(rgba) * width)
    raw_scanlines = row * height
    idat = zlib.compress(raw_scanlines, level=9)
    return cc.PNG_SIGNATURE + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _parse_hex_rgba(hex_color: str) -> Tuple[int, int, int, int]:
    """Convert #RRGGBB hex string to an opaque (R, G, B, 255) tuple."""
    clean = hex_color.lstrip("#")
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16), 255)


def _slug_to_title(slug: str) -> str:
    """Convert kebab-case slug to Title Case."""
    return " ".join(part.capitalize() for part in slug.split("-"))


def _validate_slug(slug: str) -> None:
    """Raise ValueError if slug violates Cowork skill naming rules."""
    if not re.match(cc.SKILL_NAME_PATTERN, slug) or len(slug) > cc.SKILL_NAME_MAX:
        raise ValueError(f"Invalid skill slug '{slug}': use lowercase kebab-case, 1-{cc.SKILL_NAME_MAX} chars.")


def scaffold_skill(
    output_parent: Path,
    slug: str,
    description: str,
    variant: str = "instructional",
    chat_compatible: bool = False,
) -> Dict[str, Any]:
    """Scaffold a single Cowork-compliant skill folder.

    Args:
        output_parent: Parent directory where ``<slug>/`` will be created.
        slug: Lowercase kebab-case skill folder name.
        description: Skill description (<= 1024 chars).
        variant: ``instructional`` or ``executable``.
        chat_compatible: Include M365 Copilot Chat compatibility notes.

    Returns:
        Receipt dict with created file paths.
    """
    _validate_slug(slug)
    if len(description) > cc.SKILL_DESCRIPTION_MAX:
        raise ValueError(f"Description exceeds {cc.SKILL_DESCRIPTION_MAX} chars.")

    skill_dir = output_parent / slug
    if skill_dir.exists():
        raise FileExistsError(f"Target skill directory already exists: {skill_dir}")

    title = _slug_to_title(slug)
    script_name = f"{slug.replace('-', '_')}.py"
    context = {
        "slug": slug,
        "title": title,
        "title_underline": "=" * len(title),
        "description": description.replace('"', '\\"'),
        "purpose": description,
        "script_name": script_name,
        "chat_compatible": chat_compatible,
    }

    (skill_dir / "references").mkdir(parents=True, exist_ok=False)
    created: list[str] = []

    tmpl_name = "skill-executable.md.txt" if variant == "executable" else "skill-instructional.md.txt"
    skill_md_path = skill_dir / cc.SKILL_FILE_NAME
    skill_md_path.write_text(render_template_file(TEMPLATES_DIR / tmpl_name, context), encoding="utf-8")
    created.append(str(skill_md_path))

    ref_path = skill_dir / "references" / "workflow-guide.md"
    ref_path.write_text(render_template_file(TEMPLATES_DIR / "reference-template.md.txt", context), encoding="utf-8")
    created.append(str(ref_path))

    if variant == "executable":
        (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
        script_path = skill_dir / "scripts" / script_name
        script_path.write_text(render_template_file(TEMPLATES_DIR / "script-template.py.txt", context), encoding="utf-8")
        created.append(str(script_path))

    return {"status": "generated", "type": "skill", "path": str(skill_dir), "files": created}


def scaffold_plugin(
    output_dir: Path,
    slug: str,
    description: str,
    developer_name: str,
    website_url: str,
    privacy_url: str,
    terms_url: str,
    variant: str = "instructional",
    chat_compatible: bool = False,
    accent_color: str = cc.DEFAULT_ACCENT_COLOR,
) -> Dict[str, Any]:
    """Scaffold an ``appPackage/`` Cowork plugin with manifest, icons, and initial skill."""
    _validate_slug(slug)
    if output_dir.exists():
        raise FileExistsError(f"Target plugin directory already exists: {output_dir}")

    output_dir.mkdir(parents=True, exist_ok=False)
    skills_root = output_dir / cc.SKILLS_DIR_NAME
    skills_root.mkdir(parents=True, exist_ok=True)

    skill_receipt = scaffold_skill(
        output_parent=skills_root,
        slug=slug,
        description=description,
        variant=variant,
        chat_compatible=chat_compatible,
    )

    title = _slug_to_title(slug)
    app_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{cc.APP_ID_NAMESPACE}/{slug}"))
    manifest_ctx = {
        "app_version": cc.DEFAULT_APP_VERSION,
        "app_id": app_id,
        "developer_name": developer_name[:cc.DEVELOPER_NAME_MAX],
        "website_url": website_url,
        "privacy_url": privacy_url,
        "terms_url": terms_url,
        "name_short": title[:cc.NAME_SHORT_MAX],
        "name_full": title[:cc.NAME_FULL_MAX],
        "description_short": description[:cc.DESC_SHORT_MAX],
        "description_full": description[:cc.DESC_FULL_MAX],
        "accent_color": accent_color,
        "slug": slug,
    }

    manifest_path = output_dir / cc.MANIFEST_FILE_NAME
    manifest_path.write_text(
        render_template_file(TEMPLATES_DIR / "plugin-manifest.json.txt", manifest_ctx),
        encoding="utf-8",
    )

    color_path = output_dir / cc.COLOR_ICON_NAME
    color_path.write_bytes(create_png_bytes(192, 192, _parse_hex_rgba(accent_color)))

    outline_path = output_dir / cc.OUTLINE_ICON_NAME
    outline_path.write_bytes(create_png_bytes(32, 32, (255, 255, 255, 255)))

    files = [str(manifest_path), str(color_path), str(outline_path)] + skill_receipt["files"]
    return {"status": "generated", "type": "plugin", "path": str(output_dir), "app_id": app_id, "files": files}


def main() -> int:
    """CLI entry point for Cowork skill and plugin scaffolding."""
    parser = argparse.ArgumentParser(description="Scaffold a Cowork skill or appPackage plugin.")
    parser.add_argument("--type", choices=["skill", "plugin"], required=True)
    parser.add_argument("--name", required=True, help="Lowercase kebab-case skill slug")
    parser.add_argument("--desc", required=True, help="Skill description (<= 1024 chars)")
    parser.add_argument("--path", required=True, help="Parent dir (skill) or appPackage dir (plugin)")
    parser.add_argument("--variant", choices=["instructional", "executable"], default="instructional")
    parser.add_argument("--chat-compatible", action="store_true")
    parser.add_argument("--developer-name", default="Skill Author")
    parser.add_argument("--website-url", default="https://example.com")
    parser.add_argument("--privacy-url", default="https://example.com/privacy")
    parser.add_argument("--terms-url", default="https://example.com/terms")
    args = parser.parse_args()

    target = Path(args.path)
    if args.type == "skill":
        receipt = scaffold_skill(target, args.name, args.desc, args.variant, args.chat_compatible)
    else:
        receipt = scaffold_plugin(
            target, args.name, args.desc, args.developer_name,
            args.website_url, args.privacy_url, args.terms_url,
            args.variant, args.chat_compatible,
        )

    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
