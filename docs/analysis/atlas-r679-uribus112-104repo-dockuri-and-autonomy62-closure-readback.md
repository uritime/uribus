---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "atlas-r679-uribus112-104repo-dockuri-and-autonomy62-closure-readback",
  "kind": "analysis",
  "version": 1,
  "title": "Atlas r6.79 URI-Bus 112 native audit, 104-repo 614-op DockURI parity, and autonomy#62 dual-consumer closure readback",
  "status": "proposed",
  "owner": "uritime/uribus",
  "scope": "repository",
  "created": "2026-12-30",
  "updated": "2026-12-30",
  "review_after": "2027-03-30",
  "source_revision": "35fe659e6378923320dc15d87d10a7dbd1a9ef10",
  "affected_repositories": [
    "uritime/uribus",
    "uritime/urtlog",
    "uritime/urireactor",
    "wellmanifest/autonomy",
    "wellmanifest/wellman",
    "wellmanifest/registry",
    "semcod/planfile",
    "semcod/nxdo",
    "cotutorial/cotutorial",
    "subactor/twin-bench",
    "subactor/twin-owner",
    "subactor/twin-graph"
  ],
  "evidence": [
    "https://github.com/wellmanifest/autonomy/pull/62",
    "https://github.com/wellmanifest/wellman/pull/265",
    "https://github.com/semcod/planfile/pull/699",
    "https://github.com/semcod/nxdo/pull/199",
    "https://github.com/cotutorial/cotutorial/pull/399",
    "https://github.com/cotutorial/cotutorial/pull/398",
    "https://github.com/wellmanifest/wellman/pull/260",
    "https://github.com/semcod/planfile/pull/692",
    "https://github.com/subactor/twin-bench/pull/1",
    "https://github.com/subactor/twin-owner/pull/1",
    "https://github.com/subactor/twin-graph/pull/1",
    "https://github.com/uritime/urireactor/pull/140"
  ]
}
---

# Atlas r6.79 — audyt URI-Bus 112, parytet DockURI 104/104 (614/614) i domknięcie konsumentów Autonomy #62 {#title}

<!-- docs:section question -->
## Pytanie badawcze {#question}

Czy paczka delta Atlas `r6.79` (`2026-12-30T08:54:45Z`) zachowuje integralność względem bazy `r6.78` (`2026-12-30T08:37:37Z`), jak wygląda faktyczny lokalny zasięg natywnych sygnałów `uribus`/`urtlog` wśród 112 katalogów Atlas oraz parytet floty DockURI po scaleniu `semcod/nxdo#199`, czy obaj konsumenci kontraktu `wellmanifest/autonomy#62` (`wellman#265` oraz `planfile#699`) domknęli wymagania zgody na `main`, i jakie bramki pozostają `HOLD` lub `NOT_RUN`?

<!-- docs:section scope -->
## Zakres i niezmienniki {#scope}

- Repo-właściciel publikacji: `uritime/uribus` (`main` @ `35fe659e6378923320dc15d87d10a7dbd1a9ef10`), ponieważ równoległy obcy ticket `uritime/urireactor#140` (`ticket-140`, `OPEN`/`CLEAN`) pozostaje nietknięty w swoim worktree.
- Audyt wyłącznie read-only: zero zapisów w archiwach źródłowych Atlas, zero modyfikacji brudnych primary checkoutów (`cotutorial/cotutorial`, `wellmanifest/wellman`, `semcod/planfile`, `subactor/twin-owner`, `subactor/twin-graph`, `semcod/nxdo`).
- Ścisłe niezmienniki: `production_gate: HOLD`, `formal_acceptance: 0/564`, `auto_import: false`, `auto_create_tickets: false`, `execution_allowed: false`, `acceptance_granted: false`, `writes_live_store: false`, `live_OQLLM: NOT_RUN`, `central_registry_verified: false`, `native_e2e_uribus_interoperability: NOT_RUN`.
- Próbka lokalnej floty DockURI (`104/104`, `614/614`) pozostaje ściśle odróżniona od historycznego `fleet62`/`core37` w Atlasie, Wave 39 (`35/268`), `uritime/urireactor#135` (`1172/654`) oraz równoległego PR `uritime/urireactor#140` (`648/657`).
- W trakcie finalizacji pojawiła się kolejna paczka delta `r6.80` (`2026-12-30T09:09:10Z`), nieujęta w tym raporcie — pozostaje osobną kolejką weryfikacyjną (nie łączono dwóch rewizji w jednym raporcie).

