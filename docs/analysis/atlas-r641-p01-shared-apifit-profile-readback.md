---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "atlas-r641-p01-shared-apifit-profile-readback",
  "kind": "analysis",
  "version": 1,
  "title": "Atlas r6.41 P01: shared offline URI Bus + ApiFit profile (0 skipped) and cross-repo readback",
  "status": "proposed",
  "owner": "uritime/uribus",
  "scope": "repository",
  "created": "2026-12-28",
  "updated": "2026-12-28",
  "review_after": "2027-03-28",
  "source_revision": "f2ecb5d7288c9a3cc3f78ae9179edca2945c774c",
  "affected_repositories": [
    "uritime/uribus",
    "cotutorial/cotutorial",
    "semcod/apifit",
    "uritime/urireactor",
    "prototypowanie/fabless",
    "anonflow-com/anonflow-handoff"
  ],
  "evidence": [
    "repo://docs/analysis/atlas-r641-p01-shared-apifit-profile-readback.json",
    "repo://tests/apifit/run_shared_profile.py",
    "repo://tests/test_apifit_shared_profile.py",
    "https://github.com/uritime/uribus/pull/59",
    "https://github.com/cotutorial/cotutorial/pull/355",
    "https://github.com/cotutorial/cotutorial/pull/356",
    "https://github.com/semcod/apifit/pull/42",
    "https://github.com/uritime/urireactor/pull/56",
    "https://github.com/prototypowanie/fabless/pull/34",
    "https://github.com/prototypowanie/fabless/pull/36",
    "https://github.com/anonflow-com/anonflow-handoff/pull/13",
    "https://github.com/anonflow-com/anonflow-handoff/pull/14"
  ]
}
---

# Atlas r6.41 P01 — wspólny profil offline URI Bus + ApiFit (`0 skipped`) i odczyt międzyrepozytoryjny

<!-- docs:section question -->
## Question
Czy `uritime/uribus` może uruchamiać pełny zestaw testów wraz z `8` opcjonalnymi testami `tests/test_query_api.py` w jednym, powtarzalnym profilu offline (`urtlog` + `apifit` + `jsonschema`) z wynikiem **`0 skipped`**, bez hardkodowania ścieżek lokalnych i bez naruszania domyślnego CI bez prywatnego pakietu `apifit`?

<!-- docs:section scope -->
## Scope
Zakres `ticket-051` w `uritime/uribus @ f2ecb5d7288c9a3cc3f78ae9179edca2945c774c` (`P01` z Atlasu r6.41):
- Nowy runner fail-closed: `tests/apifit/run_shared_profile.py` (wyłącznie stdlib, bez ścieżek hosta, jawne argumenty CLI lub zmienne środowiskowe `URIBUS_APIFIT_SRC` i `URIBUS_APIFIT_SITE_PACKAGES`).
- Testy jednostkowe runnera: `tests/test_apifit_shared_profile.py` (działają bez `apifit` i z `apifit`, `0` dodatkowych pominięć w CI).
- Ten raport analityczny wraz z załącznikiem JSON oraz indeks w `docs/README.md`.

**0 nowych kanonicznych ID Atlasu.** `executionAuthority: false`, `acceptanceGranted: false`, `autoImport: false`, `productionGate: HOLD`. Równoległy `uritime/uribus` `ticket-050` (`pyproject.toml`, `src/uribus/query_api.py`, `tests/test_query_api.py`) oraz `dockuri/willapx` (`P02`, aktywny lease `ticket-230` i `atlas-r641-f0`) pozostały nietknięte.

<!-- docs:section method -->
## Method
1. Uruchomiono pełny pakiet `tests/` przez `tests/apifit/run_shared_profile.py --full --disable-governance-plugin` z jawnymi ścieżkami runtime `--apifit-src` (`apifit 0.4.1`) oraz `--extra-site` (`jsonschema 4.26.0`), wymuszając `skipped == 0`, `failed == 0`, `errors == 0` oraz dostępność powierzchni `surfaces.apifit.available == true` w `uribus.interface_parity.check_query_parity`.
2. Uruchomiono domyślny profil CI bez `apifit` (`PYTHONPATH=src pytest -q -ra -p no:cacheprovider -p no:wellmanifest_governance tests`), aby potwierdzić brak regresji i zachowanie dokładnie `8` opcjonalnych pominięć.
3. Uruchomiono `tests/apifit/run_shared_profile.py --probe-only` bez `apifit`, weryfikując zachowanie fail-closed (`exit code 2`).
4. Zweryfikowano zachowanie dokładnego `parse_float=Decimal` na 28-znakowym ciągu liczbowym `12345678901234567890.12345678`.
5. Wykonano odczyt `git log -1` oraz `gh pr view` dla repozytoriów z Atlasu r6.41 `P01–P05`.

