# PRP – Plan for teknisk opprydding og modularisering

**Formål:** Gjennomføre en målrettet arkitektur- og kodeopprydding i Personal Resource Planner (PRP) før innføring av persondata (`MemberProfile`), utvidet flerbrukerstøtte og eventuelle fremtidige ERP-moduler. Planen legger til rette for at PRP fungerer optimalt både som et rent lokalt, selvhostet system og som en eventuell fremtidig flerbruker-/skytjeneste (SaaS eller driftet tjeneste).

**Dato:** Desember 2026  
**Status:** Fullført – Fase 1–5 verifisert (klar for MemberProfile-design)

> **Vedtatte designvalg for Fase 1 (Desember 2026):**
> - Valgfrie forretningsmoduler i `space_modules` er alle 5 modulene: `inventory`, `tasks`, `procurement`, `food` og `integrations` (alle aktivert som standard: `default_enabled = True`). Kjerneplattformen (`auth`, `spaces`, `events`, `media`, `search`) er alltid aktiv.
> - Kall til endepunkter for en deaktivert modul (fra et verifisert Space-medlem) returnerer **HTTP `403 Forbidden`** med maskinlesbar feilkode `"MODULE_DISABLED"`. Medlemskap og Space-eksistens kontrolleres alltid først (`401` / `404`) slik at modulstatus aldri lekker på tvers av Spaces.

---

## 1. Bakgrunn og målsetning

PRP har vokst raskt gjennom flere funksjonelle faser (lager/containere, oppgave- og kunnskapssystem, innkjøp, matlager, oppskrifter, måltidsplan, media og belønninger). Kodebasen har allerede solide kvaliteter: et tydelig domeneskille i API- og tjenestelaget, ni trinnvise Alembic-migrasjoner, ekstern brukeridentitet (`subject_id`), Space-basert isolasjon og god testdekning for autorisasjon, sikkerhet og dataintegritet.

Samtidig viser filstrukturen klassiske tegn på at den lagdelte monolitten er i ferd med å få tunge flaskehalser:

- Sentrale backend-filer som samler alle domener: `app/models.py` (~50 KB) og `app/schemas.py` (~70 KB).
- Store domene-tjenester og endepunkter med voksende ansvar: `app/services/recipe_service.py` (~62 KB), `app/api/tasks.py` (~48 KB), `app/services/task_service.py` (~45 KB), `app/services/ha_importer.py` (~37 KB), `app/services/food_service.py` (~33 KB) og `app/services/procurement_service.py` (~30 KB).
- Tunge frontend-komponenter som blander navigasjon, tilstandshåndtering og domene-UI: `FoodView.tsx` (~100 KB), `ContainerDetail.tsx` (~64 KB), `App.tsx` (~56 KB), `TaskBoardView.tsx` (~53 KB), `TaskDefinitionModal.tsx` (~49 KB), `ActivityFeed.tsx` (~48 KB), `ProcurementView.tsx` (~41 KB) og `AddItemModal.tsx` (~38 KB).
- Delte frontend-filer som vokser lineært med hvert domene: `i18n/translations.ts` (~38 KB) og `types/domain.ts` (~24 KB).

### Hovedmål for oppryddingen

- **Ekte modularitet i en modulær monolitt:** Hvert funksjonsområde skal ha tydelige grenser, egen datamodellfil, egne skjemaer og egne frontend-mapper – uten å innføre mikrotjenester.
- **Støtte for både selvhostet og fremtidig tjenestedrift:** Innføre enveisdør-prinsipper som modulaktivering per Space, streng tenant-isolasjon, infrastrukturadaptere og PII-separasjon.
- **Null funksjonell regresjon:** Alle eksisterende API-kontrakter, database-migrasjoner og brukerflyter skal bestå hele testsuiten gjennom hele refaktoreringen.

### Bevisste avgrensninger (Ikke-mål i denne fasen)

- Ingen ny funksjonalitet for `MemberProfile`, allergier eller økonomi før strukturen er på plass (kun forberedende arkitekturkroker).
- Ingen betalings-, fakturerings- eller abonnementslogikk (Stripe/Vipps).
- Ingen overgang til mikrotjenester eller omskriving av eksisterende historiske Alembic-migrasjoner (`001`–`009`).

---

## 2. Nåsituasjon og identifiserte flaskehalser

