# URI Bus dla projektów Python

`uribus` udostępnia publiczny import `uribus`. Klasa `uribus.UriBus`
i typy protokołu pochodzą bezpośrednio z URTLog. Aplikacja rejestruje własne
operacje, a runtime zapisuje powiązane zdarzenia PLAN i LOG w `UrtLogStore`.
Dotychczasowy import `urtlog.UriBus` wskazuje na tę samą klasę.

## Instalacja

Pakiet wymaga Pythona 3.11 lub nowszego. Z PyPI można zainstalować go poleceniem:

```bash
python -m pip install uribus
```

Z katalogu zawierającego `pyproject.toml` można zainstalować go lokalnie:

```bash
python -m pip install .
```

W innym projekcie lokalnym wpis `uribus @ file:///absolutna/sciezka/do/uribus`
w `project.dependencies` może wskazywać katalog zawierający `pyproject.toml`.

Metadane pakietu wskazują `uritime-urtlog>=0.4.3` z PyPI. Jeżeli aplikacja
ma już własny pin `uritime-urtlog`, użyj zgodnej wersji `>=0.4.3`.

## Pierwsza operacja

```python
from contextlib import closing

from uribus import UriBus, UrtLogStore

uri = "proc://example/records/count"


def count_records(arguments, envelope):
    return {"count": len(arguments["items"])}


with closing(UrtLogStore(".uribus-state")) as store, closing(UriBus(store)) as bus:
    bus.register_handler(uri, count_records, allowed_roles=("reader",))
    receipt = bus.call(
        uri,
        {"items": ["A", "B"]},
        actor="demo:local",
        roles=("reader",),
        idempotency_key="demo-count-1",
    )
    print(receipt["result"], receipt["plan_event_id"], receipt["log_event_id"])
```

Jeśli operacja otrzymuje dane wrażliwe, aplikacja powinna przekazywać w argumentach
referencje URN. Runtime zapisuje przekazane argumenty w zdarzeniu PLAN. Wynik można
zapisać w `UrnVault` przez handler z `store_result_in_vault=True` i skonfigurowany
magazyn `vault=`. W aplikacji udostępnianej przez sieć tożsamość `actor` i role
wyznacza warstwa uwierzytelnienia przed wywołaniem `bus.call`.

## Zakres idempotencji

W próbie HTTP 12 równoległych wywołań z tym samym kluczem obsłużyła jedna
instancja `UriBus`. Powstała jedna para PLAN i LOG, a ponowienie po restarcie
zwróciło te same identyfikatory.

W wersji `uribus` 0.1.0 (z `uritime-urtlog>=0.4.3`) potwierdziliśmy dwie granice:

- Po restarcie odczyt pokwitowania obejmuje 500 ostatnich zdarzeń URI Bus.
  Po dopisaniu 498 zdarzeń powtórzenie zwróciło to samo pokwitowanie. Po dopisaniu
  500 zdarzeń powtórzenie ponownie uruchomiło handler i zapisało nowe pokwitowanie.
- Dwie instancje `UriBus` korzystające z tego samego magazynu wykonały równoległe
  wywołania z identycznym kluczem osobno. Powstały dwie pary PLAN i LOG.

Operacje zmieniające stan, które wymagają deduplikacji między instancjami lub po
restarcie z dłuższą historią, muszą rozliczać powtórzenia w swoim systemie zapisu.

## Record streams, SQL query and TUI

The package also reads append-only JSONL streams without moving the URTLog
runtime. The reader accepts both `uritime.urtlog.record/v2` (existing
producers) and `uritime.uribus.record/v1` (new writers). The writer emits v1
and keeps every existing field, so adoption is reversible.

```python
from uribus.records import read_records, write_jsonl, record_index
from uribus.query import query_paths, format_rows

records = read_records(["~/.config/cotutorial/runs/*.uribus.jsonl"])
print(record_index(records)["by_run"])

result = query_paths(
    ["~/.config/cotutorial/runs/*.uribus.jsonl"],
    "select kind, count(*) as n from records where status = 'failed' group by kind order by n desc",
)
print(format_rows(result.rows, "table"))
```

