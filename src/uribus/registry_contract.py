"""Deterministic URI registry contract checker for URIBus (BUS-004)."""
from __future__ import annotations

import copy
import re
from typing import Any, Iterable, Mapping

from urtlog import OperationUri, PolyglotUriCatalog, ResolvedCapability

SCHEMA = "uritime.uribus.registry-contract/v1"
VALID_RUNTIMES = frozenset({"dockuri", "paxlet", "taskand", "python", "file", "http"})
VALID_LANGUAGES = frozenset({"python", "node", "rust", "shell", "service"})
VALID_PARAMETER_TYPES = frozenset({"string", "integer", "number", "boolean", "object", "array"})
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?\Z")
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")
_URI_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*://[^\s]+|urn:[a-z0-9][a-z0-9-]{0,31}:[^\s]+)\Z")


class RegistryContractError(ValueError):
    """Raised when a registry entry set violates the URI registry contract."""


def _text(value: Any, label: str, *, maximum: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(ch) < 32 for ch in value):
        raise RegistryContractError(f"{label} must be a bounded non-empty string")
    return value.strip()


def _string_list(value: Any, label: str, *, default: tuple[str, ...] = (), nonempty: bool = False) -> list[str]:
    if value is None:
        result = list(default)
    elif isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple, set, frozenset)):
        raise RegistryContractError(f"{label} must be a list of strings")
    else:
        result = []
        for item in value:
            text = _text(item, f"{label}[]", maximum=128)
            if text not in result:
                result.append(text)
    if nonempty and not result:
        raise RegistryContractError(f"{label} must not be empty")
    return result


def _parameters(value: Any) -> dict[str, dict[str, Any]]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise RegistryContractError("parameters must be an object")
    clean: dict[str, dict[str, Any]] = {}
    for name in sorted(value, key=str):
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
            raise RegistryContractError(f"invalid parameter name: {name!r}")
        spec = value[name]
        if not isinstance(spec, Mapping):
            raise RegistryContractError(f"parameter {name} must be an object")
        if set(spec) - {"type", "required"}:
            raise RegistryContractError(f"parameter {name} has unknown fields")
        kind = spec.get("type", "string")
        if kind not in VALID_PARAMETER_TYPES:
            raise RegistryContractError(f"parameter {name} has invalid type {kind!r}")
        required = spec.get("required", False)
        if not isinstance(required, bool):
            raise RegistryContractError(f"parameter {name}.required must be boolean")
        clean[name] = {"type": kind, "required": required}
    return clean