| Lag | Nåværende flaskehals | Konsekvens ved videre vekst | Mål etter opprydding |
|---|---|---|---|
| Backend-modeller | Alt ligger i én `app/models.py` (~50 KB) | Sirkulære imports, uklart domeneeierskap, vanskelig å se hva som inneholder persondata | Domenepakkene `app/models/<domene>.py` med eksplisitt `app/models/__init__.py` for Alembic |
| Backend-skjemaer | Alt ligger i én `app/schemas.py` (~70 KB) | Høy kognitiv belastning og store merge-konflikter ved parallelle endringer | Domenepakkene `app/schemas/<domene>.py` med bakoverkompatible re-eksporter i overgangsfasen |
| Backend-tjenester & API | Monolittiske filer i `tasks.py`, `task_service.py`, `recipe_service.py`, `food_service.py` | Tett kobling mellom lese-/skriveoperasjoner, beregninger og sideeffekter | Splitt store tjenester i tydelige delmoduler (f.eks. query, command, domain rules) og standardiser autorisasjons-guards |
| Frontend-arkitektur | `App.tsx` (~56 KB) og gigantkomponenter (`FoodView.tsx`, `ContainerDetail.tsx`, `TaskBoardView.tsx`) | Tungvint å slå moduler av/på, treg vedlikeholdbarhet og tett tilstandskobling | Domeneorientert `frontend/src/features/<domene>/`, slank `App.tsx` som applikasjonsskall og lazy-loaded modulvisninger |
| Frontend-typer & i18n | Én `domain.ts` (~24 KB) og én `translations.ts` (~38 KB) | Alle moduler laster alt, og navnekonflikter øker | Splitte typer og oversettelser per domene med felles aggregat |
| Infrastruktur & lagring | Direkte koblinger i `media_service.py` og frittstående `ha_importer.py` | Vanskelig å bytte lagringsbackend (lokal disk vs. S3) eller skru av lokale integrasjoner i sky | Tynt lagringsadapter (`StorageBackend`) og eksplisitt integrasjonsgrense |
| Modulstyring | Alle funksjonsområder er alltid på i UI og API | Overveldende for nye brukere og vanskelig å skille kjerne fra valgfrie moduler | Modulregister med `SpaceModuleConfig` (feature flags per Space) |

---

## 3. Målbilde: Modulær monolitt med tydelige domener

### 3.1 Domenekart for PRP

Funksjonaliteten deles i to tydelige kategorier:

- **Kjerneplattform (alltid aktiv):**
  - `auth` & `identity` (autentisering, `subject_id`, fremtidig `UserAccount` vs. `MemberProfile`)
  - `spaces` (tenant-grense, medlemskap, roller, modulaktivering)
  - `events` (append-only hendelseslogg med pseudonym `actor_id`)
  - `media` (filhåndtering via `StorageBackend`, EXIF-stripping)
  - `search` (globalt søk som respekterer `space_id` og aktive moduler)
- **Valgfrie forretningsmoduler (kan skrus av/på per Space):**
  - `inventory` (containers, items, templates, lifecycle)
  - `tasks` (tasks, `task_seed`, kunnskapsbase, oppgavekjeder, quests)
  - `procurement` (handlelister, påfyll, handleturer)
  - `food` (food-lager, utløpsdatoer, svinn, recipes, måltidsplan)
  - `integrations` (f.eks. Home Assistant-importør, fremtidige adaptere)
  - *Kommende moduler:* `people` (`MemberProfile`, preferanser, husholdningsroller), `economy` (valgfritt senere)

### 3.2 Foreslått mappestruktur – Backend

I stedet for en risikabel «big bang»-overgang til helt ny katalogstruktur, anbefales en kontrollert to-trinns overgang der `app/models/` og `app/schemas/` gjøres om fra enkeltfiler til Python-pakker med re-eksporter, samtidig som store tjenester deles opp:

- `app/core/`
  - `auth.py`, `authorization.py` (sentrale Space- og modul-guards), `storage.py` (`StorageBackend`-grensesnitt + `LocalStorageBackend`), `module_registry.py`
