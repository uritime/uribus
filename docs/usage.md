# URI Bus dla projektów Python

`uritime-uribus` udostępnia publiczny import `uribus`. Klasa `uribus.UriBus`
i typy protokołu pochodzą bezpośrednio z URTLog. Aplikacja rejestruje własne
operacje, a runtime zapisuje powiązane zdarzenia PLAN i LOG w `UrtLogStore`.
Dotychczasowy import `urtlog.UriBus` wskazuje na tę samą klasę.

## Instalacja

Pakiet wymaga Pythona 3.11 lub nowszego oraz Gita. Z katalogu zawierającego
`pyproject.toml` można zainstalować go w bieżącym środowisku:

```bash
python -m pip install .
```

W innym projekcie lokalnym wpis `uritime-uribus @ file:///absolutna/sciezka/do/uribus`
w `project.dependencies` może wskazywać katalog zawierający `pyproject.toml`.
Zapis zależności w projekcie współdzielonym może wskazać pełny SHA w Git po
opublikowaniu repozytorium.

Metadane pakietu wskazują konkretną rewizję publicznego repozytorium URTLog.
Instalator pobiera ją przez HTTPS. Jeżeli aplikacja ma już własny pin
`uritime-urtlog`, użyj tej samej rewizji w obu zależnościach.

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

W rewizji URTLog użytej przez `uritime-uribus` 0.1.0 potwierdziliśmy dwie granice:

- Po restarcie odczyt pokwitowania obejmuje 500 ostatnich zdarzeń URI Bus.
  Po dopisaniu 498 zdarzeń powtórzenie zwróciło to samo pokwitowanie. Po dopisaniu
  500 zdarzeń powtórzenie ponownie uruchomiło handler i zapisało nowe pokwitowanie.
- Dwie instancje `UriBus` korzystające z tego samego magazynu wykonały równoległe
  wywołania z identycznym kluczem osobno. Powstały dwie pary PLAN i LOG.

Operacje zmieniające stan, które wymagają deduplikacji między instancjami lub po
restarcie z dłuższą historią, muszą rozliczać powtórzenia w swoim systemie zapisu.
