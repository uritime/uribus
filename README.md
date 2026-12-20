# URI Bus

Pakiet `uribus` udostępnia runtime URI Bus z URTLog pod importem `uribus`.
Instrukcja instalacji i przykład są częścią dokumentacji wydania.

## Dokumentacja

- [Użycie i instalacja](docs/usage.md) — pierwsza operacja `UriBus`, idempotencja, zakres i granice SDK.
- [Strumienie rekordów, SQL i TUI](docs/information/uribus.md) — formaty JSONL, parser zapytań, widok TUI i CLI.
- [API publiczne](docs/usage.md) — re-eksport runtime URTLog (`UriBus`, `UrtLogStore`, `UrtEventRecord`, ...) oraz moduły odczytu.

## Szybki start

```bash
python -m pip install .
uribus --version
```

```python
from contextlib import closing
from uribus import UriBus, UrtLogStore

with closing(UrtLogStore(".uribus-state")) as store, closing(UriBus(store)) as bus:
    bus.register_handler("proc://example/ping/run", lambda args, env: {"ok": True}, allowed_roles=("reader",))
    receipt = bus.call("proc://example/ping/run", {}, actor="demo", roles=("reader",), idempotency_key="ping-1")
    print(receipt["result"])
```

## Historia uruchomień CoTutorial przez ApiFit

Aplikacja wybiera lokalne pliki `*.uribus.jsonl`. Klient przekazuje filtry.
Poniższy przykład wymaga Pythona 3.11 lub nowszego i opcjonalnego
`apifit==0.4.1`. Zastąp ścieżkę i identyfikator wartościami z własnego uruchomienia.

```python
from pathlib import Path
from uribus.query_api import prepare_query, query_request

filters = {
    "query": "select event_id, status",
    "runId": "run-1",
    "limit": 10,
}
plan = prepare_query(filters)
assert plan["executed"] is False
print(plan["request"]["params"]["arguments"])

result = query_request([Path("demo.uribus.jsonl")], filters)
print(result.rows)
```

`prepare_query` przygotowuje wywołanie MCP `uribus_query` i zamienia
`query` na `sql` oraz `runId` na `run_id`. Dopiero `query_request` czyta
pliki. Adapter obsługuje podzbiór `SELECT` i zwraca najwyżej 1000 wierszy.
Jeśli zapytanie określa niższy `LIMIT`, obowiązuje niższy limit, także zero.
Klient nie może wybrać ścieżki ani silnika bazy danych w filtrach.
