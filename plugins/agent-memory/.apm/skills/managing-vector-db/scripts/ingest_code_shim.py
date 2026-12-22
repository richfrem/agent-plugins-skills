#!/usr/bin/env python
"""
ingest_code_shim.py
=====================================

Purpose:
    Specialized parser for converting code files (Oracle Forms XML, SQL, Python, JS, JSON)
    into searchable Markdown optimized for Vector DB ingestion.

Key Input Dependencies:
    - xml.etree.ElementTree     — Standard library module for parsing Oracle Forms XML
    - ast                       — Standard library module for parsing Python syntax trees
    - Target source files       — Read from disk to be parsed into Markdown formats

Layer: Curate / Retrieve

Usage:
    from ingest_code_shim import convert_code_file
"""

import ast
import sys
import re
import json
from pathlib import Path
from typing import Any

from constants import consumer_project_root

def _parse_xml_triggers(root: Any) -> str:
    """Extract forms triggers and return PL/SQL markdown triggers block."""
    markdown_output = ""
    triggers = root.findall(".//Trigger")
    if triggers:
        markdown_output += "## Triggers\n\n"
        for trig in triggers:
            name = trig.attrib.get('Name')
            text = trig.find('TriggerText')
            if name and text is not None and text.text:
                markdown_output += f"### Trigger: `{name}`\n"
                excerpt = text.text[:500] + "..." if len(text.text) > 500 else text.text
                markdown_output += f"```plsql\n{excerpt}\n```\n\n"
    return markdown_output


def _parse_xml_program_units(root: Any) -> str:
    """Extract program units and return PL/SQL signatures and code block."""
    markdown_output = ""
    prog_units = root.findall(".//ProgramUnit")
    if prog_units:
        markdown_output += "## Program Units (Functions/Procedures)\n\n"
        for pu in prog_units:
            name = pu.attrib.get('Name')
            text = pu.find('ProgramUnitText')
            if name and text is not None and text.text:
                 markdown_output += f"### Unit: `{name}`\n"
                 first_line = text.text.strip().split('\n')[0]
                 markdown_output += f"**Signature:** `{first_line}`\n"
                 markdown_output += f"```plsql\n{text.text}\n```\n\n"
    return markdown_output


def _parse_xml_blocks(root: Any) -> str:
    """Extract block structures and return block items layout."""
    markdown_output = ""
    blocks = root.findall(".//Block")
    if blocks:
        markdown_output += "## Data Blocks\n\n"
        for blk in blocks:
            blk_name = blk.attrib.get('Name')
            markdown_output += f"### Block: `{blk_name}`\n"
            items = blk.findall(".//Item")
            if items:
                item_names = [i.attrib.get('Name') for i in items if i.attrib is not None and i.attrib.get('Name')]
                markdown_output += f"**Items:** {', '.join(item_names)}\n\n"
    return markdown_output


def parse_xml_to_markdown(file_path: Path) -> str:
    """
    Parses Oracle Forms XML exports into structured Markdown.

    Args:
        file_path: Path to the .xml export file.

    Returns:
        Markdown-formatted string representing the Forms module.
    """
    try:
        import xml.etree.ElementTree as ET
    except ImportError:
        return "# Error: Python XML library missing\n"

    try:
        filename = file_path.name
        project_root = consumer_project_root()
        try:
            relative_path = file_path.relative_to(project_root)
        except ValueError:
            relative_path = file_path

        markdown_output = f"# Oracle Forms XML: {filename}\n\n"
        markdown_output += f"**Path:** `{relative_path}`\n\n"

        tree = ET.parse(file_path)
        root = tree.getroot()

        # Extract Module Name
        module_name = root.attrib.get('Name', 'Unknown')
        markdown_output += f"## Module: `{module_name}`\n\n"

        # Extract components via helper functions
        markdown_output += _parse_xml_triggers(root)
        markdown_output += _parse_xml_program_units(root)
        markdown_output += _parse_xml_blocks(root)

        return markdown_output
    except Exception as e:
        raise ValueError(f"cannot parse XML: {e}") from e

def parse_sql_to_markdown(file_path: Path) -> str:
    """Parses SQL scripts and extracts DDL object definitions."""
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        source = f.read()
    
    filename = file_path.name
    markdown_output = f"# SQL Script: {filename}\n\n"
    
    # Extract object creations
    pattern = re.compile(r'CREATE\s+(?:OR\s+REPLACE\s+)?(?:FORCE\s+)?(VIEW|TABLE|PROCEDURE|FUNCTION|PACKAGE|TRIGGER|INDEX)\s+([a-zA-Z0-9_$.]+)', re.IGNORECASE)
    
    found_objects = []
    for match in pattern.finditer(source):
        obj_type = match.group(1).upper()
        obj_name = match.group(2)
        found_objects.append(f"- **{obj_type}**: `{obj_name}`")
        
    if found_objects:
        markdown_output += "## Defined Objects\n\n" + "\n".join(found_objects) + "\n\n"
    
    markdown_output += "## Source Code\n\n```sql\n" + source + "\n```\n"
    return markdown_output

