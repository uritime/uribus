import importlib
import unittest
from contextlib import closing
from tempfile import TemporaryDirectory

import uribus
import urtlog
from uribus import URIBUS_SCHEMA, UriBus, UrtLogStore


class PublicApiTest(unittest.TestCase):
    def test_exports_share_the_urtlog_implementation(self):
        for name in uribus.__all__:
            with self.subTest(name=name):
                self.assertIs(getattr(uribus, name), getattr(urtlog, name))

    def test_plan_log_and_replay_after_reopening_the_store(self):
        executions = []
        uri = "proc://example/records/count"
        call_options = {"actor": "user:test", "idempotency_key": "count-1"}

        with TemporaryDirectory() as state:
            with closing(UrtLogStore(state)) as store, closing(UriBus(store)) as bus:
                def count(arguments, envelope):
                    plan = store.get_record(envelope.causation_id)
                    executions.append(plan.kind if plan else None)
                    return {"count": len(arguments["items"])}

                bus.register_handler(uri, count)
                receipt = bus.call(uri, {"items": ["a", "b"]}, **call_options)
                log = store.get_record(receipt["log_event_id"])
                self.assertEqual(receipt["schema"], URIBUS_SCHEMA)
                self.assertEqual(receipt["status"], "succeeded")
                self.assertEqual(receipt["result"], {"count": 2})
                self.assertEqual(executions, ["intent"])
                self.assertEqual(log.kind, "log")
                self.assertEqual(log.causation_id, receipt["plan_event_id"])
                self.assertEqual(log.run_id, receipt["command_id"])

            with closing(UrtLogStore(state)) as store, closing(UriBus(store)) as bus:
                # Re-authorize the handler after reopening the store per BUS-02.
                bus.register_handler(uri, count)
                replay = bus.call(uri, {"items": ["a", "b"]}, **call_options)
                self.assertTrue(replay["replayed"])
                self.assertEqual(replay["log_event_id"], receipt["log_event_id"])
                self.assertEqual(replay["result"], receipt["result"])
                self.assertEqual(executions, ["intent"])

    def test_replay_after_reopening_without_handler_fails_closed(self):
        uri = "proc://example/records/count"
        call_options = {"actor": "user:test", "idempotency_key": "count-fail-closed-1"}

        with TemporaryDirectory() as state:
            with closing(UrtLogStore(state)) as store, closing(UriBus(store)) as bus:
                bus.register_handler(uri, lambda args, _env: {"count": len(args["items"])})
                receipt = bus.call(uri, {"items": ["a"]}, **call_options)
                self.assertEqual(receipt["status"], "succeeded")

            with closing(UrtLogStore(state)) as store, closing(UriBus(store)) as bus:
                with self.assertRaises(urtlog.UriBusNotFoundError):
                    bus.call(uri, {"items": ["a"]}, **call_options)

    def test_additive_module_surfaces_resolve_lazily_without_mutating_all(self):
        original_all = list(uribus.__all__)
        for name in uribus.ADDITIVE_MODULES:
            with self.subTest(module=name):
                self.assertNotIn(name, {"URIBUS_SCHEMA"} & set(original_all))
                self.assertIs(getattr(uribus, name), importlib.import_module(f"uribus.{name}"))
                self.assertIn(name, dir(uribus))
        self.assertEqual(uribus.__all__, original_all)
        with self.assertRaises(AttributeError):
            _ = uribus.nonexistent_module_surface