- `app/models/`
  - `__init__.py` (eksporterer alle ORM-modeller slik at Alembic `env.py` og eksisterende imports fungerer uten brudd)
  - `base.py` (felles mixins: `TimestampMixin`, `SpaceScopedMixin`)
  - `identity.py` (brukere, `Space`, medlemskap, modulkonfigurasjon)
  - `inventory.py` (containere, gjenstander, maler, livssyklus)
  - `tasks.py` (oppgaver, kjøringer, kjeder, kunnskap, quests)
  - `procurement.py` (innkjøp, lister, turer)
  - `food.py` (matlager, svinn, oppskrifter, måltidsplan)
  - `events.py` og `media.py`
- `app/schemas/`
  - Samme domeneinndeling som `app/models/`, med `__init__.py` som re-eksporterer midlertidig til alle interne imports er oppdatert.
- `app/services/`
  - Store tjenester splittes i underpakker ved behov, f.eks. `app/services/tasks/` (`definitions.py`, `executions.py`, `chaining.py`, `seeding.py`) og `app/services/food/` (`inventory.py`, `waste.py`, `recipes.py`, `meal_plan.py`).

### 3.3 Foreslått mappestruktur – Frontend

Flytt fra flate `components/`- og `api/`-mapper til domeneorienterte feature-mapper, samtidig som delte byggesteiner beholdes i `components/ui/`:

- `frontend/src/app/` – Slankt applikasjonsskall (`AppShell.tsx`, navigasjon styrt av aktive moduler, ruting, globale modaler)
- `frontend/src/shared/` – `api/http.ts`, `components/ui/` (`ModalShell`, `ModuleHeader`, `SegmentedTabs`), felles hooks, felles i18n-rammeverk
- `frontend/src/features/`
  - `spaces/` (`SpaceSwitcher`, `CreateSpaceModal`, ny modul-innstillinger-visning)
  - `inventory/` (`ContainerTree`, `ContainerDetail` delt i delkomponenter, item-/container-modaler, plassering)
  - `tasks/` (`TaskBoardView` delt opp, `TodayView`, `TaskDefinitionModal` delt i steg/seksjoner, `RewardsPanel`)
  - `food/` (`FoodView` delt i undervisninger: lager, svinn, oppskrifter, måltidsplan)
  - `procurement/` (`ProcurementView`, `ProcurementItemModal`, `CompleteTripModal`)
  - `activity/` (`ActivityFeed` delt i filter, tidslinje og hendelseskort)
  - `integrations/` (`HAImportModal`)

---

## 4. Arkitekturforberedelser for flerbruker, GDPR og eventuell tjenestedrift

Disse tiltakene bør bakes inn som en del av oppryddingen, fordi de er svært billige å etablere nå og svært dyre å ettermontere når persondata først er i produksjon.

### 4.1 Modulregister og feature flags per Space

- Opprett en enkel konfigurasjonstabell (f.eks. `space_modules`) med kolonnene: `space_id`, `module_key`, `enabled`, `config_json`, `updated_at`.
- Lag en backend-dekoratør/guard (`require_module_enabled(space_id, "food")`) som returnerer tydelig `403` (`code: "MODULE_DISABLED"`) hvis en deaktivert modul kalles av et autorisert Space-medlem.
- La frontend hente listen over aktive moduler sammen med valgt Space, slik at menyvalg, hurtigknapper og globalt søk automatisk tilpasser seg.
- **Dobbel verdi:** I selvhostet modus slipper brukerne støy fra moduler de ikke bruker. I en fremtidig tjenestemodell blir samme tabell direkte koblingspunkt for pakker/tilgangsnivåer (entitlements).

### 4.2 Streng Space-isolasjon som systeminvariant

- Gjennomgå alle spørringer i `app/services/` og bekreft at `space_id` alltid filtreres eksplisitt – aldri bare via indirekte relasjoner eller klient-innsendt ID.
- Innfør en felles hjelpefunksjon eller `SpaceScopedMixin` på relevante modeller.
- Utvid `tests/test_authorization.py` med automatiserte kryss-Space-isolasjonstester for samtlige API-ressurser, inkludert `media`, `events`, `recipes` og globalt søk.

### 4.3 PII-hygiene og pseudonym hendelseslogg

- Gjennomgå `app/services/event_service.py` og alle kall som skriver til hendelsesloggen.
- **Regel:** Hendelses-payload (`events`) skal kun lagre stabile UUID-er (`actor_id`, `entity_id`, `space_id`) og tekniske diff-felter – aldri brukerens navn, e-postadresse eller frie personopplysninger i klartekst.
- Visningsnavn løses opp ved lesing (via bruker-/profiltabell) med trygg fallback (f.eks. «Tidligere medlem») dersom profilen senere slettes eller anonymiseres.