The SQL subset is `select ... from ... where ... group by ... order by ...
limit ...` with `= != > >= < <=`, `[not] in`, `[not] like`, `is [not] null`, `and/or/not`,
`now() - interval 24 hour`, and `since`/`until`. `urt_at`, `at`, `time` and
`timestamp` compare as UTC microseconds; dotted paths such as
`metadata.step_id` resolve through the record JSON. Aggregates `count`, `min`,
`max`, `sum` and `avg` are available. `limit` takes a non-negative integer, and
intervals accept fractions and the short units `sec` and `min`. The `--text`
filter matches its value literally and ignores letter case, also outside ASCII. The only enforced engine is
`sqlite`; `duckdb` and `clickhouse` are accepted as reserved seam values and
fail closed with a clear message in this build.

### CLI

```bash
uribus query "select event_id, status from records order by urt_at desc limit 20" \
  --path ~/.config/cotutorial/runs --format table
uribus query "select kind, count(*) as n from records group by kind" \
  --path run.uribus.jsonl --jsonl
uribus tui --path ~/.config/cotutorial/runs --group-by-run
```

`URIBUS_RECORD_PATH` supplies default paths (separated by the platform path
separator). `--stdin` reads JSONL from standard input. Output formats are
`table`, `json`, `jsonl` and `csv`; `--json`/`--jsonl` are stable aliases.
Errors go to standard error with exit code 2.

`uribus call` invokes one procedure of a UriBus service on the loopback
interface. `--tenant`, `--idempotency-key` and `--plan-only` set the matching
fields of the call request:

```bash
uribus call proc://example/records/count --arg-json '{"items": ["A", "B"]}' \
  --idempotency-key demo-count-1
```

### Writing and tailing streams

`write_jsonl` validates the whole batch before it opens the file. A rejected
record raises `RecordError` and leaves the existing stream unchanged. When the
last line has no line ending, an append starts on a new line.

`read_records(..., strict=False)`, `uribus audit` and the TUI skip an invalid
last line without a line ending, because its producer can still be writing it.
Strict reads and `uribus query` report that line as an error.

### TUI

`uribus.tui.TuiState` is headless: it owns filtering, sorting, grouping by
run, selection, detail and export. `run_tui` is a thin curses adapter with a
live tail reload, filter prompt, sort cycling/prompt, group toggle, plan view,
detail pane and export. Each reload expands the given directories and globs
again, so new run files appear. The table scrolls with the selection. Controls: `j/k` move, `/` filter, `s` sort, `o` sort
prompt, `g` top, `G` bottom, `R` group by run, `p` plan view (`template ->
intent -> log`), `Enter` detail, `e` export, `r` reload, `q` quit.

## Zmiany w wersji 0.2.0

- `uribus tui` uruchamia się i odświeża widok. W wersji 0.1.0 kończył pracę błędem
  `UnboundLocalError` zaraz po starcie.
- Zapytania SQL i filtr `--text` znajdują polskie znaki. Filtr `--text` traktuje
  `%` i `_` dosłownie.
- `--sort -urt_at` działa w poleceniu uruchomionym z powłoki.
- Alias kolumny w cudzysłowie nie może zmienić treści zapytania SQLite.
- Wzorzec ścieżki może zawierać `*` także w nazwie katalogu.
- `write_jsonl` nie niszczy strumienia, gdy odrzuci rekord.
- `uribus call` zgłasza brak połączenia jednym komunikatem i przyjmuje `--tenant`,
  `--idempotency-key` oraz `--plan-only`.
- Dodano polecenia `uribus audit`, `uribus call` i `uribus scope`, moduły
  `uribus.fluctuations` i `uribus.live_client` oraz adapter `uribus.query_api`.
- Ujemny albo ułamkowy `LIMIT` jest teraz błędem. Wcześniej ujemny limit
  z opcji `--limit` zwracał wszystkie wiersze, a ułamek był obcinany.
