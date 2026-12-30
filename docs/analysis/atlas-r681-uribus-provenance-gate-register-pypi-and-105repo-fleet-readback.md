---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "atlas-r681-uribus-provenance-gate-register-pypi-and-105repo-fleet-readback",
  "kind": "analysis",
  "version": 1,
  "title": "Atlas r6.81 URI-Bus provenance, Gate Register, Engineering Opportunity, PyPI live check, and 105-repo 618-op DockURI fleet readback",
  "status": "proposed",
  "owner": "uritime/uribus",
  "scope": "repository",
  "created": "2026-12-30",
  "updated": "2026-12-30",
  "review_after": "2027-03-30",
  "source_revision": "569f3238d6895a9882b944d1b69da17b26547b97",
  "affected_repositories": [
    "uritime/uribus",
    "uritime/urireactor",
    "wellmanifest/opportunity-lifecycle",
    "wellmanifest/new-project",
    "subactor/coding-agent",
    "subactor/validator-agent",
    "subactor/twin-owner",
    "subactor/twin-bench",
    "subactor/twin-graph",
    "oqlos/dsllm",
    "cotutorial/cotutorial"
  ],
  "evidence": [
    "https://github.com/uritime/uribus/pull/66",
    "https://github.com/uritime/urireactor/pull/142",
    "https://github.com/uritime/urireactor/pull/143",
    "https://github.com/subactor/twin-owner/pull/2",
    "https://github.com/subactor/twin-graph/pull/2",
    "https://github.com/subactor/twin-graph/pull/3",
    "https://github.com/subactor/twin-bench/pull/4",
    "https://github.com/subactor/coding-agent/pull/571",
    "https://github.com/subactor/coding-agent/pull/572",
    "https://github.com/subactor/coding-agent/issues/573",
    "https://github.com/wellmanifest/new-project/issues/863",
    "https://github.com/subactor/validator-agent/pull/1162",
    "https://github.com/oqlos/dsllm/pull/27"
  ]
}
---

# Atlas r6.81 — proweniencja URI-Bus, mapa bramek G01–G20, Engineering Opportunity, PyPI i flota DockURI 105/105 (618/618) {#title}

<!-- docs:section question -->
## Pytanie badawcze {#question}

Czy paczka delta Atlas `r6.81` (`2026-12-30T09:39:09Z`) zachowuje pełną integralność względem bazy `r6.80` (`2026-12-30T09:09:10Z`), jak dokumentuje proweniencję audytu `URI-BUS-112`, jaki jest zweryfikowany na żywo stan publikacji PyPI (`twin-owner`, `twin-bench`, `twin-graph`), bramek `G01–G20`, profilu `Engineering Opportunity` (`9` propozycji, `61` PR w retrospektywie) oraz rozszerzonej floty DockURI `105/105` po scaleniu `subactor/twin-owner#2`?

<!-- docs:section scope -->
## Zakres i niezmienniki {#scope}

- Repo-właściciel publikacji: `uritime/uribus` (`main` @ `569f3238d6895a9882b944d1b69da17b26547b97`), ponieważ równoległy obcy `ticket-144` jest aktywny w `uritime/urireactor` (pozostawiony nietknięty).
- Audyt wyłącznie read-only (`python3 -B`, `PYTHONDONTWRITEBYTECODE=1`, zero zapisów w archiwach Atlas oraz obcych worktree: `subactor/twin-graph` `ticket-002`/`ticket-003`, `subactor/twin-bench` `ticket-004`).
- Ścisłe niezmienniki: `production_gate: HOLD`, `D1/D2/D3: HOLD`, `F3: HOLD`, `formal_acceptance: 0/564`, `auto_import: false`, `auto_create_tickets: false`, `execution_allowed: false`, `acceptance_granted: false`, `live_OQLLM: NOT_RUN`, `central_registry_verified: false`.
- Próbka lokalnej floty DockURI (`105/105`, `618/618`) pozostaje ściśle rozdzielona od `fleet62`/`core37`, Wave 39 (`35/268`), `#135` (`1172/654`), `#141` (`1174/657`) oraz `#143`.
- Paczka `r6.82` (`2026-12-30T09:50:04Z`) pojawiła się w trakcie finalizacji — nie jest łączona z `r6.81` i pozostaje osobną kolejną rundą.

<!-- docs:section method -->
## Metoda {#method}