### 4.4 Lagringsadapter og mediehygiene

- Trekk filsystem-operasjoner ut av `app/services/media_service.py` til et lite grensesnitt: `put(key, data, content_type)`, `get(key)`, `delete(key)`.
- Implementer `LocalFilesystemStorage` som standard for selvhostet drift. Dette gjør en eventuell fremtidig `S3StorageBackend` til en isolert utvidelse uten endringer i forretningslogikk.
- Legg inn automatisk stripping av EXIF/GPS-metadata ved bildeopplasting i `media_service.py` slik at opplastede bilder fra hjemmet ikke lekker nøyaktige geografiske koordinater eller kamera-metadata.

### 4.5 Grunnmur for dataeksport

- Spesifiser et felles mønster der hver modul kan levere sine data for et gitt `space_id` (eller en gitt bruker) som strukturert JSON.
- Dette legger grunnen for både «Backup/Eksporter mitt Space» (viktig for selvhostere) og senere GDPR-innsyn/dataportabilitet (Art. 15 og 20).

---

## 5. Gjennomføringsplan i faser

Planen er delt i fem avgrensede faser som kan merges løpende uten langlivede feature-branches. Hver fase skal forlate `main` i en fullt fungerende, testbar tilstand.

### Fase 1: Sikkerhetsnett, arkitekturregler og modulregister (estimert: 1–2 økter) — **FULLFØRT**

- [x] Skriv en kort `ADR-0003`: Modulær monolitt, modulregister per Space og grenser for persondata under `docs/adr/` ([ADR-0003](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md)).
- [x] Kjør og verifiser nåværende baseline-testsuite (`pytest` + `scripts/e2e_browser_test.py`) og noter dekning.
- [x] Legg til Alembic-migrasjon `010_space_modules.py` for `space_modules` (med standardaktivering av eksisterende moduler for eksisterende Spaces slik at ingenting brekker).
- [x] Implementer `app/core/module_registry.py` og `require_module_enabled`-guard med tester (`403 MODULE_DISABLED`).

> **Verifikasjonsnotat (Fase 1):** Baseline (`184 passed`) utvidet til `188 passed` (20 testfiler; merk at `pytest-cov`/`coverage` ikke er installert i `.venv`), `tsc && vite build` grønn (`exit 0`), `alembic check` uten avvik, og 15-stegs Playwright E2E (`scripts/e2e_browser_test.py`) bestått mot isolert SQLite-database. Migrasjon `010_space_modules.py` og `app/core/module_registry.py` med `require_module_enabled` (`403 MODULE_DISABLED`) er satt i drift.

### Fase 2: Backend-opprydding – Modeller, skjemaer og store tjenester (estimert: 2–3 økter)

- [x] Konverter `app/models.py` til pakken `app/models/` med én fil per domene og full re-eksport i `app/models/__init__.py`. Verifiser `alembic check` / migrasjonshistorikk og alle tester.
- [x] Konverter `app/schemas.py` til pakken `app/schemas/` med én fil per domene og oppdater imports gradvis.
- [x] Splitt de største backend-filene i sammenhengende ansvarsområder:
  - `app/api/tasks.py` og `app/services/task_service.py` -> oppdeling i `app/api/tasks/` (`common.py`, `definitions.py`, `executions.py`) og `app/services/tasks/` (`common.py`, `knowledge.py`, `chaining.py`, `executions.py`, `definitions.py`) med bakoverkompatibel re-eksport i `app/services/task_service.py`.
  - `app/services/recipe_service.py` -> oppdeling i `app/services/recipes/` (`matching.py`, `crud.py`, `meal_plan.py`) med bakoverkompatibel re-eksport i `app/services/recipe_service.py`.
- [x] Trekk ut felles autorisasjons- og Space-scoping-hjelpere til `app/core/auth.py` og `app/core/authorization.py`, og verifiser kryss-Space-isolasjon i `test_authorization.py`.

