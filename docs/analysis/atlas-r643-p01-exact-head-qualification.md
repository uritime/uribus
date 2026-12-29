---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "atlas-r643-p01-exact-head-qualification",
  "kind": "analysis",
  "version": 1,
  "title": "Atlas r6.43 P01: exact-head URI Bus + ApiFit qualification, Planfile #675 receipt and cross-repo readback",
  "status": "proposed",
  "owner": "uritime/uribus",
  "scope": "repository",
  "created": "2026-12-29",
  "updated": "2026-12-29",
  "review_after": "2027-03-29",
  "source_revision": "fd789c11eac8e50ad296f93835585af5424fd0e5",
  "affected_repositories": [
    "uritime/uribus",
    "semcod/planfile",
    "cotutorial/cotutorial",
    "tellmesh/uri2flow",
    "semcod/apifit",
    "prototypowanie/fabless",
    "uritime/urireactor",
    "anonflow-com/anonflow-handoff"
  ],
  "evidence": [
    "repo://docs/analysis/atlas-r643-p01-exact-head-qualification.json",
    "repo://tests/apifit/run_shared_profile.py",
    "repo://tests/test_apifit_shared_profile.py",
    "https://github.com/uritime/uribus/pull/60",
    "https://github.com/uritime/uribus/pull/61",
    "https://github.com/semcod/planfile/pull/675",
    "https://github.com/semcod/apifit/pull/43",
    "https://github.com/prototypowanie/fabless/pull/41",
    "https://github.com/cotutorial/cotutorial/pull/355",
    "https://github.com/cotutorial/cotutorial/pull/356",
    "https://github.com/tellmesh/uri2flow/pull/1",
    "https://github.com/uritime/urireactor/pull/56",
    "https://github.com/anonflow-com/anonflow-handoff/pull/14"
  ]
}
---

# Atlas r6.43 P01 — kwalifikacja dokładnej rewizji URI Bus + ApiFit, odczyt receiptu Planfile #675 i stan międzyrepozytoryjny

<!-- docs:section question -->
## Question
Czy dokładna scalona rewizja `uritime/uribus @ fd789c11eac8e50ad296f93835585af5424fd0e5` (po `#60` i `#61`) przechodzi kwalifikację `strict 0-skip` oraz negatywną ścieżkę braku zależności z jawną proweniencją importów i wersji (`0.3.0` vs `.venv` `0.2.0`), oraz jaki jest dokładny status receiptu Walidatora dla `semcod/planfile#675` i powiązanych repozytoriów Atlasu r6.43 `P01–P05`?

<!-- docs:section scope -->
## Scope
Zakres `ticket-052` w `uritime/uribus` (workstream `integration`, bez duplikowania poprawek `#60`/`#61`):
- Rozszerzenie `tests/apifit/run_shared_profile.py` o proweniencję importów (`module_paths`, `module_origins`, `source_version` z `pyproject.toml`, `dist_paths`, `dist_version_matches_source`, `query_api_profile` z `uribus.query_api.apifit_profile_status()`).
- Testy jednostkowe w `tests/test_apifit_shared_profile.py` (pokrycie `read_pyproject_version`, `classify_module_origin` oraz ścieżek pozytywnej i negatywnej `--probe-only`).
- Ten raport, załącznik JSON oraz wpis w `docs/README.md`.

**0 nowych kanonicznych ID Atlasu.** `autoImport: false`, `executionAuthority: false`, `acceptanceGranted: false`, `productionGate: "HOLD"`. Nie zmieniono polityki CI ani nie naruszono równoległych prac (`prototypowanie/fabless` `ticket-045`, `dockuri/willapx` `ticket-230`).

<!-- docs:section method -->
## Method
1. W izolowanym worktree `ticket-052` uruchomiono rozszerzony `tests/apifit/run_shared_profile.py --full --disable-governance-plugin` z jawnymi parametrami `--apifit-src` i `--extra-site` (bez hardkodowania ścieżek hosta w repozytorium).
2. Porównano proweniencję dystrybucji `uribus` między świeżym worktree (brak `src/uribus.egg-info`) a głównym checkoutem (obecne `src/uribus.egg-info` `0.3.0`).
3. Wykonano negatywne sondy braku zależności (`--probe-only` bez `apifit`, `prepare_query()` oraz domyślny profil CI bez `apifit`).
4. Odczytano bezpośrednio receipt Walidatora `local-semcod-planfile-pr-675-ticket-459-20261229T013356Z.zLnvbm.json` oraz metadane `gh pr view` / commit status dla `semcod/planfile#675`.
5. Przeprowadzono read-only odczyt dokładnych rewizji i wyników testów dla repozytoriów z Atlasu r6.43 `P01–P05`.