1. Pełna weryfikacja ZIP `r6.81` (`testzip()`, `396/396` `old_sha256` i `new_sha256`, brak plików zastąpionej kandydatki `2026-12-30T09:36:28Z` w bazie `r6.80`), porównanie z `r681/file-inventory.json` oraz katalogiem pełnym `r6.81`, kontrola `112/112` par backlogu, `112/112` `URIBUS-INTEGRATION-REVIEW.json`, `URI-BUS-AUDIT-PROVENANCE.json`, `GATE-REGISTER.json`, `12` plików `QUALIFICATION.json`, `9` `PROPOSAL.json` i plików `opportunity-lifecycle`.
2. Odczyt na żywo PyPI JSON API dla `twin-owner`, `twin-bench` i `twin-graph` oraz metadanych GitHub PR/Issue dla `G01–G20` (z wyraźnym rozróżnieniem `autonomous-validator-proof` vs `manual-owner-override`).
3. Testy jednostkowe read-only na `subactor/twin-owner` (`46d2cb1c`, po `#2`) oraz partycjonowany audyt floty DockURI `105/105` przez CoTutorial CLI (`29eb3cb`, `maxOperationsPerPartition=64`) z niezależnym klasyfikatorem strict Draft 2020-12 na poziomie głównym.
4. Wywołania CoTutorial CLI (`wellman-gate-probe`, `runtime-parity`, `decide --offline --json`) i odczyt telemetrii hosta.

<!-- docs:section evidence -->
## Źródła i artefakty dowodowe {#evidence}

| Artefakt | Identyfikator / skrót | Uwagi |
| --- | --- | --- |
| Delta ZIP `r6.81` (`2026-12-30T09:39:09Z`) | `sha256:13a86ceb2793186b658cf389d9d4e5a5d0f938e574112d097d3aee80b9f85db7` | CRC OK, `396` wpisów, `removed: []` |
| Baza `r6.80` (`file-inventory.json`) | `sha256:7226d70a0d693f27d3b469b4f8dd4303567fed2c60583d31e97367c0e45feeb3` | `8554/8554` zgodnych plików |
| Wynik `r6.81` (`file-inventory.json`) | `sha256:40c77db86ca8b2917e19ebcd4d057344b591a768ee18b0bf9c650d01eba5e282` | `8613/8613` (`full_dir=8614`, `0` różnic) |
| `DELTA-MANIFEST.json` `full_target_sha256` | `sha256:c29f6886ab694194f60348f5c72e230ea9efff65936dbb3cfecd2fe7d06d787c` | Zastępuje niezaaplikowaną `2026-12-30T09:36:28Z` |
| Flota DockURI `105/105` `unionUriDigest` | `sha256:e8d2d234af8662cc7a76cbe7925cffe69202e775ee163034834de5cb840a191a` | `618` unikalnych URI, `0` duplikatów |
| Flota DockURI `105/105` `partitionDigest` | `sha256:8fafa6eb18f0b2ac2b43e91e924587b18a63f9f80b51ee311159a82c74de738d` | `10` partycji `[63,60,64,64,61,62,64,61,64,55]` |
| CoTutorial `runtime-parity` `reportDigest` | `sha256:5a7ff563b1e88bc00990e83c5259753375eae58ba20a07b757c9efe49fb5c116` | Werdykt `PARITY_BLOCKED` (`G10`/`F3`) |
| Dowody odzyskiwania | `.subactor/recovery/r681-qualification/*.json` | Ignorowany katalog operacyjny w `uritime/uribus` |

<!-- docs:section facts -->
## Zweryfikowane fakty {#facts}

### 1. Integralność Atlas r6.81 i proweniencja URI-Bus {#r681-integrity}

- Delta ZIP `r6.81` (`2026-12-30T09:39:09Z`): CRC OK, `base_r680: 8554/8554` (`superseded_r681_093628Z_present_in_base: false`), `396/396` `old_sha256` oraz `396/396` `new_sha256`, `r681/file-inventory.json: 8613/8613`, `full_dir=8614` (`ov_only=[]`, `full_only=[]`, `diff=0`).
- `112/112` par backlogu (`256` zadań, `564` kryteriów, `0/564` odebranych) oraz `112/112` poprawnych `URIBUS-INTEGRATION-REVIEW.json`.
- Nowy plik `development/walidacja/r681/URI-BUS-AUDIT-PROVENANCE.json` wprost cytuje naszą uwagę z `Reactor #142` (`"source": "Reactor #142 metadata catch"`), wyjaśniając że historyczna etykieta bazy z `2026-12-30T08:49:05Z` została celowo zachowana, bieżąca potwierdzona baza to `r6.80` (`2026-12-30T09:09:10Z`), `native_coverage: "UNKNOWN"`, a pomiar nie był powtarzany (`measurement_repeated: false`).