> **Verifikasjonsnotat (Fase 2):** `app/models/`, `app/schemas/`, `app/core/auth.py` + `app/core/authorization.py`, `app/api/tasks/`, `app/services/tasks/` og `app/services/recipes/` er innført og verifisert. `alembic check` bekrefter null modell-avvik mot migrasjon 001–010 (`test_alembic_check_zero_model_drift`), AST-gjennomgangen tettet 4 manglende `space_id`-scoping-punkter, kryss-Space 404/IDOR- og scoping-testene er utvidet (`191 passed`), og `tsc && vite build` er grønn (`exit 0`).

### Fase 3: Infrastrukturadaptere og PII-hygiene (estimert: 1–2 økter)

- [x] Innfør `StorageBackend`-grensesnitt i `app/core/storage.py` (`LocalFilesystemStorage`, `InMemoryStorage`, path-traversal-vakt og konfigurerbar `get_storage_backend`) og refaktorer `app/services/media_service.py` og `app/api/media.py` til å bruke det.
- [x] Verifiser/styrk EXIF/GPS-stripping ved bildeopplasting med tilhørende enhetstest (GPS IFD `0x8825`, kamera/artist-tags, `exif`/`xmp`/`icc_profile` og korrekt EXIF-rotasjon).
- [x] Revider `app/services/event_service.py` og alle hendelsesutstedere (`PII_KEY_PATTERNS` + statisk AST-regresjonstest) for å sikre at ingen persondata (navn/e-post/kontakt/helse) skrives direkte i hendelses-payload.
- [x] Sjekk `app/services/ha_importer.py` og verifiser at integrasjonen er tydelig avgrenset som en valgfri modul (i tråd med `ADR-0001` og `integrations`-modulvakten).

> **Verifikasjonsnotat (Fase 3):** `app/core/storage.py` er innført og koblet inn i `media_service.py` og `app/api/media.py` uten lokal filsystem-kobling i API-laget. 7 nye tester i `tests/test_phase3_infra_and_pii.py` verifiserer `LocalFilesystemStorage`, `InMemoryStorage` (ende-til-ende via Media-API uten disk), GPS/EXIF/orienterings-stripping, `sanitize_payload()`-PII-redaksjon, statisk AST-audit av alle `emit_event`-kall og `ADR-0001`-isolasjon for `ha_importer.py` (`198 passed`, `tsc && vite build` grønn).

### Fase 4: Frontend-modularisering og dekomponering (estimert: 3–4 økter)

- [x] Etabler `frontend/src/features/` og `frontend/src/app/` med domeneorienterte mapper (`spaces`, `inventory`, `food`, `tasks`, `activity`) og bakoverkompatible re-eksporter i `components/`.
- [x] Slank `App.tsx` ved å trekke ut applikasjonsskall (`app/AppHeader.tsx`, `app/MobileBottomNav.tsx`, `app/MobileTreeSheet.tsx`, `app/AppModals.tsx`), lazy-loadede hovedvisninger (`React.lazy` + `Suspense`) og modulbasert visningsstyring styrt av `enabled_modules` (inkludert ny `features/spaces/SpaceModulesModal.tsx` for å skru `inventory`, `tasks`, `procurement`, `food` og `integrations` av/på per Space).
- [x] Bryt ned de største enkeltkomponentene til mindre, fokuserte delkomponenter:
  - `FoodView.tsx` (~98 KB) -> `features/food/` (`FoodView.tsx`, `FoodQuickCaptureBar.tsx`, `FoodStockTab.tsx`, `FoodLotRow.tsx`, `FoodRecipesTab.tsx`, `FoodMealPlanTab.tsx`, `foodBadges.tsx`).
  - `ContainerDetail.tsx` (~64 KB) -> `features/inventory/` (`ContainerDetail.tsx`, `ContainerHeaderBanner.tsx`, `SubContainerCard.tsx`, `ContainerItemRow.tsx`, `containerBadges.tsx`).
  - `TaskBoardView.tsx` (~52 KB) og `TaskDefinitionModal.tsx` (~48 KB) -> `features/tasks/` (`TaskBoardView.tsx`, `TaskReadyTab.tsx`, `TaskScheduledTab.tsx`, `TaskDefinitionsTab.tsx`, `taskBoardHelpers.tsx`, `TaskDefinitionModal.tsx`, `KcsListSection.tsx`, `TaskDefRecurrenceSection.tsx`, `TaskDefInventorySection.tsx`).
  - `ActivityFeed.tsx` (~48 KB) -> `features/activity/` (`ActivityFeed.tsx`, `activityVisuals.tsx`, `activityEventSummary.tsx`).
