---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "pilot-2n-delivery",
  "kind": "information",
  "version": 1,
  "title": "Dostarczanie URI Bus między 2 węzłami: ACK, deduplikacja i wspólne correlation ID (PILOT-2N-03, PLF-44699)",
  "status": "draft",
  "owner": "uritime/uribus",
  "scope": "repository",
  "created": "2027-01-02",
  "updated": "2027-01-02",
  "review_after": "2027-02-02",
  "source_revision": "3cf02e9e964bce6a049826583c7bf1e00064b2bb",
  "affected_repositories": [
    "uritime/uribus",
    "uritime/urtlog",
    "uritime/urireactor"
  ],
  "evidence": [
    "https://github.com/uritime/uribus/issues/79",
    "https://github.com/uritime/uribus/issues/73",
    "https://github.com/uritime/urireactor/pull/195",
    "https://github.com/uritime/urtlog/pull/371",
    "https://github.com/tellmesh/uri2flow/pull/10"
  ]
}
---

# Informacja: Dostarczanie URI Bus między 2 węzłami (`PLF-44699`)

<!-- docs:section purpose -->
## Cel

Zweryfikowanie i domknięcie kontraktu dostarczania `URI Bus` między dwoma węzłami (`nvidia` → `heyasa-mini-pc`) — wspólne `correlation_id`, jawny `ACK`, idempotentna deduplikacja oraz twarde rozróżnienie braku `ACK` od sukcesu — **bez tworzenia nowego protokołu transportowego**, w oparciu o `PLF-26016` ([uritime/uribus#73](https://github.com/uritime/uribus/issues/73)).

Powiązany ticket: `PLF-44699` (`PILOT-2N-03`, [uritime/uribus#79](https://github.com/uritime/uribus/issues/79)).

<!-- docs:section scope -->
## Zakres

- Nowy addytywny moduł `src/uribus/pilot_delivery.py` (`DeliveryRequest`, `DeliveryAck`, `PilotNodeSender`, `PilotNodeReceiver`, `LoopbackDeliveryServer`, `send_over_loopback`).
- Rejestracja `"pilot_delivery"` wyłącznie w `ADDITIVE_MODULES` w `src/uribus/__init__.py` (powierzchnia `__all__` pozostaje identyczna z `urtlog`).
- Samowystarczalne testy izolowane i dwuprocesowy test loopback (`127.0.0.1:0`) w `tests/test_pilot_2n_delivery.py`.
- Zero operacji na żywym węźle `heyasa-mini-pc`.

<!-- docs:section evidence -->
## Dowody

- `PLF-26016` ([uritime/uribus#73](https://github.com/uritime/uribus/issues/73)): identyfikatory zadań i odpowiedzi.
- `PLF-44696` ([uritime/urireactor#195](https://github.com/uritime/urireactor/pull/195)): kontrakt `pilot-2n`.
- `PLF-44697` ([uritime/urtlog#371](https://github.com/uritime/urtlog/pull/371)): pasywny readback łączności węzła `heyasa-mini-pc`.
- `PLF-44698` ([tellmesh/uri2flow#10](https://github.com/tellmesh/uri2flow/pull/10)): dynamiczna projekcja z manifestów Registry.
- Ponownie użyte komponenty repozytorium: `UrtLogStore`, `UriBus`, `DeadLetterQueue` (`src/uribus/delivery.py`) oraz `validate_loopback_api_url` (`src/uribus/live_client.py`).

<!-- docs:section content -->
## Treść

### 1. Identyfikatory żądania i potwierdzenia

- `DeliveryRequest` wymaga niepustych, pozbawionych białych znaków `request_id`, `correlation_id`, `idempotency_key`, `source_node != target_node`, poprawnego `uri` ze schematem oraz braku zakazanych kluczy sekretów w `arguments`. Kanoniczny `payload_digest` ma postać `sha256:<hex>`.
- `DeliveryAck` rozróżnia wyłącznie trzy stany: `acknowledged`, `duplicate` i `unacknowledged`. Dla `unacknowledged` wymagane jest `acknowledged=False`; dla `acknowledged` i `duplicate` wymagane są `acknowledged=True`, niepusty `ack_id`, `sha256:` `response_digest` oraz `execution_count >= 1`. Każdy `ACK` zachowuje `production_gate="HOLD"` i `execution_authority=False`.

### 2. Deduplikacja, konflikty i brak `ACK`

- `PilotNodeReceiver` utrwala potwierdzone dostarczenia w SQLite (`pilot_delivery_acks.sqlite3`, tryb WAL) w katalogu `store.state_dir` powiązanym z dziennikiem `UrtLogStore` / `UriBus`:
  - powtórzenie tego samego `idempotency_key` z identycznym `request_id`, `correlation_id` i `payload_digest` (również po restarcie magazynu) zwraca `status="duplicate"` bez ponownego wywołania handlera;
  - powtórzenie `idempotency_key` z innym żądaniem lub ładunkiem rzuca `DeliveryConflictError` (fail-closed).
- `PilotNodeSender` rejestruje wysłanie, sprawdza tożsamość `ACK` oraz `acknowledged is True`; brak odpowiedzi, błąd HTTP (`503`), niezgodność identyfikatorów lub symulowana utrata `ACK` zwracają `unacknowledged` i trafiają do `DeadLetterQueue` — **nigdy nie są raportowane jako sukces**.
- `send_over_loopback` wymusza adres pętli zwrotnej przez istniejące `validate_loopback_api_url` i odrzuca adresy nie-loopback.

<!-- docs:section limitations -->
## Ograniczenia

- Wszystkie testy wykonano wyłącznie na tymczasowych, izolowanych magazynach oraz na lokalnym `127.0.0.1:0` (`multiprocessing`).
- Nie wykonywano żadnych połączeń z węzłem `heyasa-mini-pc` ani nie zmieniano usług `systemd`.
- Bramki pozostają niezmienione: `production_gate: HOLD`, `wellmanifest_conformance: INCOMPLETE`, `distributed_services: UNKNOWN`, `authority: false`.
- Wcześniejsze ustalenie `DOCS_ADOPTION` (brak `.governance/docs.json`) wykracza poza zakres tego ticketu.

<!-- docs:section next_actions -->
## Następne kroki

1. Zweryfikować i scalić niniejszy PR w `uritime/uribus` przez niezależnego Validatora (`onedev/local-verify`).
2. Przejść do `PLF-44700` (`PILOT-2N-04`, `uritime/urtlog`), aby zweryfikować rozliczanie zdarzeń i odtwarzanie projekcji po przerwaniu.
3. Pozostawić `PLF-44701` (`PILOT-2N-05`, bramka `h3`) wstrzymany do ukończenia `03–04` i przywrócenia łączności `heyasa-mini-pc`.