<!-- docs:section evidence -->
## Evidence
- Załącznik maszynowy (bez lokalnych ścieżek hosta): [atlas-r643-p01-exact-head-qualification.json](atlas-r643-p01-exact-head-qualification.json).
- **Pozytywny profil `strict 0-skip` (`ticket-052` worktree):** **`217 passed, 0 skipped, 0 failed, 0 errors, 39 subtests passed`**, `zero_skip_ok: true`, `apifit_surface_available: true`, `pytest_exit_code: 0`, `module_origins: {uribus: "repo-src", urtlog: "venv-or-system", apifit/engine/mapping/jsonschema: "extra-path"}`, `versions: {uribus: "0.2.0", uritime-urtlog: "0.4.3", apifit: "0.4.1", jsonschema: "4.26.0", rfc3339-validator: null}`, `source_version: "0.3.0"`, `dist_version_matches_source: false`, `query_api_profile.ready: true`, `prepare_query()` zwraca `["contractsSha256", "executed", "fields", "mode", "request", "responseStatus", "schema", "source", "target", "via"]`.
- **Proweniencja głównego checkoutu (`src/uribus.egg-info`):** `ready: true`, `source_version: "0.3.0"`, `versions.uribus: "0.3.0"`, `dist_version_matches_source: true`, `module_origins.uribus: "repo-src"`.
- **Negatywny profil braku zależności:** `--probe-only` bez `apifit` kończy się kodem **`2`**, `ready: false`, `missing_modules: ["apifit", "apifit.engine", "apifit.mapping", "jsonschema"]`, `module_origins` wskazuje `"missing"` dla wszystkich czterech i `query_api_profile.ready: false`; `prepare_query()` rzuca `ModuleNotFoundError` wskazujący extra `apifit-profile` i `tests/apifit/requirements.txt`.
- **Domyślny profil CI (bez `apifit`):** **`209 passed, 8 skipped, 39 subtests passed`** (`14.35s`; wyłącznie `tests/test_query_api.py:71` oraz `tests/test_query_api.py:90`).
- **Receipt `semcod/planfile#675` (`ticket-459`):** PR head `cfb6905d606ef7fc54570cb5dbb67dfab985bd24`, merge commit `53702e538d20cc97b93418e21446a72568e584a0` (`2026-12-29T01:33:51Z`, `app/ifuri-validator-agent`, review `2026-12-29T01:33:28Z`), plik `local-semcod-planfile-pr-675-ticket-459-20261229T013356Z.zLnvbm.json`: `status: "approved"`, `llm_verdict: "APPROVE"`, `llm_model: "zai/glm-5.4"`, `33` chunki diffu, `required_checks_passed: true` (`7/7` PASS: `ci-loop`, `notify`, `freshness`, `governance / remote lifecycle`, `governance / enforce`, `test (3.10)`, `test (3.13)`). Status `onedev/local-verify` (`PLANFILE_DEPENDENCY_PIN_MISMATCH`, `target_url: null`, `2026-12-29T01:12:45Z`) jest jawnie sklasyfikowany w `check_assessment.checks` jako `"role": "observational"` i nie blokował zatwierdzenia. Bez zgadywania wewnętrznej przyczyny OneDev i bez zmian polityki CI.