- [x] Splitt `types/domain.ts` (`types/identity.ts`, `inventory.ts`, `events.ts`, `media.ts`, `tasks.ts`, `procurement.ts`, `food.ts`) og `i18n/translations.ts` (`i18n/types.ts`, `no.ts`, `en.ts`, `labels.ts`) i domenefiler med lettvekts indeks.

> **Verifikasjonsnotat (Fase 4):** `types/domain.ts`, `i18n/translations.ts`, `App.tsx`, `FoodView.tsx`, `ContainerDetail.tsx`, `TaskBoardView.tsx`, `TaskDefinitionModal.tsx` og `ActivityFeed.tsx` er splittet i domeneorienterte mapper med `React.lazy` code-splitting og Space-modulstyring (`SpaceModulesModal`). `tsc && vite build` er grønn (`exit 0`) med code-splittede modul-chunks, og `pytest` er grønn (`198 passed`).

### Fase 5: Verifisering og klargjøring for MemberProfile (estimert: 1 økt)

- [x] Full gjennomkjøring av backend-tester (`pytest`), TypeScript-typekontroll (`tsc --noEmit`), produksjonsbygg (`vite build`) og E2E-skript (`scripts/e2e_browser_test.py`).
- [x] Verifiser oppgradering mot kopi av produksjonsdata (migrasjon `010` + bakoverkompatibilitet).
- [x] Oppdater `.antigravity/rules.md` og `README.md` med de nye modulgrensene og kodereglene, slik at fremtidig AI-assistert og manuell utvikling automatisk følger ny struktur.

> **Verifikasjonsnotat (Fase 5):** `.antigravity/rules.md` og `README.md` er oppdatert med modulgrensene for backend og frontend, `space_modules`, `StorageBackend`, `ADR-0001` og PII-regler (`ADR-0003`). Migrasjon `003 -> 010_space_modules` er verifisert på en engangskopi av `prp_dev.db` uten feil (`20` Spaces, `58` items, `312` events, `100` backfillede `space_modules`-rader). Hele backend-testsuiten (`198 passed`), TypeScript + produksjonsbygg (`tsc && vite build`, `exit 0`) og den fulle Playwright E2E-suiten (`scripts/e2e_browser_test.py`: alle 12 nettlesersteg, 8 negativ-/sikkerhetstester, append-only hendelsestriggere og backup/restore, `exit 0`) passerte grønt.

---

## 6. Sjekkliste (Definition of Done) før MemberProfile påbegynnes

- [x] Ingen enkeltfil i `app/models/`, `app/schemas/` eller `frontend/src/features/` samler på tvers av urelaterte domener.
- [x] Space-modulregister (`space_modules`) er i drift i både backend og frontend, med mulighet til å skru av/på minst `food`, `procurement` og `integrations` (samt `inventory` og `tasks`).
- [x] Kryss-Space-autorisasjonstester dekker samtlige eksisterende ressurser, inkludert `media` og `events`.
- [x] Hendelsesloggen lagrer kun pseudonyme ID-er (`actor_id`), ingen persondata i klartekst.
- [x] `media_service.py` bruker `StorageBackend`-abstraksjon og stripper EXIF-metadata fra opplastede bilder.
- [x] De største frontend-komponentene (`FoodView`, `ContainerDetail`, `App`, `TaskBoardView`) er brutt ned i modulære feature-mapper.
- [x] Hele testsuiten (`pytest` + E2E) passerer grønt uten nye advarsler.
- [x] `.antigravity/rules.md` dokumenterer den nye modulstrukturen og reglene for `space_id`-scoping og PII.

---

## 7. Neste steg etter opprydding: Overgang til MemberProfile

Når sjekklisten over er oppfylt, er grunnmuren klar for neste design- og spesifikasjonsfase:

- Skille tydelig mellom `UserAccount` (autentisering og innlogging) og `MemberProfile` (mennesker og eventuelle passive aktører som barn/gjester i et Space).
- Definere synlighets- og tilgangsnivåer for persondata (f.eks. Space-delt profilinfo vs. beskyttede kostholds-/allergidata vs. private brukerdata).
- Innføre brukerstyrt dataeksport og anonymisert utmelding/sletting av konto.
