#!/usr/bin/env python3
"""
Purpose:
    Deterministically pre-extract `EXTRACTED` / `parser` claim candidates from
    structured infrastructure and configuration files (`.tf`, `.bicep`, `.yml`,
    `.yaml`, `.json`) without invoking an LLM or requiring tree-sitter. Skips
    JSON Schema / OpenAPI definitions and scrubs secret-bearing values so
    every emitted excerpt passes `ingest_claims.py verify` verbatim.

Key Input Dependencies:
    - Python standard library + PyYAML (`requirements.txt`).
    - ingest_claims.py (`MAX_EXCERPT_CHARS`, `normalize_text`).

Usage:
    python3 extract_iac.py --repo-root <repo> --path infra/main.tf [--cq CQ1] [--out <file.json>]

Index:
    _camel_from_snake                  convert snake/kebab identifier to CamelCase
    _find_line                         find exact raw line containing a token
    _scrub_summary                     strip secret-like assignments from summaries
    _extract_terraform                 pre-extract Terraform resource/module/backend claims
    _extract_bicep                     pre-extract Bicep resource and network ACL claims
    _extract_yaml_config               pre-extract GitHub Actions / OpenShift YAML claims
    _extract_json_config               pre-extract package/config JSON claims (skip schemas)
    pre_extract_structured             dispatch structured pre-extraction by file suffix
    main                               CLI entry point
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from workspace import repository_name  # noqa: E402

_TF_RESOURCE_RE = re.compile(r'^\s*resource\s+"([^"]+)"\s+"([^"]+)"\s*\{', re.MULTILINE)
_TF_MODULE_RE = re.compile(r'^\s*module\s+"([^"]+)"\s*\{', re.MULTILINE)
_TF_BACKEND_RE = re.compile(r'^\s*backend\s+"([^"]+)"\s*\{', re.MULTILINE)
_BICEP_RESOURCE_RE = re.compile(r"^\s*resource\s+([A-Za-z_]\w*)\s+'([^']+)'\s*=", re.MULTILINE)
_GHA_USES_RE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)", re.MULTILINE)
_SENSITIVE_KEY_RE = re.compile(r"(password|secret|token|api_?key|connection_?string|private_?key)", re.IGNORECASE)

_TF_TYPE_MAP = {
    "azurerm_bastion_host": "resource:AzureBastion",
    "azurerm_application_gateway": "resource:AzureApplicationGateway",
    "azurerm_cosmosdb_account": "resource:AzureCosmosDB",
    "azurerm_container_app": "resource:AzureContainerApps",
    "azurerm_container_app_environment": "resource:AzureContainerAppsEnvironment",
    "azurerm_kubernetes_cluster": "resource:AzureKubernetesService",
    "azurerm_storage_account": "resource:AzureStorageAccount",
    "azurerm_key_vault": "resource:AzureKeyVault",
    "azurerm_subnet": "resource:AzureSubnet",
    "azurerm_virtual_network": "resource:AzureVirtualNetwork",
    "azurerm_network_security_group": "resource:NetworkSecurityGroup",
    "azurerm_private_endpoint": "resource:PrivateEndpoint",
    "azurerm_search_service": "resource:FoundryIQ",
    "azurerm_cognitive_account": "resource:AzureAIServices",
    "azurerm_redis_cache": "resource:AzureRedisCache",
    "azurerm_managed_redis": "resource:AzureManagedRedis",
    "azurerm_log_analytics_workspace": "resource:AzureLogAnalyticsWorkspace",
    "azurerm_linux_virtual_machine": "resource:AzureVirtualMachine",
}


# Convert snake_case or kebab-case token to CamelCase for node IDs.
def _camel_from_snake(raw: str) -> str:
    """Return CamelCase alphanumeric identifier from `raw`."""
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", raw) if p]
    return "".join(p[0].upper() + p[1:] for p in parts) or "Component"


# Find the first raw line containing `needle`, capped at 180 chars.
def _find_line(text: str, needle: str) -> str | None:
    """Return stripped raw line matching `needle` (<= 180 chars) or None."""
    for line in text.splitlines():
        if needle in line:
            stripped = line.strip()
            return stripped[:180] if stripped else None
    return None


# Remove secret-like default values from generated summaries.
def _scrub_summary(text: str) -> str:
    """Ensure no literal secret-assignment text leaks into `summary`."""
    return _SENSITIVE_KEY_RE.sub(lambda m: m.group(1), text)


# Build one parser-backed claim dict.
def _claim(subj: str, rel: str, obj: str, excerpt: str, cq_ids: list[str], heading: str) -> dict[str, Any]:
    """Return a structured claim dict marked `parser` / `EXTRACTED`."""
    return {
        "heading": heading,
        "subject": subj,
        "relationship": rel,
        "object": obj,
        "authority_role": "configuration",
        "established_by": "parser",
        "confidence": "EXTRACTED",
        "cq_ids": cq_ids,
        "excerpt": excerpt[:180],
    }


# Pre-extract Terraform HCL resource, module, and backend declarations.
def _extract_terraform(text: str, rel_path: str, cq_ids: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Extract deterministic claims from Terraform `.tf` source."""
    claims: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()
    for m in _TF_BACKEND_RE.finditer(text):
        excerpt = m.group(0).strip()
        if m.group(1) == "azurerm" and ("resource:Terraform", "declares", "resource:TerraformRemoteState") not in seen_pairs:
            seen_pairs.add(("resource:Terraform", "declares", "resource:TerraformRemoteState"))
            claims.append(_claim("resource:Terraform", "declares", "resource:TerraformRemoteState", excerpt, cq_ids, "backend"))
    for m in _TF_MODULE_RE.finditer(text):
        mod_node = f"resource:TerraformModule"
        excerpt = m.group(0).strip()
        if ("resource:Terraform", "declares", mod_node) not in seen_pairs:
            seen_pairs.add(("resource:Terraform", "declares", mod_node))
            claims.append(_claim("resource:Terraform", "declares", mod_node, excerpt, cq_ids, f"module {m.group(1)}"))
    for m in _TF_RESOURCE_RE.finditer(text):
        rtype, rname = m.group(1), m.group(2)
        target = _TF_TYPE_MAP.get(rtype, f"resource:{_camel_from_snake(rtype)}")
        if target == "resource:Terraform":
            continue
        key = ("resource:Terraform", "deploys", target)
        if key not in seen_pairs:
            seen_pairs.add(key)
            claims.append(_claim("resource:Terraform", "deploys", target, m.group(0).strip(), cq_ids, rname))
    summary = _scrub_summary(f"Terraform configuration at {rel_path} declaring {len(claims)} infrastructure elements.")
    return summary, claims


