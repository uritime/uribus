# URI Bus

Pakiet `uribus` udostępnia runtime URI Bus z URTLog pod importem `uribus`.
Instrukcja instalacji i przykład są częścią dokumentacji wydania.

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