<!-- docs:section method -->
## Metoda {#method}

1. Weryfikacja ZIP `r6.79` (`testzip()`, `DELTA-MANIFEST.json` `old_sha256`/`new_sha256`, brak plików zastąpionej kandydatki `2026-12-30T08:49:05Z` w bazie `r6.78`), rekonstrukcja drzewa w pamięci, porównanie z `development/walidacja/r679/file-inventory.json` oraz katalogiem pełnym `r6.79`, a także kontrola par `ATLAS-OPEN-BACKLOG.{json,md}` i `URIBUS-INTEGRATION-REVIEW.json`.
2. Skan read-only wszystkich 112 repozytoriów z `URI-BUS-112-AUDIT.json` w lokalnej przestrzeni roboczej (`pyproject.toml`/`package.json`, importy `src/`/`packages/`, `operations/dockuri.json`) oraz ukierunkowane testy read-only (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`) w `uritime/uribus` i `uritime/urtlog`.
3. Partycjonowany audyt lokalnej floty DockURI przez CoTutorial CLI (`29eb3cb`, `repo-registry --include-dockuri-v1 --partitioned --max-operations-per-partition 64`) obejmujący 103 wcześniejsze katalogi oraz `semcod/nxdo` (`7bb833a6`), uzupełniony niezależnym klasyfikatorem strict Draft 2020-12 na poziomie głównym `outputSchema` (z obsługą typów listowych `["...", "null"]`, `anyOf`/`oneOf`, odrzuceniem `additionalProperties` z samym `description`).
4. Odczyt metadanych PR przez GitHub CLI (`mergedBy` z rozdzieleniem `autonomous-validator-proof` vs `manual-owner-override`) oraz inspekcja commitów scalających `wellmanifest/wellman#265` (`740f10a1`) i `semcod/planfile#699` (`30717b1b`) przez GitHub API (bez ruszania lokalnych brudnych drzew).
5. Uruchomienie CoTutorial CLI ze źródeł: `wellman-gate-probe plan --root`, `runtime-parity --source-root`, `decide --offline --json` oraz odczyt telemetrii hosta (`uptime`, `free -h`, `df -h /`).

<!-- docs:section evidence -->
## Źródła i artefakty dowodowe {#evidence}

| Artefakt | Identyfikator / skrót | Uwagi |
| --- | --- | --- |
| Delta ZIP `r6.79` (`2026-12-30T08:54:45Z`) | `sha256:1de20c942ae488ef42ded86c4ada2e1c6c9c207b89435d08ec4f231a5f26b2fd` | CRC OK (`0` błędów), `357` wpisów w manifeście |
| Baza `r6.78` (`file-inventory.json`) | `sha256:290290345e22b7488a1e6fbf5741f1b93f15c7483acd2257c025efcb4befbe53` | `8400/8400` zgodnych plików |
| Wynik `r6.79` (`file-inventory.json`) | `sha256:b99dbd029e25fe9967c514cd05628625744f20b097e1299b21327c00dda9fe02` | `8534/8534` zgodnych plików (`full_dir=8535`, `+1` sam `file-inventory.json`) |
| `DELTA-MANIFEST.json` `full_target_sha256` | `sha256:b507b66cd4a0700028a135e021038c52c9b84fff4093134a35dd14c2c1589cc8` | Zastępuje niezaaplikowaną kandydatkę `2026-12-30T08:49:05Z` |
| Flota DockURI `104/104` `unionUriDigest` | `sha256:5923a9561b9b5ed8543ebfa830ff36e6b444fc2058f494638a9fe1794d5e9b40` | `614` unikalnych URI, `0` duplikatów |
| Flota DockURI `104/104` `partitionDigest` | `sha256:d48f040cf24130692a06098ae12be6dd23a623f88d4e6b8c95854f83d4450003` | `10` partycji `[63,60,64,64,61,62,64,61,60,55]` |
| CoTutorial `runtime-parity` `reportDigest` | `sha256:5a7ff563b1e88bc00990e83c5259753375eae58ba20a07b757c9efe49fb5c116` | Werdykt `PARITY_BLOCKED` (`rc=1`) |
| Dowody odzyskiwania | `.subactor/recovery/r679-qualification/*.json` | Ignorowany katalog operacyjny w `uritime/uribus` |

<!-- docs:section facts -->
## Zweryfikowane fakty {#facts}

### 1. Integralność Atlas r6.79 i nowa 112. pozycja backlogu {#r679-integrity}

- Paczka delta `r6.79` (`2026-12-30T08:54:45Z`) przeszła `testzip()` bez błędów CRC; wszystkie `357/357` skróty `old_sha256` oraz `357/357` `new_sha256` zgadzają się dokładnie.
- W bazie `r6.78` (`8400/8400`) nie występuje żaden plik z zastąpionej kandydatki `2026-12-30T08:49:05Z` (`superseded_r679_084905Z_present_in_base: false`).
- Drzewo z pamięci po nałożeniu delty zgadza się w `8534/8534` z `r679/file-inventory.json`; lokalny katalog pełny `r6.79` ma `8535` plików (`0` różnic, jedyny dodatkowy plik to sam `development/walidacja/r679/file-inventory.json`).
- Wszystkie `112/112` par `ATLAS-OPEN-BACKLOG.{json,md}` (`104` `canonical` + `8` `supplementary_advisory`, `256` zadań, `564` kryteriów, `0/564` odebranych) są obecne. Nowym 112. katalogiem względem `r6.78` (`111`) jest **`wellmanifest/registry`** (`supplementary_advisory`).
- Wszystkie `112/112` plików `URIBUS-INTEGRATION-REVIEW.json` parsują się jako poprawny JSON. Uwaga higieniczna: sam `development/walidacja/r679/URI-BUS-112-AUDIT.json` zachował w polu `"base"` odniesienie do zastąpionej kandydatki `2026-12-30T08:49:05Z` (`sha256:c4af08b23fd7f59cd3644d978f58ac2e7c36c01cf29450f0a0cd2a48b0cf60e5`) oraz `"native_coverage": "UNKNOWN"`.

### 2. Audyt URI-Bus 112: skan lokalny i testy natywne read-only {#uribus-112}

- Statyczne statusy w `URI-BUS-112-AUDIT.json`: `NO_REFERENCE_IN_SCANNED_ATLAS_FILES: 87`, `DOCUMENTATION_REFERENCE_ONLY: 23`, `PROTOTYPE_NO_NATIVE_BUS: 2`.
- Statusy kwalifikacji w `URI-BUS-112-AUDIT.json`: `UNKNOWN_NEEDS_SOURCE_REVIEW: 84`, `DOCUMENTED_REFERENCE_NATIVE_UNVERIFIED: 18`, `DECLARED_DEPENDENCY_NATIVE_UNVERIFIED: 4`, `DOCUMENTED_TEST_OR_TRIAL_NATIVE_SCOPE_UNVERIFIED: 3`, `PROTOTYPE_NO_NATIVE_BUS: 2`, `EXPLICIT_PENDING_PER_README: 1`.
- Lokalny skan przestrzeni roboczej dla 112 katalogów Atlas: **`104/112` repozytoriów obecnych lokalnie**, `8` nieobecnych; **`11` repozytoriów** wykazuje żywy sygnał `uribus`/`urtlog` (`6` w zależnościach manifestu, `7` w importach kodu, `4` w `operations/dockuri.json`).
- Tablica krzyżowa (statyczny status Atlas vs żywy skan lokalny):
  - `DOCUMENTATION_REFERENCE_ONLY | LIVE_NATIVE_SIGNAL`: `6`
  - `DOCUMENTATION_REFERENCE_ONLY | NO_LIVE_SIGNAL`: `17`
  - `NO_REFERENCE_IN_SCANNED_ATLAS_FILES | ABSENT_LOCAL`: `8`
  - `NO_REFERENCE_IN_SCANNED_ATLAS_FILES | LIVE_NATIVE_SIGNAL`: `5` (`cotutorial/cotutorial`, `semcod/planfile`, `subactor/coding-agent`, `wellmanifest/conversation-atlas`, `wellmanifest/wellman`)
  - `NO_REFERENCE_IN_SCANNED_ATLAS_FILES | NO_LIVE_SIGNAL`: `74`
  - `PROTOTYPE_NO_NATIVE_BUS | NO_LIVE_SIGNAL`: `2`
- Interfejsy read-only w DockURI: `uritime/uribus` (`35fe659e`) deklaruje `5` operacji (`prepare-query`, `query-request`, `validate-reference`, `check-registry-contract`, `normalize-enterprise-event`); `uritime/urtlog` (`d93fdf07`) deklaruje `6` operacji (`evidence/classify`, `evidence/summarise`, `vocabulary/catalog`, `vocabulary/classify`, `permissions/infer-subject-kind`, `decisions/infer-risk-class`).
- Ukierunkowane testy read-only (`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, zero zmian w `git status`):
  - `uritime/uribus`: `GOV-PASS`, **`41 passed, 8 skipped in 1.34s`** (`test_dockuri_manifest`, `test_query_api`, `test_records_query`, `test_registry_contract`, `test_interface_parity`, `test_reference_contract`).
  - `uritime/urtlog`: `GOV-PASS`, **`22 passed in 18.24s`** (`test_dockuri_manifest`, `test_ticket_evidence`, `test_uribus_vocabulary`, `test_contracts`).
  - Uwaga operacyjna: pełna suita `uritime/urtlog` przekroczyła limit `120s` pod bieżącym obciążeniem hosta (`LIM-TEST-002`/`LIM-RESOURCE-006`).

### 3. Lokalna flota DockURI 104/104 (614/614) po scaleniu semcod/nxdo#199 {#dockuri-104}

- `semcod/nxdo#199` (`7bb833a6`, `autonomous-validator-proof`, OneDev: `FAILURE`) dodał 2 zamknięte operacje katalogowe: `proc://semcod-nxdo/evaluate-intent-risk-payload/v1` i `proc://semcod-nxdo/validate-object-id/v1`.
- CoTutorial `repo-registry` (`29eb3cb`, `maxOperationsPerPartition=64`) na 104 katalogach zwrócił: **`104/104` repozytoriów, `614/614` (`100.0%`) zamkniętych `outputSchema`**, `openObject=0`, `openArray=0`, `bareObject=0`, `missing=0`, `completeUnionVerified=true`, `duplicateUriCount=0`, `missingOperationCount=0`.
- Niezależny klasyfikator strict Draft 2020-12 na poziomie głównym (z obsługą typów listowych `["integer","null"]`, `["string","null"]`, `["number","null"]` dla 5 operacji: `algitex/extract-first-int`, `llm/time/parse-rfc3339`, `portalhub/extract-alert-metric`, `reflex/infer-repository-from-text`, `repair-agent/parse-target-repository`) potwierdził **`614/614` (`100.0%`) dokładnej zgodności** (`top_level_strict_non_closed: []`).
- Uwaga metodologiczna: naiwna rekursywna wersja klasyfikatora zwróciła `463` zamknięte / `151` nie-zamknięte wyłącznie dlatego, że potraktowała zagnieżdżoną unię typu JSON `{"type": ["string","number","boolean","array","object","null"]}` jako nie-zamknięty `object`.

### 4. P0: domknięcie konsumentów wellmanifest/autonomy#62 i proweniencja PR {#autonomy62-prs}

| Repozytorium / PR | Stan | Proweniencja | Commit / HEAD | OneDev / uwaga |
| --- | --- | --- | --- | --- |
| `wellmanifest/autonomy#62` | `MERGED` | `autonomous-validator-proof` | `7858d881` | `SUCCESS` (`2026-12-30T08:15:52Z`) |
| `wellmanifest/wellman#265` | `MERGED` | `autonomous-validator-proof` | `740f10a1` | `SUCCESS`; przypina `7858d881`, `MISSING_CONSENT` i `EXPIRED_CONSENT` w `autonomy_pack_checker.py` |
| `semcod/planfile#699` | `MERGED` | `autonomous-validator-proof` | `30717b1b` | `PENDING`; przypina `7858d881`, `MISSING_CONSENT` i `EXPIRED_CONSENT` w `autonomous_intake*.py` |
| `cotutorial/cotutorial#399` | `MERGED` | `autonomous-validator-proof` | `e206e76a` | `SUCCESS` (`2026-12-30T07:32:18Z`) |
| `semcod/nxdo#199` | `MERGED` | `autonomous-validator-proof` | `7bb833a6` | `FAILURE` (`2026-12-30T08:46:39Z`) |
| `subactor/twin-bench#1` | `MERGED` | `manual-owner-override` | `4db1d97d` | Scalony ręcznie przez właściciela (`2026-12-30T08:48:47Z`); natywne wiązanie UriBench nadal `FAIL` |
| `cotutorial/cotutorial#398` | `OPEN` (draft) | `unmerged` | `94f4f737` | `CLEAN`, OneDev `SUCCESS` (`0.13.0`) |
| `wellmanifest/wellman#260` | `OPEN` (draft) | `unmerged` | `86c80f9a` | `CLEAN` (`0.30.0`) |
| `semcod/planfile#692` | `OPEN` (draft) | `unmerged` | `405763e8` | `CLEAN` (`0.1.133`) |
| `subactor/twin-owner#1` | `OPEN` | `unmerged` | `c437891d` | `BLOCKED` (brak przeglądu) |
| `subactor/twin-graph#1` | `OPEN` | `unmerged` | `c3d56b69` | `BLOCKED` (brak przeglądu) |
| `uritime/urireactor#140` | `OPEN` | `unmerged` | `1b4dc460` | Równoległy obcy PR; pozostawiony bez zmian |

Weryfikacja obu scalonych commitów konsumentów przez GitHub API potwierdza, że rozbieżność z `r6.77` (`autonomy#62`) jest zamknięta na gałęziach `main` obu repozytoriów (`wellman#265` oraz `planfile#699`). Wspólna kwalifikacja trzech wydań draft (`#398`/`#260`/`#692`) pozostaje jednak `HOLD` do czasu domknięcia `F3` i `UR-01`.

### 5. CoTutorial CLI (29eb3cb) i telemetria hosta {#cotutorial-ops}

- `wellman-gate-probe plan --root`: `rc=0` na `uritime/urireactor`, `uritime/uribus` oraz `semcod/nxdo`.
- `runtime-parity --source-root ... --json`: `rc=1`, werdykt **`PARITY_BLOCKED`** (`unknown_manifestSha256`, brak 4 flag partycjonowanych `--domain-name`, `--markdown`, `--max-operations-per-partition`, `--partitioned` w zainstalowanej binarce względem źródeł `0.13.0`).
- `decide --offline --json` (`4` wywołania): wszystkie zwróciły `rc=0`, `status: "proposed"`, wewnętrzne `decision.execution_allowed: false`, lecz **górne pole `execution_allowed` miało wartość `true`** (zarówno bez flagi `--autonomy`, jak i z `--autonomy auto`). Dla promptu promocji do produkcji (`risk_score: 2`) oraz P0/P1 (`risk_score: 1`) nie nastąpiła blokada polityką na poziomie CLI; wymagane jest zachowanie bramki `HOLD` po stronie nadrzędnej.
- Telemetria hosta (`LIM-RESOURCE-006`): `load average: 89.84, 91.92, 86.02`, RAM `61Gi` / `26Gi available`, Swap `39Gi` / `1.7Gi` wolnego, dysk `/` `1.9T` / `56G` wolnego (`98%`).

<!-- docs:section hypotheses -->
## Hipotezy i obserwacje do weryfikacji {#hypotheses}

- Rozbieżność pól `decision.execution_allowed: false` vs top-level `execution_allowed: true` w `cotutorial decide --offline --json` może wynikać z rozdzielenia kontraktu `wellmanifest.system-one-decision/v2` od warstwy envelope CLI (`cotutorial.decision/v1`); właściciel `cotutorial/cotutorial` powinien potwierdzić pożądane zachowanie fail-closed.
- `semcod/planfile#699` ma jeszcze status `onedev: PENDING` na ostatnim odczycie — po zakończeniu przebiegu warto odczytać końcowy wynik OneDev.
- `semcod/nxdo#199` został scalony przez Validator App mimo statusu `onedev: FAILURE`; wymagana jest weryfikacja przyczyny OneDev po stronie właściciela `semcod/nxdo`.

<!-- docs:section limitations -->
## Ograniczenia i jawne UNKNOWN/NOT_RUN {#limitations}

- `central_registry_verified: false` — brak zweryfikowanego centralnego rejestru produkcyjnego URI-Bus.
- `native_e2e_uribus_interoperability: NOT_RUN` — testy objęły kontrakty lokalne `uritime/uribus` i `uritime/urtlog` z osobna, bez wspólnego przebiegu E2E CLI/REST/MCP.
- `formal_acceptance: 0/564` — żadne kryterium Atlas nie zostało formalnie odebrane; `production_gate: HOLD`.
- `live_OQLLM: NOT_RUN`; 6 metryk skuteczności `twin-owner` pozostaje `UNKNOWN`; natywne wiązanie `twin-bench` do UriBench pozostaje `FAIL`.
- Paczka `r6.80` (`2026-12-30T09:09:10Z`) pojawiła się po zakończeniu zbierania dowodów `r6.79` i nie jest oceniana w tym dokumencie.

<!-- docs:section recommendations -->
## Rekomendacje (bez automatycznego tworzenia ticketów) {#recommendations}

1. **`wellmanifest/wellman`, `semcod/planfile`, `cotutorial/cotutorial` (P0):** utrzymać `HOLD` na promocji wydań draft (`#260`, `#692`, `#398`), przeprowadzić wspólną kwalifikację po domknięciu `F3` (instalacja parytetu flag `0.13.0`) oraz niezależnego `UR-01`, a w `cotutorial` wyjaśnić różnicę `decision.execution_allowed` vs top-level `execution_allowed`.
2. **`uritime/uribus` / `uritime/urtlog` / Atlas (P1):** skorygować pole `"base"` w `URI-BUS-112-AUDIT.json` w kolejnej rewizji Atlas (aby nie wskazywało zastąpionej kandydatki `2026-12-30T08:49:05Z`) oraz dopisać read-only test wspólnej interoperacyjności metadanych (`EVIDENCE-INTEROPERABILITY.json`) bez tworzenia drugiej szyny i bez replikacji sekretów.
3. **`semcod/nxdo` (P1):** wyjaśnić status `onedev: FAILURE` na `semcod/nxdo#199` (`7bb833a6`).
4. **`subactor/twin-owner#1`, `subactor/twin-graph#1`, `subactor/twin-bench` (P1):** domknąć brakujące niezależne przeglądy dla `#1` (`twin-owner`, `twin-graph`) oraz dostarczyć rzeczywiste rekordy pomiarowe i niezależną weryfikację dla `twin-bench`.
5. **Kolejna fala (Atlas `r6.80`):** zweryfikować deltę `2026-12-30T09:09:10Z` w osobnym cyklu read-only względem dokładnej bazy `r6.79`.