def parse_json_to_markdown(file_path: Path) -> str:
    """Converts JSON structures into human-readable schema summaries."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        filename = file_path.name
        markdown_output = f"# JSON Data: {filename}\n\n"
        
        def summarize_obj(obj: Any, indent: int = 0) -> str:
            """Recursively construct a schema summary string for nested JSON objects."""
            summary = ""
            spacing = "  " * indent
            if isinstance(obj, dict):
                keys = list(obj.keys())
                summary += f"{spacing}- **Document Keys:** {', '.join(keys[:10])}"
                if len(keys) > 10: summary += "..."
                summary += "\n"
                for k in keys[:5]:
                    summary += f"{spacing}  - `{k}`: {type(obj[k]).__name__}\n"
            elif isinstance(obj, list):
                summary += f"{spacing}- **List:** {len(obj)} items\n"
                if obj and isinstance(obj[0], dict):
                    summary += f"{spacing}  - Item Schema keys: {', '.join(list(obj[0].keys())[:5])}\n"
            return summary

        markdown_output += "## Structure Summary\n\n"
        markdown_output += summarize_obj(data)
        
        text_rep = json.dumps(data, indent=2)
        if len(text_rep) > 50000:
            text_rep = text_rep[:50000] + "\n...[Truncated]"
            
        markdown_output += "\n## Content\n\n```json\n" + text_rep + "\n```\n"
        return markdown_output
        
    except Exception as e:
        raise ValueError(f"cannot parse JSON: {e}") from e

def parse_python_to_markdown(file_path: Path) -> str:
    """Extracts function/class definitions, docstrings and the remaining top-level code from Python source."""
    file_path = Path(file_path)
    if not file_path.exists():
        return f"File not found: {file_path}"
    
    with open(file_path, 'r', encoding='utf-8') as f:
        source = f.read()
    
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise ValueError(f"cannot parse Python: {e}") from e
    
    filename = file_path.name
    markdown_output = f"# Code File: {filename}\n\n**Language:** Python\n\n"
    
    docstring = ast.get_docstring(tree)
    if docstring:
        markdown_output += f"## Module Description\n\n{docstring}\n\n"
    
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            type_label = "Class" if isinstance(node, ast.ClassDef) else "Function"
            name = node.name
            start_line = node.lineno
            doc = ast.get_docstring(node) or "No docstring."
            
            markdown_output += f"## {type_label}: `{name}`\n"
            markdown_output += f"**Line:** {start_line}\n"
            markdown_output += f"**Docs:** {doc}\n\n"
            
            segment = ast.get_source_segment(source, node)
            if segment:
                markdown_output += f"```python\n{segment}\n```\n\n"

    # Everything not shown above: constants, imports, decorators, the command-line entry, and comments between functions.
    shown = {number for node in tree.body
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or (node is tree.body[0] and docstring)
             for number in range(node.lineno, node.end_lineno + 1)}
    rest = [line for number, line in enumerate(source.splitlines(), 1) if number not in shown and line.strip()]
    if rest:
        markdown_output += "## Module code\n\n```python\n" + "\n".join(rest) + "\n```\n"

    return markdown_output

def parse_javascript_to_markdown(file_path: Path) -> str:
    """Uses Regex shims to extract function signatures from JS/TS sources."""
    with open(file_path, 'r', encoding='utf-8') as f:
        source = f.read()
        
    filename = file_path.name
    markdown_output = f"# Code File: {filename}\n\n**Language:** JS/TS\n\n"
    
    func_pattern = re.compile(r'function\s+(\w+)\s*\((.*?)\)')
    for match in func_pattern.finditer(source):
        name = match.group(1)
        args = match.group(2)
        markdown_output += f"## Function: `{name}`\n**Signature:** `{name}({args})`\n\n"
        
    if len(source) < 50000:
        markdown_output += f"## Source\n```javascript\n{source}\n```\n"
    else:
        markdown_output += f"## Source\n```javascript\n{source[:50000]}\n...[Truncated]\n```\n"
        
    return markdown_output

def parse_diagram_to_markdown(file_path: Path) -> str:
    """Name the diagram in words, because its own text seldom says what it shows."""
    title = re.sub(r"[-_]+", " ", file_path.stem)
    return f"# Diagram: {title}\n\nFlowchart or diagram file: {file_path.name}\n\n{file_path.read_text(encoding='utf-8', errors='replace')}"

def convert_code_file(input_file: Path) -> str:
    """
    Orchestrates the conversion of various code formats to searchable Markdown.

    Args:
        input_file: Path to the code/data file to convert.

    Returns:
        Markdown string optimized for embeddings.

    Raises:
        ValueError: The file cannot be parsed or decoded.
    """
    suffix = input_file.suffix.lower()
    
    if suffix == '.py':
        return parse_python_to_markdown(input_file)
    elif suffix in ['.js', '.jsx', '.ts', '.tsx']:
        return parse_javascript_to_markdown(input_file)
    elif suffix == '.xml':
        return parse_xml_to_markdown(input_file)
    elif suffix == '.sql':
        return parse_sql_to_markdown(input_file)
    elif suffix in ['.mmd', '.mermaid']:
        return parse_diagram_to_markdown(input_file)
    elif suffix == '.json':
        return parse_json_to_markdown(input_file)
    else:
        try:
            content = input_file.read_text(encoding='utf-8', errors='ignore')
            return f"# File: {input_file.name}\n\n```\n{content}\n```"
        except:
            return ""

if __name__ == '__main__':
    if len(sys.argv) > 1:
        print(convert_code_file(Path(sys.argv[1])))
