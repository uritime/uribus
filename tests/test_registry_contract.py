"""BUS-004 URI registry contract checker regression tests."""
from __future__ import annotations

import pytest

from uribus.registry_contract import (
    SCHEMA,
    RegistryContractError,
    assert_registry_contract,
    check_registry_contract,
    normalize_capability_entry,
)


def _entries():
    return [
        {
            "uri": "proc://svc/jobs/run",
            "runtime": "dockuri",
            "language": "python",
            "target": "svc:jobs.run",
            "effects": ["read", "compute"],
            "required_permissions": ["dockuri:call"],
            "version": "1.2.3",
            "parameters": {
                "team": {"type": "string", "required": True},
                "limit": {"type": "integer", "required": False},
            },
            "metadata": {"owner": "svc"},
        },
        {
            "uri": "paxlet://invoices/actions/reconcile/v2",
            "runtime": "paxlet",
            "language": "python",
            "target": "paxlet://invoices/reconcile",
            "effects": ["read"],
            "required_permissions": ["paxlet:run"],
            "version": "2.0.0",
        },
        {
            "uri": "proc://advisory/proposal/run",
            "runtime": "dockuri",
            "language": "python",
            "target": "advisory:proposal",
            "effects": ["read"],
            "version": "0.1.0",
            "proposal_only": True,
            "admission_owner": "owner:ops",
            "advisory_permissions": ["ops"],
        },
    ]


def test_valid_entries_normalize_deterministically_and_resolve():
    entries = _entries()
    normalized = [normalize_capability_entry(entry) for entry in entries]
    assert normalized == [normalize_capability_entry(entry) for entry in entries]
    assert normalized[0]["parameters"] == {
        "limit": {"type": "integer", "required": False},
        "team": {"type": "string", "required": True},
    }
    report = assert_registry_contract(entries)
    assert report["schema"] == SCHEMA
    assert report["ok"] is True
    assert report["entry_count"] == 3
    assert report["uris"] == sorted(entry["uri"] for entry in entries)
    assert report["errors"] == []
    assert check_registry_contract(entries) == report


def test_invalid_entries_and_conflicts_fail_closed():
    valid = _entries()[0]
    invalid_cases = [
        {**valid, "uri": "not-a-uri"},
        {**valid, "uri": "proc://bad host/x"},
        {**valid, "runtime": "unknown"},
        {**valid, "language": "cobol"},
        {**valid, "target": ""},
        {**valid, "effects": []},
        {**valid, "version": "v1"},
        {**valid, "parameters": {"bad name": {"type": "string"}}},
        {**valid, "parameters": {"x": {"type": "unknown"}}},
        {**valid, "parameters": {"x": {"type": "string", "required": "yes"}}},
        {**valid, "parameters": {"x": {"type": "string", "extra": 1}}},
        {**valid, "proposal_only": True},
        {**valid, "admission_owner": "owner:ops"},
        {**valid, "proposal_only": "yes"},
    ]
    for case in invalid_cases:
        report = check_registry_contract([case])
        assert report["ok"] is False
        with pytest.raises(RegistryContractError):
            assert_registry_contract([case])

    conflict = check_registry_contract([valid, {**valid, "version": "9.9.9"}])
    assert conflict["ok"] is False
    assert f"conflict_uri: {valid['uri']}" in conflict["errors"]
    duplicate = check_registry_contract([valid, valid])
    assert duplicate["ok"] is False
    assert f"duplicate_uri: {valid['uri']}" in duplicate["errors"]
    with pytest.raises(RegistryContractError):
        check_registry_contract([])
    with pytest.raises(RegistryContractError):
        check_registry_contract(valid)