def normalize_capability_entry(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize one registry entry deterministically."""
    if not isinstance(entry, Mapping):
        raise RegistryContractError("registry entry must be an object")
    uri = _text(entry.get("uri"), "uri")
    if not _URI_RE.fullmatch(uri):
        raise RegistryContractError(f"invalid registry URI: {uri!r}")
    if uri.startswith("proc://"):
        OperationUri.parse(uri)
    runtime = _text(entry.get("runtime"), "runtime", maximum=32).lower()
    if runtime not in VALID_RUNTIMES:
        raise RegistryContractError(f"unsupported runtime: {runtime!r}")
    language = _text(entry.get("language"), "language", maximum=32).lower()
    if language not in VALID_LANGUAGES:
        raise RegistryContractError(f"unsupported language: {language!r}")
    target = _text(entry.get("target"), "target", maximum=1024)
    effects = _string_list(entry.get("effects"), "effects", default=("pure",), nonempty=True)
    permissions = _string_list(entry.get("required_permissions"), "required_permissions")
    version = entry.get("version")
    if version is not None:
        version = _text(version, "version", maximum=64)
        if not _SEMVER_RE.fullmatch(version):
            raise RegistryContractError(f"invalid semver version: {version!r}")
    parameters = _parameters(entry.get("parameters"))
    metadata = entry.get("metadata", {})
    if not isinstance(metadata, Mapping):
        raise RegistryContractError("metadata must be an object")
    proposal_only = entry.get("proposal_only", False)
    if not isinstance(proposal_only, bool):
        raise RegistryContractError("proposal_only must be boolean")
    advisory = entry.get("advisory_permissions")
    advisory_list = _string_list(advisory, "advisory_permissions", nonempty=True) if advisory is not None else None
    admission_owner = entry.get("admission_owner")
    if admission_owner is not None:
        admission_owner = _text(admission_owner, "admission_owner", maximum=256)
    if proposal_only and (admission_owner is None or advisory_list is None):
        raise RegistryContractError("proposal_only entries require admission_owner and advisory_permissions")
    if admission_owner is not None and not proposal_only:
        raise RegistryContractError("admission_owner is only valid for proposal_only entries")
    return {
        "uri": uri,
        "runtime": runtime,
        "language": language,
        "target": target,
        "effects": effects,
        "required_permissions": permissions,
        "version": version,
        "parameters": parameters,
        "advisory_permissions": advisory_list,
        "proposal_only": proposal_only,
        "admission_owner": admission_owner,
        "metadata": copy.deepcopy(dict(metadata)),
    }


def _capability(entry: Mapping[str, Any]) -> ResolvedCapability:
    metadata = {**entry["metadata"], "parameters": entry["parameters"]}
    return ResolvedCapability(
        uri=entry["uri"],
        runtime=entry["runtime"],
        language=entry["language"],
        target=entry["target"],
        effects=tuple(entry["effects"]),
        required_permissions=tuple(entry["required_permissions"]),
        version=entry["version"],
        metadata=metadata,
        advisory_permissions=tuple(entry["advisory_permissions"]) if entry["advisory_permissions"] is not None else None,
        proposal_only=entry["proposal_only"],
        admission_owner=entry["admission_owner"],
    )


def check_registry_contract(entries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate entries and verify their behavior through PolyglotUriCatalog."""
    if isinstance(entries, (str, bytes, Mapping)):
        raise RegistryContractError("entries must be an iterable of registry objects")
    raw_entries = list(entries)
    if not raw_entries:
        raise RegistryContractError("entries must not be empty")
    errors: list[str] = []
    normalized: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(raw_entries):
        try:
            entry = normalize_capability_entry(raw)
        except RegistryContractError as exc:
            errors.append(f"entry[{index}]: {exc}")
            continue
        uri = entry["uri"]
        if uri in normalized:
            if normalized[uri] == entry:
                errors.append(f"duplicate_uri: {uri}")
            else:
                errors.append(f"conflict_uri: {uri}")
            continue
        normalized[uri] = entry

    catalog = PolyglotUriCatalog()
    for uri in sorted(normalized):
        catalog.register(_capability(normalized[uri]))
    expected_uris = sorted(normalized)
    if catalog.list_uris() != expected_uris:
        errors.append("catalog_uri_set_mismatch")
    for uri in expected_uris:
        entry = normalized[uri]
        advisory = entry["proposal_only"] or entry["advisory_permissions"] is not None
        if advisory:
            try:
                catalog.resolve(uri)
            except KeyError:
                continue
            errors.append(f"advisory_resolved: {uri}")
            continue
        try:
            resolved = catalog.resolve(uri, strict=True)
        except KeyError:
            errors.append(f"catalog_unresolved: {uri}")
            continue
        expected = (
            entry["runtime"],
            entry["language"],
            entry["version"],
            tuple(entry["effects"]),
            tuple(entry["required_permissions"]),
            entry["parameters"],
        )
        actual = (
            resolved.runtime,
            resolved.language,
            resolved.version,
            resolved.effects,
            resolved.required_permissions,
            resolved.metadata.get("parameters"),
        )
        if actual != expected:
            errors.append(f"catalog_mismatch: {uri}")
    return {
        "schema": SCHEMA,
        "ok": not errors,
        "entry_count": len(normalized),
        "uris": expected_uris,
        "errors": sorted(errors),
    }


def assert_registry_contract(entries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    report = check_registry_contract(entries)
    if not report["ok"]:
        raise RegistryContractError("registry contract failed: " + "; ".join(report["errors"]))
    return report


__all__ = [
    "RegistryContractError",
    "SCHEMA",
    "assert_registry_contract",
    "check_registry_contract",
    "normalize_capability_entry",
]
