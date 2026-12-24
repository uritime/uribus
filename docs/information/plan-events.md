# Plan events: priority, gaps and evidence

`uribus.plan_events` describes changes of a plan as ordinary URI Bus records. It adds
no bus, store or cursor: write with `records.write_jsonl` and read pages with
`subscriptions.DurableSubscriptionStore`.

```python
from uribus.plan_events import PlanProjection, build_plan_event
from uribus.records import read_records, write_jsonl
from uribus.subscriptions import DurableSubscriptionStore

scope = "scope://github.com/uritime/uribus"
write_jsonl("plan.jsonl", [build_plan_event(
    "plan.priority.changed", scope=scope, subject="urn:example:task:1", actor="urn:example:agent:1",
    idempotency_key="change-1", data={"priority": "high", "revision": 0})])

plan = PlanProjection(scope)
with DurableSubscriptionStore("cursors.sqlite") as cursors:
    cursors.register("projector", "plan")
    while page := cursors.fetch("projector", "plan", read_records(["plan.jsonl"]), limit=100):
        outcomes = [plan.apply(record) for record in page]
        cursors.ack("projector", "plan", cursors.cursor("projector", "plan").delivered_position)
```

| Event | `data` |
| --- | --- |
| `plan.priority.changed` | `priority` (`critical`, `high`, `normal`, `low`), `revision` |
| `plan.gap.opened` | `context`, `criterion` |
| `plan.evidence.recorded` | `gap`, `context`, `criterion`, `source_revision`, `digest`, `result`, `verified_by` |
| `plan.gap.resolved`, `plan.gap.reopened` | `evidence`, `source_revision`, `revision` |

## Rules

- `revision` is the number of changes accepted so far: 0 for a task without a priority
  change, 1 for a gap that was just opened. A change with another number is rejected.
- A gap closes only with later evidence for the same gap, context, criterion and source
  revision and the result `met`. It reopens with `not_met` or `invalidated`.
- The event id follows from the scope and `idempotency_key`. The same event again is a
  `duplicate`; the same key with other content is rejected.
- A rejected event changes nothing. `apply` returns the reason, so the reader can report it.
- Payloads are closed. Text is one line of at most 400 characters, and values that look
  like credentials are refused. The check is a safety net, not proof that nothing leaked.

## Limits

The projection lives in memory. The cursor remembers what was read, not the state, so
after a restart rebuild the projection from the start of the stream or store it together
with the acknowledged position. Nobody is authenticated here: `actor` and `verified_by`
are statements by whoever may write to the stream. Gap identifiers follow
`wellmanifest/urg`; gap files in repositories follow DOCS-014 in `wellmanifest/docs`.
