# SPDX-License-Identifier: Apache-2.0
"""Tests for operations/dockuri.json read-only catalog manifest."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
MANIFEST_PATH = ROOT / "operations" / "dockuri.json"
SECRET_PATTERN = re.compile(
    r"(?:"
    + "gh" + r"p_|"
    + "github_" + r"pat_|"
    + "sk" + r"-[A-Za-z0-9_-]{12,}|"
    + "AK" + r"IA[0-9A-Z]{16}|"
    + "PRIV" + r"ATE KEY|"
    + r"bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)


def _load_strict(path: Path) -> dict:
    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    raise AssertionError(f"unsupported schema type: {expected!r}")


def _validate_subset(instance: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema:
        expected = schema["const"]
        if type(instance) is not type(expected) or instance != expected:
            raise ValueError(f"{path}: expected const {expected!r}, got {instance!r}")
    if "enum" in schema and not any(
        type(instance) is type(opt) and instance == opt for opt in schema["enum"]
    ):
        raise ValueError(f"{path}: {instance!r} not in enum {schema['enum']!r}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_matches_type(instance, t) for t in types):
            raise ValueError(f"{path}: expected type {types!r}, got {type(instance).__name__}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise ValueError(f"{path}: length {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValueError(f"{path}: {instance!r} does not match pattern {schema['pattern']!r}")
    if (
        isinstance(instance, (int, float))
        and not isinstance(instance, bool)
        and "minimum" in schema
        and instance < schema["minimum"]
    ):
        raise ValueError(f"{path}: {instance} < minimum {schema['minimum']}")
    if isinstance(instance, list) and "items" in schema:
        item_schema = schema["items"]
        for idx, item in enumerate(instance):
            _validate_subset(item, item_schema, f"{path}[{idx}]")
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                raise ValueError(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(instance) - set(props)
            if extra:
                raise ValueError(f"{path}: unexpected additional properties {sorted(extra)!r}")
        for key, sub_schema in props.items():
            if key in instance:
                _validate_subset(instance[key], sub_schema, f"{path}.{key}")


def _validate_schema(instance: Any, schema: dict[str, Any]) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ModuleNotFoundError:
        _validate_subset(instance, schema)
        return
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(instance)


def _validation_error_types() -> tuple[type[Exception], ...]:
    try:
        from jsonschema import ValidationError
    except ModuleNotFoundError:
        return (ValueError,)
    return (ValueError, ValidationError)


class UribusDockuriManifestTests(unittest.TestCase):
    def test_manifest_is_closed_read_only_and_secret_free(self) -> None:
        raw_text = MANIFEST_PATH.read_text(encoding="utf-8")
        self.assertIsNone(SECRET_PATTERN.search(raw_text))

        manifest = _load_strict(MANIFEST_PATH)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "uritime-uribus")
        self.assertEqual(manifest["repository"], "https://github.com/uritime/uribus")
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertEqual(len(ops), 7)
        ids = [op["id"] for op in ops]
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(uris), len(set(uris)))

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://uritime-uribus/"))
            self.assertTrue(op["uri"].endswith("/v1"))
            self.assertTrue(op["effects"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}))
            self.assertEqual(op["inputSchema"]["type"], "object")
            self.assertIs(op["inputSchema"]["additionalProperties"], False)

    def test_runtime_refs_resolve_match_signatures_and_smoke_prepare(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))
        manifest = _load_strict(MANIFEST_PATH)
        resolved: dict[str, object] = {}
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("src/uribus/"), rel_path)
            mod_name = rel_path.removeprefix("src/").removesuffix(".py").replace("/", ".")
            module = importlib.import_module(mod_name)
            target = getattr(module, symbol, None)
            self.assertTrue(callable(target), f"{op['runtimeRef']} is not callable")
            params = set(inspect.signature(target).parameters)
            declared = set(op["inputSchema"]["properties"])
            required = set(op["inputSchema"]["required"])
            self.assertTrue(required.issubset(params))
            self.assertTrue(declared.issubset(params))
            resolved[op["id"]] = target

        from uribus.reference_contract import SCHEMA as REF_SCHEMA

        plan = {
            "schema": REF_SCHEMA,
            "kind": "PLAN",
            "ref_id": "ref-plan-001",
            "scope": "tenant:acme/proj:demo",
            "owner_actor": "agent:owner",
            "revision": "a" * 40,
            "digest": "sha256:" + "b" * 64,
            "idempotency_key": "idem-plan-001",
            "vault_tier": "restricted",
            "retention_class": "plan_ephemeral",
            "arguments": {"mode": "dry_run"},
        }
        fn = resolved["validate_reference"]
        assert callable(fn)
        self.assertEqual(fn(plan), plan)

    def test_all_five_output_schemas_are_closed_and_validate_live_outputs(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))
        manifest = _load_strict(MANIFEST_PATH)
        by_id = {op["id"]: op for op in manifest["operations"]}
        self.assertEqual(
            set(by_id),
            {
                "prepare_query",
                "query_request",
                "validate_reference",
                "check_registry_contract",
                "normalize_enterprise_event",
                "build_evidence_metadata_view",
                "correlate_task_attribution",
            },
        )
        for op_id, op in by_id.items():
            out_schema = op["outputSchema"]
            self.assertEqual(out_schema["type"], "object", op_id)
            self.assertIs(out_schema["additionalProperties"], False, op_id)
            self.assertTrue(out_schema.get("required"), op_id)
            self.assertTrue(out_schema.get("properties"), op_id)

        err_types = _validation_error_types()

        from uribus.enterprise_events import normalize_enterprise_event
        from uribus.query import query_paths
        from uribus.query_api import apifit_profile_status, prepare_query, query_request
        from uribus.reference_contract import SCHEMA as REF_SCHEMA
        from uribus.reference_contract import validate_reference
        from uribus.registry_contract import check_registry_contract

        # 1. validate_reference (full + minimal optional fields)
        ref_schema = by_id["validate_reference"]["outputSchema"]
        full_ref = {
            "schema": REF_SCHEMA,
            "kind": "PLAN",
            "ref_id": "ref-plan-001",
            "scope": "tenant:acme/proj:demo",
            "owner_actor": "agent:owner",
            "revision": "a" * 40,
            "digest": "sha256:" + "b" * 64,
            "idempotency_key": "idem-plan-001",
            "vault_tier": "restricted",
            "retention_class": "plan_ephemeral",
            "arguments": {"mode": "dry_run"},
        }
        full_out = validate_reference(full_ref)
        _validate_schema(full_out, ref_schema)
        min_ref = {k: v for k, v in full_ref.items() if k not in ("vault_tier", "arguments")}
        _validate_schema(validate_reference(min_ref), ref_schema)
        with self.assertRaises(err_types):
            _validate_schema({**full_out, "extra": True}, ref_schema)
        with self.assertRaises(err_types):
            _validate_schema({**full_out, "vault_tier": "public"}, ref_schema)

        # 2. check_registry_contract
        reg_schema = by_id["check_registry_contract"]["outputSchema"]
        reg_out = check_registry_contract(
            [
                {
                    "uri": "proc://uritime-uribus/sample/v1",
                    "runtime": "dockuri",
                    "language": "python",
                    "target": "uribus.sample:run",
                    "effects": ["pure"],
                }
            ]
        )
        _validate_schema(reg_out, reg_schema)
        with self.assertRaises(err_types):
            _validate_schema({**reg_out, "extra": True}, reg_schema)

        # 3. normalize_enterprise_event
        ev_schema = by_id["normalize_enterprise_event"]["outputSchema"]
        ev_out = normalize_enterprise_event(
            {
                "channel": "http",
                "event_id": "ev-001",
                "source": "adapter-a",
                "uri": "proc://uritime-uribus/event/v1",
                "urn": "urn:uritime:uribus:ev-001",
                "urt": "urt:v1:2026-12-29T00:00:00Z",
                "scope": "tenant:acme/proj:demo",
            }
        )
        _validate_schema(ev_out, ev_schema)
        with self.assertRaises(err_types):
            _validate_schema({**ev_out, "secrets_checked": False}, ev_schema)
        with self.assertRaises(err_types):
            _validate_schema({**ev_out, "extra": True}, ev_schema)

        # 4. query_request (live query_paths + live query_request when apifit ready)
        qr_schema = by_id["query_request"]["outputSchema"]
        with tempfile.TemporaryDirectory() as tmpdir:
            fp = Path(tmpdir) / "sample.jsonl"
            fp.write_text("", encoding="utf-8")
            qr_out = json.loads(json.dumps(dataclasses.asdict(query_paths([fp], "select * limit 5"))))
            _validate_schema(qr_out, qr_schema)
            qr_full = json.loads(
                json.dumps(
                    dataclasses.asdict(
                        query_paths(
                            [fp],
                            "select event_id, count(*) as c where kind = 'k' order by event_id desc limit 5",
                        )
                    )
                )
            )
            _validate_schema(qr_full, qr_schema)
            with self.assertRaises(err_types):
                _validate_schema({**qr_out, "extra": True}, qr_schema)
            with self.assertRaises(err_types):
                _validate_schema({**qr_out, "engine": "mysql"}, qr_schema)

            apifit_ready = apifit_profile_status()["ready"]
            if apifit_ready:
                live_qr = json.loads(json.dumps(dataclasses.asdict(query_request([fp], {"limit": 5}))))
                _validate_schema(live_qr, qr_schema)

        # 5. prepare_query (live when apifit ready + canonical sample unconditionally)
        pq_schema = by_id["prepare_query"]["outputSchema"]
        sample_pq = {
            "schema": "apifit/fit/v1",
            "contractsSha256": "0" * 64,
            "mode": "adapt",
            "source": "uribus_query",
            "target": "uribus_query",
            "via": "mcp",
            "executed": False,
            "request": {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "uribus_query",
                    "arguments": {"run_id": "run-1", "limit": 5},
                },
            },
            "fields": [{"from": "request/runId", "to": "run_id"}],
            "responseStatus": "unchecked",
        }
        _validate_schema(sample_pq, pq_schema)
        with self.assertRaises(err_types):
            _validate_schema({**sample_pq, "executed": True}, pq_schema)
        with self.assertRaises(err_types):
            _validate_schema({**sample_pq, "extra": True}, pq_schema)
        if apifit_ready:
            _validate_schema(prepare_query({"runId": "run-1", "limit": 5}), pq_schema)

        # 6. build_evidence_metadata_view
        from uribus.evidence_view import build_evidence_metadata_view

        ev_view_schema = by_id["build_evidence_metadata_view"]["outputSchema"]
        ev_view_out = build_evidence_metadata_view(
            [
                {
                    "source_identity": "uritime/uribus",
                    "schema_version": "uritime.uribus.evidence-metadata/v1",
                    "uri_namespace": "proc://uritime-uribus/query-request/v1",
                    "observed_revision": "a" * 40,
                    "scope": "tenant:acme/proj:demo",
                    "qualification_state": "source_tested",
                    "observed_at": "2026-12-30T08:30:00Z",
                    "evidence_digest": "sha256:" + "c" * 64,
                }
            ],
            allowed_scopes=["tenant:acme/proj:demo"],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        _validate_schema(ev_view_out, ev_view_schema)
        self.assertEqual(ev_view_out["status"], "READY")
        with self.assertRaises(err_types):
            _validate_schema({**ev_view_out, "execution_allowed": True}, ev_view_schema)
        with self.assertRaises(err_types):
            _validate_schema({**ev_view_out, "extra": True}, ev_view_schema)

        # 7. correlate_task_attribution (READY and 5-event unbound HOLD)
        from uribus.task_attribution import correlate_task_attribution

        ta_schema = by_id["correlate_task_attribution"]["outputSchema"]
        ta_ready = correlate_task_attribution(
            [
                {
                    "event_id": "evt-001",
                    "scope": "tenant:acme/proj:demo",
                    "proposal_id": "prop-001",
                }
            ],
            [
                {
                    "ticket_id": "ticket-059",
                    "scope": "tenant:acme/proj:demo",
                    "proposal_id": "prop-001",
                }
            ],
            allowed_scopes=["tenant:acme/proj:demo"],
        )
        _validate_schema(ta_ready, ta_schema)
        self.assertEqual(ta_ready["status"], "READY")

        ta_hold = correlate_task_attribution(
            [{"event_id": f"evt-r-{i}", "scope": "tenant:acme/proj:demo"} for i in range(1, 6)],
            [],
            allowed_scopes=["tenant:acme/proj:demo"],
        )
        _validate_schema(ta_hold, ta_schema)
        self.assertEqual(ta_hold["status"], "HOLD")
        self.assertIs(ta_hold["valid"], True)
        self.assertEqual(ta_hold["counts_by_status"]["unbound"], 5)

        with self.assertRaises(err_types):
            _validate_schema({**ta_ready, "heuristic_inference_used": True}, ta_schema)
        with self.assertRaises(err_types):
            _validate_schema({**ta_ready, "extra": True}, ta_schema)

    def test_all_schemas_are_recursively_closed(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        issues: list[str] = []

        def _scan(schema: Any, path: str) -> None:
            if not isinstance(schema, dict):
                return
            raw_type = schema.get("type")
            if isinstance(raw_type, list):
                types = [t for t in raw_type if isinstance(t, str)]
            elif isinstance(raw_type, str):
                types = [raw_type]
            else:
                types = []
            if "object" in types:
                additional = schema.get("additionalProperties")
                typed_map = isinstance(additional, dict) and bool(additional.get("type"))
                if additional is not False and not typed_map:
                    issues.append(f"{path}: open object additionalProperties={additional!r}")
                for prop_name, prop_schema in (schema.get("properties") or {}).items():
                    _scan(prop_schema, f"{path}.properties.{prop_name}")
            if "array" in types:
                items = schema.get("items")
                if not isinstance(items, dict):
                    issues.append(f"{path}: array missing items schema")
                else:
                    _scan(items, f"{path}.items")
            for branch_key in ("anyOf", "oneOf", "allOf"):
                for idx, branch in enumerate(schema.get(branch_key) or []):
                    _scan(branch, f"{path}.{branch_key}[{idx}]")

        for op in manifest["operations"]:
            _scan(op["inputSchema"], f"{op['id']}.inputSchema")
            _scan(op["outputSchema"], f"{op['id']}.outputSchema")

        self.assertEqual(issues, [])

    def test_nested_input_schemas_reject_unknown_keys_where_closed(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        by_id = {op["id"]: op for op in manifest["operations"]}
        err_types = _validation_error_types()

        # prepare_query & query_request reject unknown filter keys
        pq_in = by_id["prepare_query"]["inputSchema"]
        _validate_schema({"arguments": {"runId": "r-1", "limit": 10}}, pq_in)
        with self.assertRaises(err_types):
            _validate_schema({"arguments": {"unknown_filter": "x"}}, pq_in)

        # validate_reference rejects unknown fields
        vr_in = by_id["validate_reference"]["inputSchema"]
        valid_ref = {
            "schema": "uritime.uribus.reference-contract/v1",
            "kind": "PLAN",
            "ref_id": "ref-plan-001",
            "scope": "tenant:acme/proj:demo",
            "owner_actor": "agent:owner",
            "revision": "a" * 40,
            "digest": "sha256:" + "b" * 64,
            "idempotency_key": "idem-plan-001",
            "retention_class": "plan_ephemeral",
        }
        _validate_schema({"ref": valid_ref}, vr_in)
        with self.assertRaises(err_types):
            _validate_schema({"ref": {**valid_ref, "extra": True}}, vr_in)

        # normalize_enterprise_event rejects unknown fields
        ee_in = by_id["normalize_enterprise_event"]["inputSchema"]
        valid_raw = {
            "channel": "http",
            "event_id": "ev-1",
            "source": "adapter-a",
            "uri": "proc://uritime-uribus/event/v1",
            "urn": "urn:uritime:uribus:ev-1",
            "urt": "urt:v1:2026-12-30T00:00:00Z",
            "scope": "tenant:acme/proj:demo",
        }
        _validate_schema({"raw": valid_raw}, ee_in)
        with self.assertRaises(err_types):
            _validate_schema({"raw": {**valid_raw, "unexpected": 1}}, ee_in)

    def test_manifest_contains_no_json_schema_refs(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        forbidden_keys = {"$ref", "$recursiveRef", "$dynamicRef"}
        hits: list[str] = []

        def _walk(node: Any, path: str) -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in forbidden_keys:
                        hits.append(f"{path}.{key}")
                    _walk(value, f"{path}.{key}")
            elif isinstance(node, list):
                for idx, item in enumerate(node):
                    _walk(item, f"{path}[{idx}]")

        _walk(manifest, "$")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