<!-- docs:section evidence -->
## Evidence
- Załącznik maszynowy: [atlas-r641-p01-shared-apifit-profile-readback.json](atlas-r641-p01-shared-apifit-profile-readback.json).
- Wspólny profil offline (`--full`): **`209 passed, 0 skipped, 0 failed, 0 errors, 39 subtests passed`**, `zero_skip_ok: true`, `apifit_surface_available: true`, `exit code: 0`.
- Domyślny profil CI (bez `apifit`): **`201 passed, 8 skipped, 0 failed, 39 subtests passed`** (`12.80s`; wyłącznie `tests/test_query_api.py:63` oraz `tests/test_query_api.py:82`).
- Sonda `--probe-only` bez `apifit`: **`exit code: 2`**, `ready: false`, `missing_modules: ["apifit", "apifit.engine", "apifit.mapping", "jsonschema"]`.
- Kontrola `parse_float=Decimal`: `Decimal('12345678901234567890.12345678')` (`exact: true`).

<!-- docs:section facts -->
## Facts
| Repozytorium | Aktualny stan / PR | Klasyfikacja dowodu | Uwagi |
| --- | --- | --- | --- |
| `uritime/uribus` | `f2ecb5d` (`#59`) + `ticket-051` | `autonomous-validator-proof` (`#59`) | Wspólny profil offline: `209 passed, 0 skipped`; `ticket-050` rozłączny i nietknięty |
| `cotutorial/cotutorial` | `4eb6fdb` (`#355`, `#356`) | `#355`: `manual-owner-override`; `#356`: `autonomous-validator-proof` | Node BigInt > 2^53 scalony; żywe sesje modeli `B5` nadal `NOT_RUN` |
| `semcod/apifit` | `e854003` (`#42`) | `autonomous-validator-proof` | Zgodność offline `7/7` potwierdzona |
| `uritime/urireactor` | `ebb3f52` (local `main`), `#56` `0bcdb1a` | `manual-owner-override` (merge actor `tom-sapletta-com`) | `48/48` czystych slotów; 24h soak i wykonanie `HOLD / NOT_RUN` |
| `prototypowanie/fabless` | `0bd882a`, `#34` `85486e3`, `#36` `c905abb` | `autonomous-validator-proof` (`#34`, `#36`) | `ticket-016` i produkcja pozostają `HOLD` |
| `anonflow-com/anonflow-handoff` | `7ee5dbf` (`#13`, `#14`) | `autonomous-validator-proof` | Poprawka `#14` niepowtarzana; rzeczywista wymiana `HOLD` |

<!-- docs:section hypotheses -->
## Hypotheses
- Oddzielenie jawnych ścieżek runtime (`--apifit-src`, `--extra-site` / zmienne środowiskowe) od repozytorium zamyka lukę Atlasu r6.41 `P01` („wspólny profil URI Bus dla 8 skip”) bez wprowadzania ścieżek lokalnych i bez łamania kompatybilności z GitHub Actions.

<!-- docs:section limitations -->
## Limitations
- W badanym środowisku metadane zainstalowanej dystrybucji w `.venv` zgłaszały `uribus 0.2.0` (kod źródłowy z `src/` oraz `pyproject.toml` odpowiadają `0.3.0`).
- `uritime-urtlog` `0.4.3`, `apifit` `0.4.1`, `jsonschema` `4.26.0` zostały zweryfikowane wyłącznie w lokalnym profilu offline.
- Żywe sesje wielomodelowe `B5`, 24-godzinny soak Reactora, `fabless ticket-016`, rzeczywista wymiana AnonFlow oraz produkcja pozostają **`NOT_RUN` / `HOLD`**.

<!-- docs:section recommendations -->
## Recommendations
1. Używać `tests/apifit/run_shared_profile.py --full` w odbiorach lokalnych i środowiskach współdzielonych z dostępnym pakietem `apifit`, wymagając `zero_skip_ok: true`.
2. Pozostawić `dockuri/willapx` (`P02`) dla aktywnego właściciela `ticket-230` / `atlas-r641-f0` i zachować rozdzielenie dowodów `autonomous-validator-proof` od `manual-owner-override`.
