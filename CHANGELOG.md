# Historia zmian

## 0.2.0 (2026-12-18)

Naprawione:

- `uribus tui` uruchamia się, odświeża widok i przewija tabelę za zaznaczeniem.
- Zapytania SQL i filtr `--text` znajdują znaki spoza ASCII. `--text` traktuje `%` i `_` dosłownie.
- Alias kolumny w cudzysłowie nie może zmienić treści zapytania SQLite.
- `--sort -urt_at` działa w poleceniu uruchomionym z powłoki.
- Wzorzec ścieżki może zawierać `*` także w nazwie katalogu.
- `write_jsonl` nie niszczy strumienia, gdy odrzuci rekord.
- `uribus call` zgłasza brak połączenia jednym komunikatem.

Dodane:

- Polecenia `uribus audit`, `uribus call` i `uribus scope`.
- Opcje `--tenant`, `--idempotency-key` i `--plan-only` w `uribus call`.
- Moduły `uribus.fluctuations`, `uribus.live_client` i `uribus.query_api`.

Zmienione:

- Ujemny albo ułamkowy `LIMIT` jest błędem.
- Odczyt tolerancyjny pomija niedokończoną ostatnią linię JSONL.

## 0.1.0

Pierwsze wydanie pakietu URI Bus.
