# Enterprise and I/O events

`uribus.enterprise_events` turns an event from an adapter (ERP or CRM, MQTT, HTTP, speech or text
recognition, BLE or USB, file, device) into an ordinary URI Bus record. It adds no bus or store and
never controls a device.

```python
from pathlib import Path

from uribus.enterprise_events import EventReplayGuard, build_enterprise_record
from uribus.records import read_records, write_jsonl

raw = {"channel": "mqtt", "event_id": "42", "source": "adapter:mqtt", "scope": "tenant:acme",
       "uri": "mqtt://broker/line-1/state", "urn": "urn:acme:line:1",
       "urt": "urt:v1:instant:2026-12-24T09:00:00Z", "metadata": {"state": "ready"}}

stream = Path("events.jsonl")
guard = EventReplayGuard()
guard.restore(read_records([stream]) if stream.exists() else [])
event, replayed = guard.accept(raw)
if not replayed:
    write_jsonl(stream, [build_enterprise_record(raw, actor="adapter:mqtt")], append=True)
# Acknowledge the message to the broker only here, after the write.
```

## Rules

- The identity is `scope`, `source` and the producer's `event_id`. Two producers may use the same number.
- The same event again is a replay. The same number with other content raises `EnterpriseEventConflict`.
- A correction is a new event with its own number and `corrects` set to the earlier `event_id` of the
  same source and scope. The earlier event stays unchanged.
- Unknown fields, values that are not JSON and values that look like credentials are refused. The
  credential check is a safety net, not proof that nothing leaked.

## Limits

- The guard keeps its state in memory. `restore` rebuilds it from the stream and stops at a damaged event.
- One process should write a stream. Two writers can both append the same event; its record has the same
  `event_id`, and `restore` counts it once.
- After a crash between the write and the acknowledgement the broker sends the event again, and it is a replay.
  This prevents a second record. An effect outside the stream needs its own idempotency.
- Schema `v2` has another identity than `v1` and refuses the `idempotency_key` chosen by a producer.