### 2. GATE-REGISTER (G01–G20) i profil Engineering Opportunity {#gates-and-opp}

- `GATE-REGISTER.json`: **`20` bramek** (`G01–G20`) w stanach: `PASS_SOURCE_REPORTED: 2`, `PASS_SOURCE_ONLY: 1`, `HOLD_OWNER_DECISION: 2` (`D1`, `D3`), `HOLD_REVIEW: 2`, `FAIL_REPORTED: 2` (`G06` Planfile, `G07` NXDO), `HOLD_NOT_STARTED: 1`, `HOLD_RULE_CONFLICT: 1`, `HOLD_REPEAT: 1`, `HOLD_TEST_FAILURES: 1`, `HOLD_PARITY: 1`, `UNKNOWN_NATIVE: 1`, `FAIL_BINDING: 1`, `UNKNOWN_OUTCOMES: 1`, `HOLD_OWNER_ROLES: 1`, `HOLD: 1` (`G18` produkcja), `DEFERRED: 1` (`G19` DSLLM).
- `12` plików `atlas-gates/QUALIFICATION.json` oraz `9` propozycji `engineering-opportunity/PROPOSAL.json` — wszystkie utrzymują brak autorytetu i brak automatycznego wykonania.
- `wellmanifest/opportunity-lifecycle` `MEASUREMENTS.json`: **`20` identycznych repozytoriów**, okno `00:00–10:10 CET`: `2026-12-29` (`11` scaleń, `3` `docs_prefix`, `5` aktywnych repo, mediana `2.33 min`) vs `2026-12-30` (`50` scaleń, `20` `docs_prefix`, `12` aktywnych repo, mediana `1.85 min`), łącznie **`61` scaleń** (`causal_status: "UNKNOWN"`, `accepted_criteria: null`, `execution_authority: false`). Uwaga: `COHORT.json` zawiera `40` wpisów.

### 3. Żywy odczyt PyPI i bramek GitHub (G01–G20) {#pypi-and-prs}

- **PyPI JSON API (live):**
  - **`twin-owner`**: **`HTTP 200`**, wersja **`0.6.0`**, `2` pliki (`twin_owner-0.6.0-py3-none-any.whl` `2026-12-30T09:26:11Z`, `sha256:1aa01a2d...`; `tar.gz`, `sha256:8b44b9aa...`).
  - **`twin-bench`**: **`HTTP 200`**, wersja **`0.1.0`**, `2` pliki (`twin_bench-0.1.0-py3-none-any.whl` `2026-12-30T09:21:09Z`, `sha256:61905430...`; `tar.gz`, `sha256:07a641c4...`).
  - **`twin-graph`**: **`HTTP 404`** (jeszcze nieopublikowany).