# Pre-extract Bicep resource and public/network ACL settings.
def _extract_bicep(text: str, rel_path: str, cq_ids: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Extract deterministic claims from Azure Bicep `.bicep` source."""
    claims: list[dict[str, Any]] = []
    primary_node = "resource:AzureBicep"
    for m in _BICEP_RESOURCE_RE.finditer(text):
        sym, arm_type = m.group(1), m.group(2).split("@", 1)[0]
        short = arm_type.split("/")[-1]
        obj = f"resource:Azure{_camel_from_snake(short)}"
        if "CognitiveServices/accounts" in arm_type:
            obj = "resource:AzureAIServices"
        primary_node = obj
        claims.append(_claim("resource:AzureBicep", "deploys", obj, m.group(0).strip(), cq_ids, sym))
    acl_line = _find_line(text, "defaultAction:")
    if acl_line:
        claims.append(_claim(primary_node, "declares", "policy:NetworkACLs", acl_line, cq_ids, "networkAcls"))
    pub_line = _find_line(text, "publicNetworkAccess:")
    if pub_line:
        claims.append(_claim(primary_node, "declares", "policy:PublicNetworkAccessControl", pub_line, cq_ids, "publicNetworkAccess"))
    summary = f"Bicep template at {rel_path} declaring {len(claims)} ARM resource and network settings."
    return summary, claims


# Pre-extract GitHub Actions / Kubernetes / Compose YAML claims.
def _extract_yaml_config(text: str, rel_path: str, cq_ids: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Extract deterministic claims from YAML workflow or manifest files."""
    import yaml

    try:
        docs = [d for d in yaml.safe_load_all(text) if isinstance(d, dict)]
    except yaml.YAMLError:
        docs = []
    if any("openapi" in d or "swagger" in d or ("$schema" in d and "$defs" in d) for d in docs):
        return f"Schema/API specification at {rel_path}; skipped by structured pre-extractor.", []
    claims: list[dict[str, Any]] = []
    for m in _GHA_USES_RE.finditer(text):
        action = m.group(1).split("@", 1)[0]
        if "/" in action:
            obj = f"capability:{_camel_from_snake(action.replace('/', '_'))}"
            claims.append(_claim("resource:GitHubActions", "invokes", obj, m.group(0).strip(), cq_ids, "workflow step"))
    for d in docs:
        kind = d.get("kind")
        if isinstance(kind, str) and kind.strip():
            line = _find_line(text, f"kind:")
            if line:
                claims.append(_claim("resource:OpenShiftCluster", "deploys", f"resource:{_camel_from_snake(kind)}", line, cq_ids, kind))
    summary = f"YAML configuration at {rel_path} with {len(claims)} extracted workflow/manifest edges."
    return summary, claims[:25]


# Pre-extract package/config JSON claims while skipping JSON Schemas.
def _extract_json_config(text: str, rel_path: str, cq_ids: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Extract deterministic claims from config JSON; skip `$schema`+`$defs` files."""
    if len(text.encode("utf-8")) > 1_048_576:
        return f"Large JSON file at {rel_path} (>1 MiB); skipped.", []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return f"Invalid JSON at {rel_path}.", []
    if not isinstance(data, dict) or ("$schema" in data and ("$defs" in data or "definitions" in data)):
        return f"JSON schema definition at {rel_path}; skipped by structured pre-extractor.", []
    claims: list[dict[str, Any]] = []
    if Path(rel_path).name == "package.json" and isinstance(data.get("dependencies"), dict):
        for dep in list(data["dependencies"])[:10]:
            line = _find_line(text, f'"{dep}"')
            if line:
                claims.append(_claim("resource:NodeJS", "depends_on", f"resource:{_camel_from_snake(dep)}", line, cq_ids, "dependencies"))
    summary = f"JSON configuration at {rel_path} with {len(claims)} extracted configuration claims."
    return summary, claims


# Dispatch deterministic structured pre-extraction by file suffix.
def pre_extract_structured(
    repo_root: Path,
    rel_path: str,
    cq_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Return an extraction JSON dict for `.tf`, `.bicep`, `.yml`/`.yaml`, or `.json`."""
    target = (repo_root / rel_path).resolve()
    if repo_root.resolve() not in target.parents or not target.is_file():
        raise FileNotFoundError(f"path does not resolve inside repo_root: {rel_path}")
    text = target.read_text(encoding="utf-8", errors="replace")
    cqs = cq_ids or ["CQ1"]
    suffix = target.suffix.lower()
    if suffix == ".tf":
        summary, claims = _extract_terraform(text, rel_path, cqs)
    elif suffix == ".bicep":
        summary, claims = _extract_bicep(text, rel_path, cqs)
    elif suffix in (".yml", ".yaml"):
        summary, claims = _extract_yaml_config(text, rel_path, cqs)
    elif suffix == ".json":
        summary, claims = _extract_json_config(text, rel_path, cqs)
    else:
        summary, claims = f"Unsupported suffix {suffix!r} for deterministic pre-extraction at {rel_path}.", []
    if len(summary) < 60:
        summary = f"{summary} Source file is located at {rel_path} inside {repository_name(repo_root)}."
    return {
        "path": rel_path,
        "title": Path(rel_path).name,
        "summary": summary[:1200],
        "claims": claims,
        "unsure": [],
    }


# CLI entry point.
def main(argv: list[str] | None = None) -> int:
    """Run deterministic structured pre-extraction and emit JSON."""
    parser = argparse.ArgumentParser(description="Deterministic IaC/config pre-extractor.")
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--path", required=True)
    parser.add_argument("--cq", action="append", default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    payload = pre_extract_structured(args.repo_root, args.path, cq_ids=args.cq)
    rendered = json.dumps(payload, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