<!-- docs:section facts -->
## Facts
| Repozytorium | Aktualna rewizja / PR | Klasyfikacja / testy | Status |
| --- | --- | --- | --- |
| `uritime/uribus` | `fd789c11eac8e50ad296f93835585af5424fd0e5` (`#60`, `#61`) | `217 passed, 0 skipped` (strict) / `209 passed, 8 skipped` (CI); negatywna sonda `exit 2` | `EXACT_HEAD_QUALIFIED_ZERO_SKIP` |
| `semcod/planfile` | `53702e538d20cc97b93418e21446a72568e584a0` (`#675`) | Reconciler `app/ifuri-validator-agent`, `7/7` required PASS, `onedev/local-verify` observational `FAIL` | `APPROVED_RECEIPT_VERIFIED` |
| `cotutorial/cotutorial` | `4eb6fdb6bf364b70eedf5cc3fe669abf1cd1b06c` (`#355`, `#356`) | `#355` `manual-owner-override`, `#356` `autonomous-validator-proof`; closure `24 passed, 28 subtests`; `1273` collected | Live `B5` & Compose `NOT_RUN` / `HOLD` |
| `tellmesh/uri2flow` | `cb246f22a260e0cb0fe72214198134c4c6116fa7` (`#1`) | `test_io_contract.py` `2 passed`; z siblingami `uri3`/`uri2pact`/`uri2ops`: `15 passed, 13 failed` | `HOLD` (brak `examples/15_compact_uri_flow/weather.uri.flow.yaml` i `resolve != query` w `test_flow_defaults.py:56`) |
| `semcod/apifit` | `37b1423ca05be0434882712cbff143a121287a75` (`#43`, `ticket-042`) | Merged by `app/ifuri-validator-agent` (`2026-12-29T08:08:07Z`) | Raport Reactor `R0–R4` scalony |
| `prototypowanie/fabless` | `f3c901a2c1977283bf0adb4104de77538265725e` (`#41`, `ticket-044`) | Faza A ledger scalony przez `app/ifuri-validator-agent` (`2026-12-29T08:06:57Z`) | Równoległy `ticket-045` nietknięty; `ticket-016` i zamówienia `HOLD` |
| `dockuri/willapx` | — | `P02` FakturApp2 / równoległy `ticket-230` | Nietknięty |
| `uritime/urireactor` | `0bcdb1a63b` (`#56`) | `manual-owner-override` | 24h soak & execution `HOLD` |
| `anonflow-com/anonflow-handoff` | `7ee5dbff` (`#14`) | — | Rzeczywisty most Dot↔PC `HOLD` |

<!-- docs:section hypotheses -->
## Hypotheses
- Rozbieżność `0.3.0` vs `0.2.0` zgłoszona w Atlasie r6.43 wynikała wyłącznie z braku `src/uribus.egg-info` w izolowanym środowisku/worktree, przez co `importlib.metadata` czytał nieaktualne `uribus-0.2.0.dist-info` z `.venv`, mimo że sam kod (`module_origins.uribus == "repo-src"`) pochodził z aktualnego drzewa `0.3.0`.

<!-- docs:section limitations -->
## Limitations
- `rfc3339-validator` jest nieobecny w lokalnym offline `site-packages`, mimo że `apifit 0.4.1`, `jsonschema 4.26.0` i `uritime-urtlog 0.4.3` przechodzą `strict 0-skip`.
- Nie zbadano wewnętrznej przyczyny niepowodzenia obserwacyjnego checku `onedev/local-verify` (`PLANFILE_DEPENDENCY_PIN_MISMATCH`, `target_url: null`).
- Żywe sesje wielomodelowe CoTutorial `B5`, pełny Compose, `tellmesh/uri2flow` (13 testów), 24h soak Reactora, `fabless ticket-016`, rzeczywista wymiana AnonFlow oraz produkcja pozostają **`NOT_RUN` / `HOLD`**.

<!-- docs:section recommendations -->
## Recommendations
1. Używać rozszerzonego `tests/apifit/run_shared_profile.py` jako kanonicznego dowodu kwalifikacji profilu offline (weryfikując zarówno `zero_skip_ok: true`, jak i `module_origins` oraz `dist_version_matches_source`).
2. Przed uruchomieniem kolejnego cyklu w `tellmesh/uri2flow` założyć osobne zadanie dla brakującego pliku `examples/15_compact_uri_flow/weather.uri.flow.yaml` oraz asercji `resolve != query` w `tests/test_flow_defaults.py:56`.
3. Nie powtarzać scalonych poprawek w `uritime/uribus` (`#60`/`#61`), `semcod/planfile` (`#675`), `semcod/apifit` (`#43`) ani `prototypowanie/fabless` (`#41`).