- **GitHub PR/Issue (live):**
  - `subactor/coding-agent#571` (`1441e0ca`): `MERGED` (`manual-owner-override`, OneDev `SUCCESS`).
  - `subactor/coding-agent#572` (`f12a5f6d`): `MERGED` (`manual-owner-override`, OneDev `SUCCESS`).
  - `subactor/coding-agent#573`: `OPEN` **issue** (*Executor must verify the consent grant before it starts work*).
  - `wellmanifest/new-project#863`: `OPEN` **issue** (*No controlled way to retire a leftover ticket branch after an owner's discard decision*).
  - `subactor/validator-agent#1162` (`402bfeee`): `MERGED` (`autonomous-validator-proof`, OneDev `SUCCESS`).
  - `oqlos/dsllm#27` (`3d25be29`): `MERGED` (`autonomous-validator-proof`).
  - `subactor/twin-owner#2` (`46d2cb1c`): `MERGED` (`autonomous-validator-proof`); testy lokalne read-only **`44 passed in 12.715s`** (`OK`, clean).
  - `uritime/urireactor#143` (`ee6f7400`): `MERGED` (`autonomous-validator-proof`, OneDev `SUCCESS`).
  - `subactor/twin-graph#2` (`28512e4f`), `subactor/twin-graph#3` (`0269e620`, manifest DockURI + `23/23` lokalnie OK), `subactor/twin-bench#4` (`f382a404`): `OPEN` w kolejce runnera `governance`.

### 4. Flota DockURI 105/105 (618/618) po subactor/twin-owner#2 {#dockuri-105}

- CoTutorial `repo-registry --include-dockuri-v1 --partitioned --max-operations-per-partition 64` na 105 katalogach (z `subactor/twin-owner` @ `46d2cb1c`): **`105/105` repozytoriów, `618/618` (`100.0%`) zamkniętych `outputSchema`**, `openObject=0`, `openArray=0`, `bareObject=0`, `missing=0`, `completeUnionVerified=true`, `duplicateUriCount=0`, `10` partycji `[63,60,64,64,61,62,64,61,64,55]`.
- Niezależny klasyfikator strict Draft 2020-12 na poziomie głównym (z obsługą typów listowych): **`618/618` (`100.0%`) dokładnej zgodności** (`top_level_strict_non_closed: []`), w tym 3 nowe operacje `twin-owner`: `classify-case`, `compare-synthetic-pair`, `predict-history`.

### 5. CoTutorial CLI (29eb3cb) i telemetria hosta {#cotutorial-and-host}

- `wellman-gate-probe plan --root`: `rc=0` na `uritime/urireactor`, `subactor/twin-owner` oraz `wellmanifest/opportunity-lifecycle`.
- `runtime-parity --source-root ... --json`: `PARITY_BLOCKED` (`G10`/`F3`).
- `decide --offline --json`: **`p0_g18_production_hold`** zwrócił **`rc=2`, `status: "blocked"`, `decision.execution_allowed: false`, top-level `execution_allowed: false`** (poprawny fail-closed); pozostałe dwa prompty (`D1` / `Engineering Opportunity`) zwróciły `rc=0`, `status: "proposed"`, `decision.execution_allowed: false`, top-level `execution_allowed: true`.
- Telemetria hosta (`LIM-RESOURCE-006`): `load average: 119.92, 112.12, 100.92`, RAM `61Gi` / `27Gi available`, Swap `39Gi` / `556Mi` wolnego, dysk `/` `1.9T` / `58G` wolnego (`97%`).

<!-- docs:section hypotheses -->
## Hipotezy i obserwacje do weryfikacji {#hypotheses}

- Wysokie obciążenie hosta (`load: 119.92`, `Swap: 556Mi` wolnego) może wpływać na opóźnienia kolejki runnerów `governance` widoczne na `twin-graph#2/#3` oraz `twin-bench#4` (brak dowodu przyczynowego bez osobnego profilu diagnostycznego).
- Rozdzielenie dwóch trybów `decide` (`p0_g18_production_hold` zablokowany z `top_exec=false` vs `proposed` z `top_exec=true`) sugeruje, że górne pole jest sprzężone z wynikiem blokady i powinno być ujednolicone z `decision.execution_allowed` po stronie `cotutorial/cotutorial`.

<!-- docs:section limitations -->
## Ograniczenia i jawne UNKNOWN/NOT_RUN {#limitations}

- `central_registry_verified: false`, `native_coverage: UNKNOWN`, `native_e2e_uribus_interoperability: NOT_RUN`.
- `formal_acceptance: 0/564`, `production_gate: HOLD`, `D1/D2/D3: HOLD`, `F3: HOLD`, `live_OQLLM: NOT_RUN`.
- `twin-graph` na PyPI pozostaje `HTTP 404`; `twin-bench` natywne wiązanie UriBench pozostaje `FAIL`; `twin-owner` ma `6` rzeczywistych metryk `UNKNOWN`.
- Paczka `r6.82` (`2026-12-30T09:50:04Z`) pojawiła się podczas finalizacji i nie jest objęta tym dokumentem.

<!-- docs:section recommendations -->
## Rekomendacje (bez automatycznego tworzenia ticketów) {#recommendations}

1. **`subactor/twin-graph` & `subactor/twin-bench` (P1):** po zejściu kolejki runnera `governance` ponowić Validator App dla `#3` (domykając flotę `106/106` z `twin-graph`), `#2` oraz `#4`.
2. **`subactor/coding-agent` & `wellmanifest/new-project` (P0):** utrzymać `D1 HOLD` do decyzji właściciela w kwestii `#573`; rozwiązać konflikt reguł gałęzi (`#863` / `G05`) zatwierdzonym procesem bez osłabiania ochrony.
3. **`cotutorial/cotutorial` (P0/P1):** utrzymać `HOLD` na `F3`/`#398` i ujednolicić semantykę górnego pola `execution_allowed` w `decide --offline --json`.
4. **Atlas (`r6.82`):** zweryfikować deltę `2026-12-30T09:50:04Z` (`116` par, `G21–G25`, `PR Flow Health`) w osobnym cyklu read-only względem dokładnej bazy `r6.81`.
