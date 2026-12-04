# PRP — Future Capability Backlog

**Dokumenttype:** Opportunity / Discovery & Groomed Product Backlog  
**Status:** Groomed Backlog — **kandidater vurderes mot Definition of Ready før sprint-forpliktelse**  
**Sist oppdatert:** 2026-12-03 (`EPIC UX-2` levert og verifisert i kodebasen: `PRP-UX-005`, `PRP-CAP-023B`, `PRP-CAP-022` — `184/184` Pytest-tester, `npm run build` og Playwright E2E på mobil & desktop; neste fokus er `PRP-CAP-035` + `EPIC 6`)  
**Neste fokus (`EPIC 6` — Personvern & Economy Foundations):** Innføre `visibility` (`SPACE | PRIVATE`) og `owner_user_id` på `Event` (`PRP-CAP-035`) før økonomi-forpliktelser, eiendels-TCO og anskaffelsesplanlegging (`PRP-CAP-036`), basert på funn fra *Discovery Gate 1 & 2*.  
**Levert i `EPIC UX-2` (`DONE` i kode):** Mobil-ergonomi med bunnskuffer og 1-trykks beholdningsbekreftelse (`PRP-UX-005`), romisolert bildeopptak med EXIF/GPS-fjerning, WebP-miniatyrbilder og lightbox (`PRP-CAP-023B`, Alembic `009_media_attachments`) samt valgfrie/skjulbare Data Quality Quests (`PRP-CAP-022`).  
**Levert i `EPIC UX-1` (`DONE` i kode):** Grensesnittopprydding og ro (`PRP-UX-003`), samlet «Hjem & I dag»-overblikk med 5-faners navigasjon (`PRP-UX-004`), tospråklig grensesnitt `NO`/`EN` (`PRP-UX-006`) og «Start fra scratch» med `SpaceSwitcher` & `OnboardingWelcomeCard` (`PRP-UX-007`, `179/179` Pytest).  
**Levert i EPIC 4 & 5 (`DONE` i kode):** Matbeholdning, presisjonsnivåer, multi-lot FEFO, hard allergen-invariant (`UNKNOWN` ≠ trygg), matsvinn og delte livssyklusvarsler (`PRP-CAP-020`, `PRP-CAP-033`, Alembic `007_food_inventory_lifecycle`), samt oppskriftsbibliotek, «Hva kan jeg lage?»-rangering, `MealPlanEntry`, handlelistebro og «Lag mat nå» (`PRP-CAP-034`, Alembic `008_recipes_meal_mvp`; **Discovery Gate 2** pågår).  
**Levert i Sprint 3 (`DONE`):** Maler og guidet plassering (`PRP-CAP-021` `ItemTemplate` med `domain`-støtte `ASSET | CONSUMABLE | FOOD` og Alembic-migrasjon `006_item_templates`, og `PRP-CAP-013` `"Plasser i"`/`"Vis alt"` med maskinlesbar `"error_code"` og `"Passer ikke"`-forklaringer), samt tidligere leverte `PRP-CAP-031`, `PRP-UX-002` og `PRP-CAP-030` — verifisert med `160/160` Pytest-tester, `npm run build` og Playwright E2E.  
**Levert i EPIC 3 (`DONE` i kode):** Resource Acquisition & Restock (`PRP-CAP-005` & `PRP-CAP-032` — delt `inventory_service`, `unit_service`, `Decimal`-opprydding, Alembic-migrasjon `005_procurement_restock`, mobil-først handleliste & 1-klikks handletur; Discovery Gate 1 pågår).  
**Levert i Sprint 2 (`DONE`):** Oppgave-, kunnskaps- (KCS), kjede- og belønningssystem (`PRP-CAP-025` til `PRP-CAP-029` / [Task System Spec](spesifikasjon_og_backlog_task_system.md) `WP-1`–`WP-6`, verifisert med `147` Pytest-tester og Alembic-migrasjon `004_task_system`).  
**Levert i Sprint 1 (`DONE`):** Livssyklus i bruk (`PRP-CAP-014`), progressiv berikelse med strukturerte felter (`PRP-CAP-002` + `PRP-CAP-020` Fase 1), automatiske kategori-ikoner (`PRP-CAP-023A`), klikkbare dokumentasjons-/KCS-lenker (`PRP-CAP-024A`) og batch-innliming (`PRP-CAP-018`).  
**Arkitekturhenvisninger:** [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md), [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md), [ADR-0003](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md), [Technical Modularization Plan](TECHNICAL_MODULARIZATION_PLAN.md), [Task System Spec](spesifikasjon_og_backlog_task_system.md), [Extended Product Vision: Food & Economy](EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md)

---

## 1. Hensikt

Beholde og strukturere produktmuligheter uten å trekke umodne eller destruktive endringer inn i `v0.1.x` som ukontrollert omfang. Hver mulighet må gjennom Discovery, sjekk mot [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) (`P1`–`P4`), sikkerhetsvurdering (`space_id`-isolasjon, RBAC, append-only audit-events) og egen prioritering før implementering.

---

## 2. Prioriteringskoder & Status

- **DONE (Code Complete):** Implementert og verifisert med automatiske tester i kodebasen; venter eventuelt på produksjonssetting eller empirisk bruker-måling (dogfooding).
- **EPIC READY (Next Commitment Candidates):** Fullt groomet (DoR >= 6/7) med avklart `space_id`-isolasjon og append-only `events`, klar til gjennomføring så snart omfanget er bekreftet.
- **NEXT / Discovery & Refinement:** Aktuelt å spesifisere og trekke inn i etterfølgende planlagte epics (som `EPIC UX-1` og `EPIC UX-2`).
- **LATER / Explore (Parked):** Bevares som hypotese eller arkitekturretning uten fastlagt tidspunkt; krever at konkrete Discovery-gates og arkitekturblokkere løses først.
- **DEPENDENT:** Avhenger av dokumentert ekstern tilgang, personvern, tredjepartsvilkår eller modne domenekontrakter.

---

## 3. Leverte kapabiliteter (`DONE` i kodebasen)

| ID | Kapabilitet | Levert funksjonalitet | Verifikasjonsbevis | Gjenstående operasjonell gate |
|---|---|---|---|---|
| **PRP-CAP-001** | **Quick Capture i valgt container (`SC-01`)** | Navn-kun registrering med standardverdier (`1 pcs`, `AVAILABLE`), progressiv utvidelse (`Advanced properties`), `Save & Add Another` (`Ctrl+Enter`), sesjonsteller. | `AddItemModal.tsx`, `tests/test_quick_capture.py` | Gjennomføre `SC-01` dogfooding i reell bod/verksted (20 objekter) og måle faktisk tidsbruk og gjenfinnbarhet. |
| **PRP-OPS-001** | **Produksjonsklargjøring (EPIC 2 Deployment)** | Multi-stage `Dockerfile`, `docker-compose.prod.yml`, `Caddyfile.example`, daglig `pg_dump`-container og full utrullingsrunbook for Proxmox + Caddy + Authentik. | `PRODUCTION_DEPLOYMENT_RUNBOOK.md`, `tests/test_production_deployment.py` | **OPS-GATE-01:** Faktisk utrulling på Proxmox LXC mot PostgreSQL 14+ og Authentik forward-auth. |
| **PRP-UX-001** | **Drag-and-Drop Hierarki & Scoped Activity Feed** | Dra-og-slipp flytting av containere og gjenstander med syklusbeskyttelse i tre og detaljvisning, samt filtrert hendelseslogg per valgt container/item. | `scripts/test_drag_and_drop.py`, `tests/test_activity_feed_scopes.py` | Ingen — inkludert i nåværende baseline. |
| **PRP-CAP-002** | **Progressiv berikelse (Strukturert metadata-editor)** | Strukturert nøkkel-verdi-editor (merke, modell, serienummer, dimensjoner, vekt, garanti, dokumentasjonslenke + egendefinerte rader og JSON-modus). | `StructuredMetadataEditor.tsx`, `AddItemModal.tsx`, `EditItemModal.tsx` | Levert i Sprint 1. |
| **PRP-CAP-014** | **Livssyklus, forbruk og utlån i bruk (`Maintain through use`)** | Alle 11 livssyklusstatuser gruppert i *Active* vs. *Depleted/Archived*, hurtigknapper (`+1`/`-1`) for antall direkte på raden, og filter for forbrukte/arkiverte gjenstander. | `ContainerDetail.tsx`, `tests/test_sprint1_capabilities.py` | Levert i Sprint 1. |
| **PRP-CAP-018** | **Bulkregistrering via flerlinje-innliming / sesjon** | Atomisk `POST .../items/batch`-endepunkt og `Batch Paste`-modus i `AddItemModal` med støtte for valgfrie antallsprefikser (f.eks. `4x Sikringer 16A`). | `app/api/items.py`, `AddItemModal.tsx`, `tests/test_sprint1_capabilities.py` | Levert i Sprint 1. |
| **PRP-CAP-023A** | **Automatiske kategori-ikoner & ikonvelger (`FR-04` Fase A)** | Automatisk tildeling av kategori-ikon basert på tags/navn (verktøy, elektronikk, kabler, batteri, server, etc.) + valgfri manuell ikonoverstyring i `item_metadata.icon`. | `frontend/src/utils/itemIcons.tsx`, `ContainerDetail.tsx` | Levert i Sprint 1. (Fase B: bildeopplasting levert i `PRP-CAP-023B` / `EPIC UX-2`). |
| **PRP-CAP-024A** | **Dokumentasjons- og KCS-lenker på gjenstander (`FR-05` Fase A)** | Støtte for `doc_url` / `manual_url` / `kcs_url` i strukturert metadata med direkte 1-klikk `Manual / Doc ↗`-knapp på gjenstandsraden. | `StructuredMetadataEditor.tsx`, `ContainerDetail.tsx` | Levert i Sprint 1. (Fase B: lokal PDF-opplasting ligger i `NEXT` som `PRP-CAP-024B`). |
| **PRP-CAP-025** | **Quick Task Capture & Progressiv KCS-kunnskapsbase (`WP-1`–`WP-6`)** | Hurtigopprettelse (`DRAFT`) med kun tittel, sjekkliste-steg, fallgruver og utstyr i `TaskCompletionModal`, KCS-status (`DRAFT`/`VERIFIED`) og filtrerbar kunnskapsbase i `Oppgaver & KCS`. | `app/models.py`, `app/api/tasks.py`, `TaskBoardView.tsx`, `TaskCompletionModal.tsx`, `tests/test_task_system.py` | Dogfooding i husstanden i 2 uker for å måle KCS-forbedring og opplevd nytte av forhåndsseedede maler (`23` stk). |
| **PRP-CAP-026** | **Smart Recurrence Engine (`FIXED`, `FLOATING`, `TRIGGER`)** | RFC 5545 `RRULE`-gjentakelse (`python-dateutil`), flytende intervaller fra `completed_at`, `SNOOZED` som bevarer aktiv instans, og `SKIPPED` med 0 poeng som genererer neste ordinære intervall og bryter kjeder. | `app/services/task_service.py`, `tests/test_task_system.py` | Dogfooding av `FIXED`/`FLOATING`-rytmer over én full kalendersyklus. |
| **PRP-CAP-027** | **Task Chaining Engine & DAG-syklusvalidering** | Kjedede flertrinnsprosesser (f.eks. klesvask og tørketrommel) med `SCHEDULED`-nedtelling, automatisk promotering, DFS DAG-validering (`400 Bad Request` ved syklus) og idempotent seed-katalog (`10` regler). | `app/services/task_service.py`, `app/services/task_seed_service.py`, `scripts/seed_tasks.py`, `tests/test_task_system.py` | Verifisert i enhets-/API-tester og nettleser; krever praktisk utprøving av klesvask-kjeden i drift. |
| **PRP-CAP-028** | **Task-to-Inventory Ressurskobling & Auto-forbruk** | `TaskResourceRequirement`-kobling mot `items.id` som atomisk trekker `quantity_needed` (clampet til `>= 0.00`), setter status `CONSUMED` ved 0 og emitterer `ITEM_UPDATED`-event ved fullføring. | `app/models.py`, `app/services/task_service.py`, `tests/test_task_system.py` | Levert; UI-kobling levert i `PRP-CAP-030`. |
| **PRP-CAP-029** | **Rettferdig oppgavefordeling & Uforanderlig `RewardLedger`** | `DIRECT`, `ROUND_ROBIN` og `BOUNTY_POOL` per `Space`, `+20 %` fristbonus på kjedede oppgaver, innløsning av poeng og append-only `reward_ledger`-beskyttelse (`UPDATE`/`DELETE` blokkert). | `app/models.py`, `migrations/versions/004_task_knowledge_chaining_system.py`, `TaskBoardView.tsx`, `tests/test_task_system.py` | Verifisert i kode og tester; flertallsbruker-testing av `ROUND_ROBIN` i husstand gjenstår. |
| **PRP-CAP-030** | **Strukturert Oppgavemal-editor & UX-paritet (`UX-1`–`UX-4`)** | Opprette oppgaver med `+ Detaljer` rett fra hurtigloggen (`UX-1`), og dobbeltklikk / `Rediger`-knapp (`UX-2`) på alle oppgavekort (`Klar nå`, `Pågår / Venter`, `Kunnskapsbase & Maler`) via `TaskDefinitionModal` for KCS-steg, fallgruver, `RecurrenceRule` og lagerkobling (`container_id`, `asset_id`, `TaskResourceRequirement`). | `TaskDefinitionModal.tsx`, `TaskBoardView.tsx`, `frontend/src/api/tasks.ts`, `npm run build` | Verifisert lokalt i kodebasen og nettleser. |
| **PRP-UX-002** | **Global togglebar `RewardLedger` (Poengoversikt) i header & «Mer»-meny** | Autentisert bruker fra `GET /api/auth/me` i header, poengsum rett bak bruker som global toggle for utskilt `RewardsPanel` på tvers av moduler (`< 2xl` gjensidig utelukkende med `ActivityFeed`, `>= 2xl` samtidig), konsekutiv rekkefølge (`Rewards`, `Activity`, `Dark Mode`) og «Mer»-meny sist i header (`Oppdater data`, `Import HA`, `Seed standardkatalog`). | `RewardsPanel.tsx`, `HeaderMoreMenu.tsx`, `frontend/src/api/auth.ts`, `App.tsx`, `TaskBoardView.tsx`, `npm run build` + Playwright-verifisering | Verifisert lokalt i kodebasen og nettleser (`1280x800` & `1600x900`, lys/mørk modus). |
| **PRP-CAP-031** | **Toveis Kontekstbro mellom Lager (`Container`/`Item`) og Oppgaver (`Tasks`)** | `container_id`/`asset_id`/`include_subcontainers`-filtrering med `space_id`-isolasjon, `container_path`, `asset_container_id` og lav-beholdning-berikelse (`is_low_stock`, `has_low_stock_resources`, `low_stock_resource_count`) i task-API; inline `ContainerTasksSection` og teller-badges i `ContainerDetail` (forhåndsutfylt opprettelse, fullfør/start/rediger); klikkbare lokasjonspiller, kontekstfilter-banner og klikkbare lav-beholdning-varsler i `TaskBoardView` med sømløs kryssnavigasjon i `App.tsx`. | `app/api/tasks.py`, `app/schemas.py`, `tests/test_context_bridge.py`, `ContainerTasksSection.tsx`, `ContainerDetail.tsx`, `TaskBoardView.tsx`, `App.tsx`, `npm run build`, `151/151` pytest + Playwright E2E | Verifisert lokalt i kodebasen og nettleser (lys/mørk modus, fullflyt `Vaskemaskin` + `Color-vaskemiddel`). |
| **PRP-CAP-005** | **Tverrgående Handleliste & 1-klikks Mottak (`Procurement` — EPIC 3)** | Delt `inventory_service`, `unit_service` (masse/volum/antall), `Decimal`-presisjon, `shopping_trips` + `procurement_items` (Alembic `005`), 1-felts Quick Capture (`UX-1`), mobil-først handleliste med offline `localStorage`-kø/retry, `UX-2`/`UX-3`-modaler, 1-klikks «Fullfør handletur» som atomisk mottar varer i koblet `Item` eller `preferred_container_id`, pluss `+ Handleliste`-knapp fra lager og `restock_threshold` i `StructuredMetadataEditor`. | `app/services/inventory_service.py`, `app/services/unit_service.py`, `app/services/procurement_service.py`, `app/api/procurement.py`, `migrations/versions/005_procurement_restock.py`, `ProcurementView.tsx`, `CompleteTripModal.tsx`, `tests/test_procurement.py`, `157/157` pytest, `npm run build`, Playwright E2E (`1280x800` + `390x844`) | **Discovery Gate 1:** 14 dagers praktisk bruk i egen husholdning (vedlikehold ≤ 10 min/uke). |
| **PRP-CAP-032** | **Automatisk Restock-forslag ved Lav Beholdning fra Oppgaveforbruk (EPIC 3)** | Idempotent `SUGGESTED`-forslag i `procurement_items` når `PRP-CAP-028` eller manuell nedjustering trekker `Item.quantity` til `0` (`CONSUMED`) eller under `item_metadata.restock_threshold`, med 1-klikks godkjenning/avvisning i `ProcurementView` og `PROCUREMENT_SUGGESTED`-event. | `app/services/procurement_service.py`, `app/services/task_service.py`, `tests/test_procurement.py`, Playwright E2E | Inngår i **Discovery Gate 1** (14 dager). |
| **PRP-CAP-021** | **Gjenbrukbare Templates / Blueprints (`FR-02`)** | `ItemTemplate`-modell med `domain` (`ASSET \| CONSUMABLE \| FOOD`) uten obligatorisk FK på `items` (`P1`), Alembic `006_item_templates`, CRUD/seed/from-item API, 1-klikks malvelger i `AddItemModal`, `"Lagre som mal"` i `EditItemModal`, full `UX-1`–`UX-4` malforvaltning i `ItemTemplatesModal` (`Gjenstandsmaler` i `HeaderMoreMenu`) og formaterte hendelser i `ActivityFeed`. | `app/models.py`, `migrations/versions/006_item_templates.py`, `app/services/template_service.py`, `app/api/templates.py`, `ItemTemplatesModal.tsx`, `AddItemModal.tsx`, `EditItemModal.tsx`, `tests/test_sprint3_completion.py`, `160/160` pytest, `npm run build` + Playwright E2E | Verifisert i kodebasen og nettleser; harmonisert mot Food og oppskrifter i EPIC 4–5. |
| **PRP-CAP-013** | **Guidet plassering, lokalisering (`"Plasser i"` / `"Vis alt"`) og standardforslag** | Maskinlesbar `"error_code"` på valideringsfeil (`400 Bad Request`) ved flytting av container/gjenstand, norsk terminologi (`"Plasser i"`, `"Plasser her"`, `"Passer ikke"`), `"Vis alt"`-toggle med inkompatible mål i lav opasitet og forklarende tooltips i `MoveItemModal` og `MoveContainerModal`, samt oppdaterte DnD-badges. | `app/api/containers.py`, `app/services/inventory_service.py`, `app/api/items.py`, `frontend/src/utils/placement.ts`, `GuidedPlacementSelector.tsx`, `MoveItemModal.tsx`, `MoveContainerModal.tsx`, `ContainerTree.tsx`, `ContainerDetail.tsx`, `tests/test_sprint3_completion.py`, Playwright E2E | Verifisert i kodebasen og nettleser. |
| **PRP-CAP-020** | **Utvidet Life-cycle: Proaktive varsler for service, garanti og utløp (`FR-01` Fase 2 — EPIC 4)** | Samlet proaktiv varslingsmotor (`lifecycle_service`) for `expiry_date`, `warranty_until` og `next_service_date` på tvers av `ASSET`, `CONSUMABLE` og `FOOD` (`GET /lifecycle/alerts`), med idempotent 1-klikks opprettelse av `TaskDefinition` + `TaskInstance` (`POST /lifecycle/alerts/create-task`) og `LifecycleAlertsBanner` i `FoodView` og `TaskBoardView`. | `app/services/lifecycle_service.py`, `app/api/lifecycle.py`, `LifecycleAlertsBanner.tsx`, `FoodView.tsx`, `TaskBoardView.tsx`, `tests/test_epic4_food_lifecycle.py`, `166/166` pytest, `npm run build`, Playwright E2E (`1280x800` + `390x844`) | Verifisert i kodebasen og nettleser. |
| **PRP-CAP-033** | **Food Inventory, Presisjonsnivåer, FEFO & Matsvinn (EPIC 4)** | `Item.domain` (`ASSET \| CONSUMABLE \| FOOD`), `template_id`, `precision_level` (`CONFIRMED \| ESTIMATED \| AVAILABLE_ONLY \| UNCONFIRMED`) og valgfri generisk `TaskResourceRequirement` (`007_food_inventory_lifecycle`), multi-lot FEFO-trekk og aggregert restock-sjekk med `unit_service`, lot-splitting ved mottak, hard allergen-invariant (`UNKNOWN` inntil eksplisitt verifisert), `FOOD_WASTED`-hendelser og dedikert 4. fane (`Mat & Holdbarhet` / mobil `Mat`) med standard `exclude_domain=FOOD`-støyfilter i `Lager & Bokser` og `GlobalSearchModal`. | `app/services/food_service.py`, `app/api/food.py`, `migrations/versions/007_food_inventory_lifecycle.py`, `app/services/procurement_service.py`, `app/services/task_service.py`, `FoodView.tsx`, `FoodWasteModal.tsx`, `App.tsx`, `tests/test_epic4_food_lifecycle.py`, `166/166` pytest, `npm run build`, Playwright E2E (`1280x800` + `390x844`) | Verifisert i kodebasen og nettleser. |
| **PRP-CAP-034** | **Food MVP Completion: Oppskrifter, Middagsforslag & Handlelistebro (EPIC 5)** | Standalone `Recipe` + `RecipeIngredient` + `MealPlanEntry` (`008_recipes_meal_mvp`, ikke subtype av `TaskDefinition`), matlagingsenheter (`ts`/`ss`/`dl`), `P1` hurtigregistrering + 7 norske startoppskrifter, dynamisk porsjonsskalering & sanntids beholdningsmatch (`AVAILABLE`/`UNCERTAIN`/`PARTIAL`/`MISSING`), regelbasert «Hva kan jeg lage?»-rangering med hard allergen-invariant (`UNKNOWN` ≠ trygg), idempotent handlelistebro (`source="MEAL_PLAN"`), 1-klikks «Lag mat nå» med FEFO-trekk + valgfri Rester-lot og KCS-oppdatering, valgfri oppgavebro (`create-task`) samt 3 delvisninger inne i `FoodView.tsx`. | `app/services/recipe_service.py`, `app/api/recipes.py`, `app/services/unit_service.py`, `migrations/versions/008_recipes_meal_mvp.py`, `RecipeModal.tsx`, `CookRecipeModal.tsx`, `MealPlanEntryModal.tsx`, `FoodView.tsx`, `tests/test_epic5_recipes_meals.py`, `173/173` pytest, `npm run build`, Playwright E2E (`1280x800` + `390x844`) | **Discovery Gate 2:** 14 dagers praktisk bruk (*«From Inventory to Dinner»*) parallelt med `EPIC UX-2`. |
| **PRP-UX-003** | **Grensesnittopprydding, Handlingsro, Lesbarhet & Konsistent Kort-/Raddesign (`EPIC UX-1`)** | `ActivityFeed` lukket som standard, felles `ModuleHeader` & `SegmentedTabs`-primitiver, inline `UX-1` hurtigregistrering i `ContainerDetail`, unntaksbaserte statuspiller (skjult `AVAILABLE` på vanlige rader), rene metadata-sammendrag uten rå `font-mono` nøkkel-verdi-dump, roligere fargebruk på faner/knapper og bevart `UX-2` + `Invariant 5`. | `ModuleHeader.tsx`, `SegmentedTabs.tsx`, `App.tsx`, `ContainerDetail.tsx`, `ContainerTasksSection.tsx`, `FoodView.tsx`, `TaskBoardView.tsx`, `ProcurementView.tsx`, `npm run build`, Playwright E2E | Verifisert i kodebasen og nettleser. |
| **PRP-UX-004** | **Samlet Operativt Overblikk («Hjem & I dag») & 5-faners Navigasjon (`EPIC UX-1`)** | Ny `TodayView` som rolig startflate på tvers av varsler, oppgaver, dagens måltid/oppskrift og handleliste (med 1-klikks modulnavigasjon og responsiv 5-faners desktop-/mobilnavigasjon), og automatisk `OnboardingWelcomeCard` når et `Space` er tomt. | `TodayView.tsx`, `App.tsx`, `npm run build`, Playwright E2E (`1280x800` + `390x844`) | Verifisert i kodebasen og nettleser. |
| **PRP-UX-006** | **Tospråklig Grensesnitt & Språkvelger (`NO` / `EN`) på tvers av moduler (`EPIC UX-1`)** | Lettvekts `I18nProvider` / `useI18n()` (`prp-locale` i `localStorage`) som samler og ensretter UI-tekst på norsk og engelsk på tvers av app-skall, alle moduler, `ActivityFeed`, `RewardsPanel`, statusetiketter og primære modaler via språkvelger i `HeaderMoreMenu` og `OnboardingWelcomeCard`. | `frontend/src/i18n/translations.ts`, `frontend/src/i18n/I18nContext.tsx`, `HeaderMoreMenu.tsx`, `OnboardingWelcomeCard.tsx`, `main.tsx`, Playwright E2E | Verifisert i kodebasen og nettleser (`NO` ↔ `EN`). |
| **PRP-UX-007** | **«Start fra scratch» Guidet Onboarding & Space-velger / Nytt tomt Space (`EPIC UX-1`)** | `GET /api/spaces` & `POST /api/spaces` med streng medlemskapsisolasjon og append-only `SPACE_OWNERSHIP_INITIALIZED`-event, menneskelesbar `SpaceSwitcher` i headeren (erstatter rå UUID-input) for å opprette helt tomme Spaces uten demo-data, og 3-trinns `OnboardingWelcomeCard` med valgfritt første område + valgfrie startpakker. | `app/api/spaces.py`, `app/api/auth.py`, `app/schemas.py`, `SpaceSwitcher.tsx`, `OnboardingWelcomeCard.tsx`, `tests/test_spaces_and_onboarding.py`, `179/179` pytest, Playwright E2E | Verifisert i backend-tester og live nettleserflyt. |
| **PRP-UX-005** | **Mobil-ergonomi, Bunnskuffer & 1-trykks Beholdningsbekreftelse (`EPIC UX-2`)** | Responsiv mobilplukk-skuff (`mobile-container-tree-sheet`) på `< md` slik at `ContainerDetail` får full bredde på telefon (`390px`), bunnskuffer/overlegg for `RewardsPanel`, `ActivityFeed` og primære modaler (`UX-3`), berøringsflater `≥ 44px` og 1-trykks `Bekreft` på usikker beholdning uten å røre `allergen_state` (`Invariant 5`). | `App.tsx`, `ModalShell.tsx`, `ContainerDetail.tsx`, `FoodView.tsx`, `RewardsPanel.tsx`, `ActivityFeed.tsx`, `tests/test_epic_ux2_mobile_media_quests.py`, Playwright E2E (`390x844`) | **Discovery Gate 1 & 2:** Praktisk feltvalidering på mobil i bod/butikk/kjøkken. |
| **PRP-CAP-023B** | **Bildeopptak, Miniatyrbilder & Lightbox (`FR-04` Fase B — `EPIC UX-2`)** | `MediaAttachment` (`009_media_attachments`) for `Item`, `Container` og `Recipe`, server-side `Pillow`-validering (maks `10 MB`), automatisk EXIF-rotasjon + full EXIF/GPS-fjerning til WebP (`≤ 1600px` + `160×160` thumbnail), `space:read`-beskyttet visning, Docker-volum `/data/uploads`, kamerafangst (`capture="environment"`) og klikk-til-zoom lightbox. | `app/models.py`, `app/services/media_service.py`, `app/api/media.py`, `migrations/versions/009_media_attachments.py`, `MediaCaptureControl.tsx`, `ImageLightboxModal.tsx`, `tests/test_epic_ux2_mobile_media_quests.py`, Playwright E2E | Verifisert lokalt i kodebasen og nettleser; Docker-volum klargjort i `docker-compose.prod.yml`. |
| **PRP-CAP-022** | **Subtile, Skjulbare Data Quality Quests (`FR-03` — `EPIC UX-2`)** | 4 valgfrie datakvalitet-spor (`PHOTO_3`/`10`, `FOOD_CONFIRM_3`/`10`, `ASSET_ENRICH_5`/`15`, `KCS_VERIFY_1`/`5`) med idempotent innløsning (`DATA_QUALITY_QUEST_COMPLETED`) som skriver til eksisterende append-only `RewardLedger`, plassert utelukkende inne i `RewardsPanel` med `prp-quests-enabled`-bryter i `localStorage`. | `app/services/quest_service.py`, `app/api/quests.py`, `RewardsPanel.tsx`, `tests/test_epic_ux2_mobile_media_quests.py`, `184/184` pytest, Playwright E2E | Verifisert i kodebasen og nettleser. |

---

## 4. Groomed Kandidat-Backlog (`NEXT` / `LATER` / `DEPENDENT`)

Kandidatene nedenfor er sortert `#1`–`#19` etter anbefalt prioritetsrekkefølge basert på arkitekturavhengigheter, eksisterende plattformsynergi og gjeldende Discovery-gates (operasjonelle gates for 14-dagers husholdningsvalidering og `OPS-GATE-01` løper parallelt i Seksjon 3 og 5).

| # | ID | Mulighet | Ønsket brukerresultat | Fase | DoR | Viktigste ukjente / Discovery-gate / Krav før Sprint |
|---|---|---|---|---|---|---|
| **1** | **PRP-CAP-035** | **Private Event-synlighet & Personvern i delte `Space` (Forutsetning for EPIC 6 / Nutrition)** | Støtte `visibility` (`SPACE` \| `PRIVATE`) og `owner_user_id` på `Event` og `ActivityFeed` slik at private økonomi- og kostholdshendelser ikke lekker til andre i samme husholdning | **`NEXT (Gate før EPIC 6)`** | 4/7 | Dagens `GET /api/spaces/<space_id>/events` returnerer alle hendelser til alle med `space:read`. Må løses før private data lagres i append-only `events`, uten å bryte `space_id`-isolasjon. |
| **2** | **PRP-CAP-036** | **Economy Foundations: Forpliktelser, TCO & Anskaffelsesplanlegging (EPIC 6)** | Faste forpliktelser, eiendels-TCO, anskaffelsesplanlegging og manuelt bekreftede saldobilder med handlingsrom uten bankintegrasjon | **`NEXT (EPIC 6)`** | 2/7 | **Gates:** `PRP-CAP-035` (privat `Event`-synlighet), eksakte desimaler/minste valutaenhet + eksplisitt `currency`, tidsstemplede saldobilder (unngå falsk trygghet), ingen dobbelttelling av overføringer/delte utgifter, skarp grense mot `RewardLedger`. |
| **3** | **PRP-CAP-024B** | **Lokal opplasting av PDF-manualer og vedlegg (`FR-05` Fase B)** | Laste opp PDF-datablader, kvitteringer og manualer direkte til PRP-serveren i stedet for kun eksterne URL-er | **`NEXT`** | 3/7 | **Høy synergi etter `EPIC UX-2`:** `MediaAttachment`, `PRP_UPLOADS_DIR` (`/data/uploads`) og `space:read`-sikret filstrømming fra `PRP-CAP-023B` er på plass og kan utvides direkte til `media_kind="DOCUMENT"` (PDF-validering). |
| **4** | **PRP-CAP-038** | **Alarmer, Push-varsler & Tidsstyrte Påminnelser** | Valgfrie aktive varsler/alarmer på mobil/desktop for tidskritiske oppgavekjeder (f.eks. klesvask ferdig), måltidsforberedelser og kritiske utløpsdatoer | **`LATER (Etter UX-gate)`** | 2/7 | **Utsatt etter tester-demo (2026-12-02):** `EPIC UX-1` & `UX-2` er levert i kode; tas opp etter at 14-dagers dogfooding bekrefter grunnleggende brukervennlighet og handlingsro uten varseltretthet. |
| **5** | **PRP-CAP-039** | **Kalenderintegrasjon (`iCal` / `CalDAV` / Ekstern Kalender)** | Eksport eller synkronisering av tidsfaste oppgaver, servicefrister og måltidsplan mot brukerens eksisterende kalender (`P4`) | **`DEPENDENT (Etter UX-gate)`** | 2/7 | **Utsatt etter tester-demo (2026-12-02):** Utsatt iht. `P4` og [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) til lokal arbeidsflyt er validert; bør starte med skrivebeskyttet, token-beskyttet `iCal`-feed før toveis synk vurderes. |
| **6** | **PRP-CAP-017** | **Home Assistant — videreutvikling** | Videreutvikle eksisterende HA-import ved reelt behov (f.eks. selektiv område-import, enhetsstatus eller hendelsesutløst `TRIGGER`-oppgave) | **`LATER`** | 3/7 | Hva mangler i dagens spesialintegrasjon? Ingen automatisk refaktorering uten konkret homelab-/brukerbehov. |
| **7** | **PRP-CAP-015** | **Duplikatkontroll og kildeproveniens** | Unngå dobbel import og kunne rette kildefeil på tvers av kilder | **`DEPENDENT (Gate før import)`** | 2/7 | Nøkler og matching på tvers av ordre/kvittering/API, personvern. Må være på plass før fil- eller automatiske importer (`PRP-CAP-008`–`011`). |
| **8** | **PRP-CAP-008** | **Kvitterings- eller CSV-import fra fil (Observasjons-staging)** | Skape strukturerte kjøps-/inventarobservasjoner fra CSV/PDF/bilde med forhåndsvisning før godkjenning | **`LATER`** | 3/7 | Parsingskvalitet, duplikatkontroll (`PRP-CAP-015`) og tydelig skille mellom *importert observasjon* og *bekreftet plassert i container*. |
| **9** | **PRP-CAP-012** | **Anskaffelses- og leveringslivssyklus** | Skille planlagt, plukket, betalt, levert og beholdningsført | **`LATER`** | 2/7 | Hendelsesgrenser, korreksjoner og idempotente varelinjer for flertrinnsbestillinger. |
| **10** | **PRP-CAP-037** | **Intelligent Tverrgående Planlegging, Kostholdsprofiler & Scenarioer (EPIC 7)** | Personlige kostholdsprofiler (`PRIVATE`), eventuell CSP-basert måltidsplanlegging, kostnadsoptimalisering og isolerte økonomiske scenarioer | **`LATER (EPIC 7)`** | 1/7 | **Gates:** `PRP-CAP-033`–`036` validert i bruk; CSP-solver innføres kun dersom regelbasert rangering møter påviste grenser og oppskriftsmetadata er tett nok; scenarioer skal aldri mutere faktisk tilstand. |
| **11** | **PRP-CAP-003** | **Fasong + relativ størrelse (`SC-04`)** | Omtrentlig romlig størrelse uten manuell oppmåling i millimeter | **`LATER`** | 2/7 | Er 3×3 formvalg + referanseslider forståelig og presist nok? Grovt volum alene er ikke nok til å avgjøre fysisk passform. |
| **12** | **PRP-CAP-004** | **Fysiske referanseobjekter** | Gjenkjennelige størrelsesankre og estimerte dimensjoner | **`LATER`** | 2/7 | Kildelisens, representativitet og tydelig markering av *estimert* vs. *bekreftet målt* (`P1`). |
| **13** | **PRP-CAP-019** | **Unified `Entity` Blueprint & Rigid Slot Mounting (`OCCUPIES_SLOT`)** | Modellere teknisk utstyr med dedikerte festepunkter/slots (`Monter i`), blåkopi-typer (`EntityType`), effektive dimensjoner ($W_e, H_e, D_e$) og graf-klare koblingstabeller | **`LATER (ADR-0002)`** | 2/7 | **Arkitektur-gate ([ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md)):** Må løse 4 blokkere før utførelse: (1) Bevare `P1` via standard/umålt `EntityType` og ubegrenset volum-fallback, (2) Legge til `space_id` på alle nye tabeller, (3) Legge til manglende `volumetric_capacity`-kolonne og eksisterende Item-felter, (4) Dokumentere migrerings- eller fasadestrategi. |
| **14** | **PRP-CAP-006** | **Strekkodeskanning i butikk / bod** | Identifisere og avkrysse varer eller slå opp beholdning med mobilkamera | **`LATER`** | 2/7 | Gevinst vs. ekstra skanning; produktdekning og feiltreff. |
| **15** | **PRP-CAP-007** | **Produktidentifikasjon og katalogoppslag (EAN/GTIN)** | Gjenbruke produktnavn, størrelse, modell og kategori fra strekkode | **`DEPENDENT`** | 1/7 | Datadekning, lisenser, EAN/GTIN-kvalitet, usikkerhet og kildeproveniens. |
| **16** | **PRP-CAP-009** | **E-postkvitteringer** | Fange ordrebekreftelser og kvitteringer uten dobbel inntasting | **`DEPENDENT`** | 1/7 | Brukerinitiert videresending først? E-posttilgang, samtykke, sikkerhet og `PRP-CAP-015`. |
| **17** | **PRP-CAP-010** | **Oda-ordreintegrasjon** | Gjenbruke varelinjer og leveringsstatus fra nettbutikken | **`DEPENDENT`** | 1/7 | Finnes dokumentert, autorisert tilgang for brukeren? Hva er faktisk levert vs. bestilt? |
| **18** | **PRP-CAP-011** | **REMA/Coop kvitteringsimport** | Gjenbruke eksisterende digital handlehistorikk | **`DEPENDENT`** | 1/7 | Eksport/API-rettigheter, format og vilkår; unngå uoffisiell scraping som standard. |
| **19** | **PRP-CAP-016** | **Generelt Integration Framework** | La flere leverandører levere observasjoner gjennom avgrensede adaptere | **`LATER (ADR-0001)`** | 1/7 | Utsatt iht. [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) til minst to reelle integrasjoner dokumenterer felles kontrakter. |

### 4.1 Groomet User Story: `PRP-UX-002` — Global togglebar `RewardLedger` (Poengoversikt) & Header-opprydding

- **ID:** `PRP-UX-002`  
- **Status:** `DONE` (Code Complete — 2026-11-30)  
- **Definition of Ready (DoR):** `7/7`  
- **Kilde:** Brukertest / første brukergjennomgang (2026-11-30)  
- **Kategori:** Tverrgående UX / App-skall  

#### User Story
> Som **innlogget bruker** i PRP ønsker jeg at **min poengsum vises i headerbaren rett bak brukerstatusen og fungerer som en global toggle-knapp for Poengoversikt (`RewardLedger`) på tvers av alle moduler**, og at sjeldne verktøy som **Import HA** og **Seed standardkatalog** samles i en **«Mer»-meny sist i headerbaren**, slik at jeg får mer arbeidsflate i *Oppgaver & KCS*, kontinuerlig oversikt over belønninger i både *Lager & Bokser*, *Oppgaver & KCS* og fremtidige moduler, samt en ryddig toppmeny der **Toggle Rewards**, **Toggle Activity Log** og **Toggle Dark Mode** ligger samlet etter hverandre.

#### Brukerproblem & Hypotese (`P1`–`P3`)
- **Problem:** `Poengoversikt` er i dag fastmontert (`lg:w-80`) inne i `TaskBoardView.tsx` (linje 993–1107). Den kan ikke skjules, stjeler horisontal bredde når `ActivityFeed` er åpen, og er helt utilgjengelig i *Lager & Bokser* og fremtidige moduler. Samtidig opptar engangs-/oppsettshandlinger (`Import HA` i headeren og `Seed standardkatalog` i oppgavetavlen) primær plass i brukergrensesnittet, og brukerstatusen i headeren viser i dag en hardkodet streng (`dev@prp.local`) i stedet for innlogget brukers identitet.
- **Hypotese (falsifiserbar):** En globalt tilgjengelig, lukkbar `Poengoversikt` kombinert med en ryddigere header gir større effektiv arbeidsflate i *Oppgaver & KCS*, økt relevans for belønninger på tvers av moduler (inkludert fremtidige *Data Quality Quests* i `PRP-CAP-022`), og lavere visuell støy uten ekstra registreringsfriksjon (`P1`/`P3`).

#### Ønsket rekkefølge på høyre side av headerbaren
`[Hurtigsøk (Ctrl K)]` → `[Space]` → `[Innlogget bruker]` → **`[Poengsum / Toggle Rewards]`** → **`[Toggle Activity Log]`** → **`[Toggle Dark Mode]`** → **`[Mer-meny (⋯ / ⋮)]`**

- **Toggle Rewards**, **Toggle Activity Log** og **Toggle Dark Mode** ligger umiddelbart etter hverandre.
- **Mer-meny** ligger aller sist på headerbaren.

#### Omfang
- **In Scope:**
  - Utskilling av `Poengoversikt` / `RewardLedger` til en gjenbrukbar sidepanel-komponent (`RewardsPanel`) i app-skallet (`App.tsx`).
  - Global poeng-toggle i headerbaren rett bak innlogget bruker, synlig og relevant i *Lager & Bokser*, *Oppgaver & KCS* og alle fremtidige moduler.
  - Henting av faktisk innlogget bruker og kapabiliteter fra eksisterende `GET /api/auth/me?space_id=...` (erstatter hardkodet `dev@prp.local` i headeren og gjør at headeren viser *innlogget brukers* poengsaldo).
  - «Mer»-meny sist i headerbaren som inneholder `Oppdater data` (global refresh av aktiv modul + `RewardsPanel` + `ActivityFeed`), `Import HA` og `Seed standardkatalog`.
  - Fjerning av frittstående `Import HA`- og `Refresh` (`RefreshCw`)-knapp fra primærheaderen i `App.tsx` og `Seed standardkatalog`-knapp fra `TaskBoardView.tsx`, samt oppdatering av tom-tilstandsteksten i `TaskBoardView.tsx` (linje 531).
  - Sanntidsoppdatering av poengsaldo og medlemsliste etter oppgavefullføring, innløsning og seeding, med full støtte for lys og mørk modus.
- **Out of Scope:**
  - Endringer i poengberegning (`RewardEngine`).
  - Nye belønningstriggere i *Lager & Bokser* (dekkes av `PRP-CAP-022`).
  - Backend-skjemaendringer eller Alembic-migrasjoner.
  - Omskriving av `HAImportModal`.

#### Akseptansekriterier (`AC-1`–`AC-6`)
- **AC-1 (Header-rekkefølge og Poeng-toggle):** Innlogget bruker viser autentisert e-post fra `GET /api/auth/me?space_id=...` (med ryddig fallback under lasting). Rett bak innlogget bruker ligger en klikkbar poeng-toggle (`data-testid="rewards-panel-toggle"`, `aria-pressed` / `aria-expanded`) som viser innlogget brukers gjeldende poengsaldo (f.eks. `🏆 120 p`, eller `0 p` ved 0 poeng). Deretter følger `Activity`-toggle (`data-testid="activity-feed-toggle"`) og `Dark Mode`-toggle (`data-testid="theme-toggle"`) umiddelbart etter hverandre, og til slutt `Mer-meny` (`data-testid="header-more-menu-toggle"`) sist på headerbaren (uten frittstående `Refresh`-knapp ved siden av).
- **AC-2 (Global, togglebar `Poengoversikt` / `RewardLedger`):** `Poengoversikt`-panelet trekkes ut fra `TaskBoardView.tsx` til en global komponent (`RewardsPanel.tsx`) rendret i `App.tsx`, synlig og togglebar i både **Lager & Bokser**, **Oppgaver & KCS** og fremtidige moduler. Panelet er lukket som standard (eller husker siste valg i `localStorage` med default `false`), har samme visuelle ramme som `ActivityFeed`, og beholder all eksisterende funksjonalitet (medlemsoversikt med visuell markering av innlogget bruker, «Løs inn poeng»-skjema, «Siste poenghendelser», oppdaterings- og lukkeknapp).
- **AC-3 (Sidepanel-ergonomi mot `ActivityFeed`):** Når både `Poengoversikt` og `ActivityFeed` finnes i app-skallet, må layouten aldri klemme hovedinnholdet uleselig smalt (spesielt i *Lager & Bokser* som allerede har venstre `ContainerTree`). På skjermer `< 2xl` (`< 1536px`) skal `RewardsPanel` og `ActivityFeed` være gjensidig utelukkende: åpning av det ene lukker automatisk det andre (én aktiv høyre skuff). På skjermer `>= 2xl` (`>= 1536px`) skal begge panelene kunne toggles åpne samtidig side om side.
- **AC-4 (Sanntidssynkronisering & Space-isolasjon):** Fullføring av oppgave (`TaskCompletionModal`), innløsning av poeng (`RewardsPanel`), global `Oppdater data` fra «Mer»-menyen eller `Seed standardkatalog` oppdaterer headerens poengsaldo, `RewardsPanel`, `ActivityFeed` og aktiv modul (`Lager & Bokser` / `Oppgaver & KCS`) uten full sidelast og uten å miste valgt container/fane. Ved endring av `spaceId` tømmes og hentes både `/api/auth/me` og `/rewards/summary` på nytt for det nye `Space`-et slik at ingen data lekker mellom spaces. `TaskDefinitionModal` mottar fortsatt `members` via props fra `App.tsx`.
- **AC-5 («Mer»-meny sist på headerbaren & fjerning av gamle knapper):** Både `Import HA`-knappen og den frittstående `Refresh` (`RefreshCw`)-knappen fjernes fra primærheaderen i `App.tsx`, og `Seed standardkatalog`-knappen fjernes fra `TaskBoardView.tsx`. «Mer»-menyen (`⋮` / `⋯`) sist på headerbaren inneholder `Oppdater data` (global refresh av aktiv modul + `RewardsPanel` + `ActivityFeed` uten å miste UI-tilstand), `Import HA` (åpner eksisterende `HAImportModal`) og `Seed standardkatalog` (kaller idempotent `POST /api/spaces/<space_id>/tasks/seed`, viser toast-oppsummering, beskytter mot dobbeltklikk under kjøring og oppdaterer oppgavetavle og aktivitetslogg). Tom-tilstandsteksten i `TaskBoardView.tsx` (når ingen åpne oppgaver finnes) oppdateres til å vise til Mer-menyen i stedet for en lokal knapp.
- **AC-6 (RBAC, tilgjengelighet & `UX-3`-paritet):** «Mer»-menyen har korrekt ARIA (`role="menu"`, `role="menuitem"`, `aria-expanded`), og lukkes på `Escape`, klikk utenfor eller valg av handling. Handlinger respekterer brukerens `capabilities` fra `/api/auth/me` (`Oppdater data` og visning av `Poengoversikt` krever `space:read`, `Import HA` krever `space:import`, `Seed standardkatalog` og `Løs inn poeng` krever `space:write`); backend håndhever fortsatt autorisasjon på alle endepunkter. Full støtte for lys/mørk modus og bestått `npm run build` (`tsc && vite build`) samt 100 % grønn `pytest`-suite.

#### Tekniske notater & berørte filer (kartlagt mot kodebasen)
- `frontend/src/types/domain.ts` — legg til `CurrentUser` (`actor_id`, `email`, `subject_id`, `role`, `space_id`, `capabilities`).
- `frontend/src/api/auth.ts` *(ny, evt. i eksisterende API-klient)* — `fetchCurrentUser(spaceId)` mot eksisterende `GET /api/auth/me?space_id=<spaceId>`.
- `frontend/src/components/RewardsPanel.tsx` *(ny)* — utskilt fra `TaskBoardView.tsx` (linje 993–1107).
- `frontend/src/components/HeaderMoreMenu.tsx` *(ny)* — dropdown-meny som eksponerer `Oppdater data`, `Import HA` og `Seed standardkatalog`, med `Escape`- og outside-click-lukking samt RBAC-gating.
- `frontend/src/App.tsx` — løfte `currentUser`, `rewardSummary`, `isRewardsOpen`, `taskRefreshCounter` og `handleSeedCatalog` til `App`; erstatte hardkodet `dev@prp.local` (linje 372); fjerne frittstående `RefreshCw`-knapp fra headeren og koble global `handleRefresh` (inn i `HeaderMoreMenu`) til å oppdatere aktiv modul (`loadTree`/`loadDetail` + `taskRefreshCounter`), `rewardSummary` og `ActivityFeed` (`activityRefreshCounter`); oppdatere rekkefølge på header-kontroller; rendre `RewardsPanel` på tvers av moduler.
- `frontend/src/components/TaskBoardView.tsx` — fjerne lokal `Poengoversikt`-`<aside>` (linje 993–1107), lokal `Seed standardkatalog`-knapp (linje 423–430) og lokal `rewardSummary`/redeem-logikk; motta `members` og `refreshTrigger` som props; oppdatere tom-tilstandstekst (linje 531).
- **Backend:** Ingen endringer påkrevd (`app/api/auth.py` og `app/api/tasks.py` støtter allerede alle behov; `events` og `reward_ledger` forblir append-only).

#### Avklarte designvalg (DoR 7/7 — besluttet 2026-11-30)
1. **Sidepanel-samspill på tvers av skjermbredder:** På `< 2xl` (`< 1536px`) er `RewardsPanel` og `ActivityFeed` gjensidig utelukkende; på `>= 2xl` kan begge panelene toggles åpne samtidig.
2. **Global Refresh (`RefreshCw`) flyttes til «Mer»-menyen:** Den frittstående `Refresh`-knappen fjernes fra headerbaren og legges i «Mer»-menyen som `Oppdater data` (koblet til å oppdatere aktiv modul + `RewardsPanel` + `ActivityFeed` uten å miste UI-tilstand), slik at headeren kun har `[Toggle Rewards]`, `[Toggle Activity Log]`, `[Toggle Dark Mode]` etter hverandre etterfulgt av `[Mer-meny]` aller sist.

### 4.2 Groomet Epic-forslag: EPIC 5 — Food MVP Completion: Oppskrifter & Måltidsflyt (`PRP-CAP-034`)

- **ID:** `PRP-CAP-034`
- **Status:** `DONE` (Code Complete — 2026-12-01, flyttet til Seksjon 3)
- **Definition of Ready (DoR):** `7/7`
- **Kategori:** Food MVP / Tverrgående flyt (*Mat & Holdbarhet* → *Handleliste* → *Oppgaver & KCS*)

#### Mål & Brukerverdi
Lukke hele hverdagsflyten i matmodulen (**Beholdning → Hva kan jeg lage? → Manglende varer til handlelisten → Lag mat med FEFO-trekk / KCS-oppgave**) uten ekstra registreringstvang (`P1`–`P3`), slik at Food fungerer som en komplett og selvstendig MVP før vi går inn i to dedikerte UX-/grensesnitt-epics (`EPIC UX-1` og `EPIC UX-2`).

#### Bevisst MVP-avgrensning
- **In Scope (`EPIC 5`):**
  1. **`Recipe` & `RecipeIngredient` (`008_recipes_meal_mvp`):** Egen domenemodell med `space_id` og append-only `events` (bevisst *ikke* subtype av `TaskDefinition`). Støtter `P1` 1-felts hurtigopprettelse (`Tittel` + `Enter`, default `4` porsjoner og `20` min) samt progressiv berikelse: ingredienser koblet til `template_id` og/eller `ingredient_key` + `quantity` + `unit` + `is_optional` + notat, fremgangsmåte-steg, KCS-tips/erfaringer, kategori/tags og valgfri kobling til `TaskDefinition` (`linked_task_def_id`). Inkluderer valgfri idempotent norsk startkatalog (6–8 hverdagsoppskrifter tilpasset matmalene fra EPIC 4).
  2. **Dynamisk porsjonsskalering & sanntids beholdningsmatch:** Skalerer ingrediensmengder etter valgt porsjonsantall (`target_servings`) og matcher mot aktiv matbeholdning via `unit_service` og `compute_aggregate_ingredient_stock`. Klassifiserer hver ingrediens som `AVAILABLE`, `UNCERTAIN` (ved `ESTIMATED` / `AVAILABLE_ONLY` / `UNCONFIRMED` — ber kun om sjekk når oppskriften vurderes, jf. *Ask only what matters*), `PARTIAL` eller `MISSING`.
  3. **Regelbasert «Hva kan jeg lage?»-oversikt:** Filtrering på maks tid, kategori og allergener, rangert deterministisk etter (1) hvor mange utløpstruede eller åpnede lotter som brukes opp, (2) andel tilgjengelige ingredienser og (3) tilberedningstid. Håndhever den harde allergen-invarianten: varer med `UNKNOWN` eller `DECLARED_UNVERIFIED` allergenstatus gir aldri grønt/trygt stempel og ekskluderes ved allergenfilter.
  4. **Lettvekts `MealPlanEntry` (*«Planlagte måltider»*) & 1-klikks handlelistebro:** Enkel dato + oppskrift + porsjoner (ren intensjon som aldri muterer beholdningen), pluss idempotent 1-klikks **«Legg manglende på handlelisten»** fra enten én oppskrift eller planlagte måltider → oppretter/oppdaterer `ProcurementItem` med `domain="FOOD"` og eksakt manglende differansemengde.
  5. **1-klikks «Lag mat nå»-flyt:** Viser steg-for-steg sjekkliste og forhåndsutfylt, justerbart FEFO-trekk på tvers av lotter (`RECIPE_COOKED`), med valgfri 1-klikks registrering av **Rester**-lot i kjøleskap/fryser (med automatisk utløpsforslag) og lagring av nye erfaringstips tilbake på oppskriften. Valgfri **«Planlegg som oppgave»**-bro oppretter/kobler en `TaskDefinition` + `TaskInstance` (`RewardLedger`) uten subtyping.
  6. **Sømløs UI-plassering uten å utvide toppnavigasjonen:** Integreres som delvisninger inne i [FoodView.tsx](../frontend/src/components/FoodView.tsx) (`Beholdning` | `Oppskrifter` | `Måltidsplan`), med uendrede 4 toppfaner i [App.tsx](../frontend/src/App.tsx) og urørt `header-right-controls`.
- **Out of Scope i EPIC 5:**
  - Full CSP-måltidsplanlegger og kostnadsoptimalisering (`EPIC 7`).
  - Kaloritelling og individuelle `PRIVATE` kostholdsprofiler (`EPIC 7` / krever `PRP-CAP-035`).
  - Ekstern oppskrifts-scraping / nettbutikk-import (`ADR-0001`).
  - Global oppgradering av app-skall og korttetthet på tvers av moduler (planlagt i `EPIC UX-1` og `EPIC UX-2`).

#### Foreslåtte arbeidspakker (`WP-1`–`WP-5`)
1. **`WP-1` (Datamodell, Migrasjon `008` & Skjemaer):** Nye tabeller `recipes`, `recipe_ingredients` og `meal_plan_entries` (alle med `space_id`, `CheckConstraint`-regler og ren `Decimal`-presisjon) i `app/models.py`, `migrations/versions/008_recipes_meal_mvp.py` og `app/schemas.py`.
2. **`WP-2` (Domenelogikk & API):** `app/services/recipe_service.py` og `app/api/recipes.py` (CRUD + norsk startkatalog, porsjonsskalering & beholdningsmatch med FEFO, regelbasert rangering + hard allergen-invariant, idempotent handlelistebro, atomisk «Lag mat nå» med rester + KCS-oppdatering, samt valgfri oppgavebro til `TaskDefinition`/`TaskInstance`).
3. **`WP-3` (Frontend i `FoodView` & `ActivityFeed`):** Delvisninger (`Beholdning` | `Oppskrifter` | `Måltidsplan`) i `FoodView.tsx`, `RecipeModal.tsx` (`UX-1`–`UX-4`), `CookRecipeModal.tsx` og oppdatert `ActivityFeed.tsx` for oppskrifts- og matlagingshendelser.
4. **`WP-4` (Regresjonstester & Playwright E2E):** `tests/test_epic5_recipes_meals.py` (inkl. Alembic `008`, `space_id`-isolasjon, RBAC, porsjonsskalering, FEFO-trekk, handlelistebro og allergen-invariant) + live Playwright E2E på desktop (`1280x800`) og mobil (`390x844`).
5. **`WP-5` (Dokumentasjon & Discovery Gate 2-klar):** Oppdatere backlog/visjon/`README.md` og klargjøre for 14 dagers praktisk **Discovery Gate 2** (*«From Inventory to Dinner»*) parallelt med inntak av `EPIC UX-1`.

#### Akseptansekriterier (`AC-1`–`AC-6`)
- **AC-1 (`P1` & `UX-1`–`UX-4`):** Oppskrift kan opprettes med kun tittel + `Enter`; alle oppskriftskort støtter dobbeltklikk, eksplisitt `Edit`-knapp (`e.stopPropagation()`), `Escape`-lukking og dobbeltinnsendingsvern.
- **AC-2 (Skalering & Match):** Endring av porsjoner skalerer ingrediensbehov umiddelbart; beholdningsmatch konverterer kompatible enheter (`g`/`kg`, `ml`/`l`) og skiller tydelig mellom `AVAILABLE`, `UNCERTAIN`, `PARTIAL` og `MISSING`.
- **AC-3 (Allergen-invariant):** Filtrering for f.eks. «Uten melk» skjuler alle oppskrifter der minst én ingrediens/lot har `UNKNOWN` eller `DECLARED_UNVERIFIED` allergenstatus — kun `VERIFIED_NONE` (eller verifisert uten aktuelt allergen) passerer.
- **AC-4 (Idempotent handlelistebro):** «Legg manglende på handlelisten» oppretter kun `ProcurementItem` for reelt underskudd og unngår duplikater ved gjentatte klikk.
- **AC-5 («Lag mat nå» & Tasks/KCS):** Fullføring trekker valgte mengder med FEFO (`RECIPE_COOKED`), støtter valgfri restelagring og kan opprette/koble oppgave i `Oppgaver & KCS` uten at `Recipe` er subtype av `TaskDefinition`.
- **AC-6 (Sikkerhet & Isolasjon):** Alle tabeller og endepunkter håndhever `space_id`-isolasjon, `VIEWER` kan lese men ikke mutere, og alle mutasjoner skriver append-only `events`.

### 4.3 Groomet Epic-spesifikasjon: EPIC UX-1 — Handlingsro, Lesbarhet, Tospråklighet (NO/EN) & «Start fra scratch»

- **ID-er:** `PRP-UX-003`, `PRP-UX-004`, `PRP-UX-006`, `PRP-UX-007`  
- **Status:** `DONE` (Code Complete — 2026-12-02, flyttet til Seksjon 3; verifisert med `179/179` pytest, `npm run build` og Playwright E2E)  
- **Kategori:** Tverrgående UX, Onboarding, i18n & App-skall  

#### Kilde (Demonstrasjons-feedback fra fremtidige testere, 2026-12-02)
1. Applikasjonen fremstår omfattende, men grensesnittet oppleves svært travelt («busy») ved første øyekast.
2. Vanskelig å få følelsen av hvordan applikasjonen faktisk fungerer når demo-data allerede er ferdigregistrert; enklere å forstå verdien dersom testere får starte helt fra scratch.
3. Ønske om mer lettlest informasjon og et mest mulig enhetlig uttrykk på tvers av alle moduler.
4. Ekstrafunksjoner som alarmer og kalenderintegrasjon utsettes bevisst til grunnleggende brukervennlighet er etablert (`PRP-CAP-038`, `PRP-CAP-039`).

#### Falsifiserbar hypotese (`P1`–`P3`)
En ny tester som åpner et tomt `Space` skal uten forhåndsopplæring kunne opprette sitt første område, hurtigregistrere 3 gjenstander og forstå koblingen mot oppgaver, mat og handleliste på under 3 minutter, med merkbart lavere visuell støy.

#### Avklarte designvalg (2026-12-02)
1. **Tospråklig UI (`NO` / `EN`) med språkvelger (`localStorage`):** Alle moduler (*Hjem / I dag*, *Lager*, *Mat*, *Oppgaver*, *Handleliste*, *ActivityFeed*, *RewardsPanel* og modaler) rendres konsistent på valgt språk uten at backend-enumverdier eller API-kontrakter endres.
2. **Både guidet «Start fra scratch» tom-tilstand og `Space`-velger i headeren:** Rå UUID-tekstfelt erstattes med en menneskelesbar `Space`-velger (`GET /api/spaces`, `POST /api/spaces`) slik at brukere/testere når som helst kan opprette helt tomme Spaces uten demo-data, og møter en rolig 3-trinns oppstartsguide når et `Space` har 0 containere.
3. **`ActivityFeed` lukket som standard (`false` ved første besøk):** Arbeidsflaten åpner rolig i 1–2 kolonner i stedet for 3 parallelle kolonner.
4. **Unntaksbaserte badges & ryddigere rader:** Normalstatus (f.eks. `AVAILABLE`) og rå `font-mono` metadata skjules fra hovedrader; sekundærhandlinger samles progressivt uten å bryte `UX-2` (dobbeltklikk + eksplisitt `Edit`-knapp) eller `Invariant 5` (allergensikkerhet).
5. **Ny «Hjem / I dag»-fane først i navigasjonen:** Rolig operativ startflate og naturlig onboarding-anker for tomme Spaces.

#### Arbeidspakker (`WP-1`–`WP-5`)
1. **`WP-1` (Tospråklig `NO` / `EN` i18n-lag — `PRP-UX-006`):** Lettvekts `I18nProvider` / `useI18n()` med `prp-locale` i `localStorage`, språkvelger og full ensretting av alle moduler og modaler.
2. **`WP-2` (`Space`-velger & «Start fra scratch» Onboarding — `PRP-UX-007`):** `GET /api/spaces` & `POST /api/spaces` med streng medlemskapsisolasjon og append-only `SPACE_OWNERSHIP_INITIALIZED`-event, `SpaceSwitcher.tsx` i header og `OnboardingWelcomeCard.tsx` for tomme Spaces.
3. **`WP-3` (Handlingsro, Enhetlig Typografi & Radopprydding — `PRP-UX-003`):** `ActivityFeed` lukket som standard, felles `ModuleHeader` / `SegmentedTabs`-primitiver, inline `UX-1` hurtigregistrering i `ContainerDetail`, roligere fargepalett og unntaksbaserte rad-badges med bevart `UX-2` og `Invariant 5`.
4. **`WP-4` («Hjem / I dag»-overblikk — `PRP-UX-004`):** `TodayView.tsx` først i desktop- og mobilnavigasjon (viser `OnboardingWelcomeCard` i tomme Spaces, ellers rolig 2×2-oversikt over varsler, oppgaver, måltid og handleliste).
5. **`WP-5` (Tester & Verifikasjon):** `tests/test_spaces_and_onboarding.py`, full `pytest`-suite, `npm run build` og Playwright E2E (desktop + mobil, lys/mørk modus, `NO`/`EN`).

#### Akseptansekriterier (`AC-1`–`AC-7`)
- **AC-1 (`NO` / `EN` ensretting):** Bytte av språk mellom norsk og engelsk oppdaterer alle synlige moduler, faner, statusetiketter og `ActivityFeed` uten blanding av språk.
- **AC-2 («Start fra scratch» & Space-isolasjon):** `POST /api/spaces` oppretter et helt tomt `Space` uten forhåndsseedede containere/oppgaver, skriver `SPACE_OWNERSHIP_INITIALIZED`-event, og `GET /api/spaces` returnerer kun Spaces der innlogget bruker har medlemskap.
- **AC-3 (Guidet tom-tilstand):** Et tomt `Space` viser `OnboardingWelcomeCard` med 3 valgfrie steg (første område → hurtigregistrering → valgfrie startmaler).
- **AC-4 (Handlingsro ved oppstart):** `ActivityFeed` er lukket som standard; rå UUID-input er erstattet av `SpaceSwitcher`; `ContainerDetail` skjuler default `AVAILABLE`-badge og rå `font-mono` metadata på vanlige rader.
- **AC-5 (Enhetlig UX & `UX-1`–`UX-4`):** Alle moduler deler ensartet header, segmente faner og lesbar typografi (`≥ 12px` sekundærtekst), og samtlige rader/kort beholder dobbeltklikk + eksplisitt `Edit`-knapp (`UX-2`).
- **AC-6 («Hjem / I dag»):** Viser eksisterende varsler, oppgaver, måltid og handleliste med 1-klikks navigasjon uten dupliserte skjemaer.
- **AC-7 (Sikkerhet & Invarianter):** `Invariant 5` (`UNKNOWN` ≠ trygg allergenstatus), `space_id`-isolasjon, RBAC og append-only `events` forblir 100 % inntakt.

### 4.4 Groomet Epic-spesifikasjon: EPIC UX-2 — Mobil-ergonomi, Visuell Gjenfinning & Data Quality Quests

- **ID-er:** `PRP-UX-005`, `PRP-CAP-023B`, `PRP-CAP-022`  
- **Status:** `DONE` (Code Complete — 2026-12-03, flyttet til Seksjon 3; verifisert med `184/184` pytest, `npm run build` og Playwright E2E på `390x844` og `1280x800`)  
- **Kategori:** Mobil-ergonomi, Visuell Gjenfinning (Media) & Valgfri Datahygiene

#### Falsifiserbar hypotese (`P1`–`P3`)
Mobilvennlig enhåndsbetjening med bunnskuffer, 1-trykks bekreftelse av usikker beholdning og romisolerte bilder/miniatyrbilder reduserer vedlikeholdsfriksjonen i bod, kjøkken og butikk til `≤ 10 min/uke`, samtidig som valgfrie/skjulbare Data Quality Quests øker datatettheten uten visuell støy.

#### Avklarte designvalg (2026-12-03)
1. **Responsiv mobil-layout & bunnskuffer (`PRP-UX-005`):** På mobil (`< md`) erstattes den faste venstre `ContainerTree`-splitten av en glide-skuff (`mobile-container-tree-sheet`) så `ContainerDetail` får full bredde; `ModalShell`, `RewardsPanel` og `ActivityFeed` legger seg som ergonomiske bunnskuffer/overlegg med `≥ 44px` berøringsflater; `FoodView` og `ContainerDetail` gir 1-trykks `Bekreft`-knapp for usikker beholdning (`UNCONFIRMED`/`ESTIMATED`/`AVAILABLE_ONLY` → `CONFIRMED`) uten å røre `allergen_state` (`Invariant 5`).
2. **Romisolert fotoopptak & WebP-rørledning (`PRP-CAP-023B`):** Ny `media_attachments`-tabell (Alembic `009_media_attachments`) koblet med `space_id` mot `Item`, `Container` og `Recipe`. Opplasting (`JPEG`/`PNG`/`WEBP`/`GIF`, maks `10 MB`, `MAX_CONTENT_LENGTH=12 MB` med ren `413`-håndtering) valideres og strippes for EXIF/GPS-metadata via `Pillow`, roteres riktig, og lagres som WebP (`≤ 1600px` + `160×160` thumbnail) under `PRP_UPLOADS_DIR` (`/data/uploads` via `prp_uploads_data` i produksjon). Servering krever `space:read` + streng path-traversal-beskyttelse; UI støtter mobilkamera (`capture="environment"`) og klikk-til-zoom `ImageLightboxModal`.
3. **Subtile, skjulbare Data Quality Quests (`PRP-CAP-022`):** Fire idempotente spor (`PHOTO_3`/`10 p`, `FOOD_CONFIRM_3`/`10 p`, `ASSET_ENRICH_5`/`15 p`, `KCS_VERIFY_1`/`5 p`) beregnet live per `Space` + `actor_id` via `quest_service` og `GET/POST .../quests`, skrevet til eksisterende append-only `RewardLedger` som `DATA_QUALITY_QUEST_COMPLETED`. Vises kun inne i `RewardsPanel` med lokal `prp-quests-enabled`-bryter (skapt uten mas på hovedflatene).

#### Arbeidspakker (`WP-1`–`WP-4`)
1. **`WP-1` (Backend Media & Migrasjon `009`):** `MediaAttachment`-modell, `migrations/versions/009_media_attachments.py`, `app/services/media_service.py`, `app/api/media.py`, `Pillow`-avhengighet, `Dockerfile` / `docker-compose.prod.yml` (`prp_uploads_data`), samt miniatyrbilde-berikelse i `containers`, `items`, `food_service` og `recipe_service`.
2. **`WP-2` (Backend Quests):** `app/services/quest_service.py` & `app/api/quests.py` med idempotent innløsning i `reward_ledger` og append-only `events`.
3. **`WP-3` (Frontend Mobil, Media & Quests):** `ModalShell.tsx`, `MediaCaptureControl.tsx`, `ImageLightboxModal.tsx`, mobilskuffer i `App.tsx`/`RewardsPanel.tsx`/`ActivityFeed.tsx`, 1-trykks bekreftelse & thumbnails i `ContainerDetail.tsx`/`FoodView.tsx`/`GlobalSearchModal.tsx`, og tospråklige nøkler (`NO`/`EN`).
4. **`WP-4` (Regresjonstester & E2E):** `tests/test_epic_ux2_mobile_media_quests.py`, full `pytest` (`184/184`), `npm run build` og live Playwright E2E (`390x844` + `1280x800`).

#### Akseptansekriterier (`AC-1`–`AC-6`)
- **AC-1 (`PRP-UX-005` Mobil & 1-trykk):** `390x844` mobilvisning gir full bredde til `ContainerDetail`, åpner beholdertre/panel som bunnskuffer med `Escape`-lukking, og bekrefter usikker beholdning på 1 trykk uten å endre `allergen_state`.
- **AC-2 (`PRP-CAP-023B` Sikker Media):** EXIF/GPS strippes fullstendig på opplastede bilder, filer lagres romisolert (`<space_id>/...`), tverr-space-tilgang returnerer `404`, og `VIEWER` nektes mutasjon (`403`).
- **AC-3 (`PRP-CAP-023B` Visuell gjenfinning):** Miniatyrbilder rendres i rader/kort/søk og åpner `ImageLightboxModal` med tastatur- og berøringsvennlig zoom/lukking.
- **AC-4 (`PRP-CAP-022` Quests):** Quests kan skjules fullstendig via bryter i `RewardsPanel`, gir kun poeng én gang per spor (`409`/idempotent), og bruker eksisterende append-only `reward_ledger`.
- **AC-5 (`UX-1`–`UX-4` & `Invariant 5`):** Alle modaler/rader beholder dobbeltklikk + eksplisitt `Edit`-knapp, og mat-/allergen-invariantene forblir uendret.
- **AC-6 (Verifikasjon):** `184/184` Pytest-tester, `npm run build` (`tsc && vite build`) og Playwright E2E grønne.

### 4.5 Langsiktig produkt- og UX-roadmap (EPIC 3–7 & UX-konsolidering — Retningsforslag, ikke sprintforpliktelse)

Full produktutredning, arkitekturforutsetninger og falsifiseringskriterier ligger i [Extended Product Vision: Food & Economy](EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md). Oversikten under viser den oppdaterte prioritetsrekkefølgen uten å binde kommende sprinter før DoR-kravene er oppfylt:

| Foreslått Epic | Tema | Knyttede backlog-ID-er | Viktigste arkitektur- og Discovery-gates |
|---|---|---|---|
| **EPIC 3** | Resource Acquisition & Restock *(DONE i kode)* | `PRP-CAP-005`, `PRP-CAP-032` | Skille ut `inventory_service` (`ADR-0001`), ren `Decimal` på `Item.quantity`, `unit_service`, mobil-først handleliste + 1-klikks mottak levert → **Discovery Gate 1 (14 dager) gjenstår** |
| **EPIC 4** | Food Inventory & Lifecycle *(Levert)* | `PRP-CAP-033`, `PRP-CAP-020` | Domenefiltrering i søk, multi-lot FEFO & generisk ingrediens harmonisert med `ItemTemplate` (`007`), alle 4 presisjonsnivåer, `FOOD_WASTED`, felles holdbarhets-/servicevarsling (`lifecycle_service`) |
| **EPIC 5** | **Food MVP: Recipes & Meal Planning *(Levert i kode)*** | `PRP-CAP-034` | Standalone `Recipe` + `MealPlanEntry` (`008_recipes_meal_mvp`), skalering, regelbasert rangering, handlelistebro (`MEAL_PLAN`), «Lag mat nå» (FEFO + rester + KCS) og hard allergen-invariant (`UNKNOWN` ≠ trygg) → **Discovery Gate 2 (14 dager)** |
| **EPIC UX-1** | **UX & Interface Consolidation I: Handlingsro, Lesbarhet, NO/EN & «Start fra scratch» *(DONE i kode)*** | `PRP-UX-003`, `PRP-UX-004`, `PRP-UX-006`, `PRP-UX-007` | Ryddet rader/badges, samlet «Hjem & I dag»-startflate (`TodayView`), tospråklig UI (`NO`/`EN`), `SpaceSwitcher` + `POST /api/spaces` + guidet tom-tilstand (`OnboardingWelcomeCard`) og enhetlig moduldesign levert og verifisert |
| **EPIC UX-2** | **UX & Interface Consolidation II: Mobil-ergonomi, Visuell Gjenfinning & Data Quality Quests *(DONE i kode)*** | `PRP-UX-005`, `PRP-CAP-023B`, `PRP-CAP-022` | Bunnskuffer og enhånds mobilbetjening (`< md`/`< lg`), 1-trykks bekreftelse av usikker beholdning, romisolert fotoopplasting (`009_media_attachments`, `Pillow` WebP + EXIF/GPS-fjerning + `/data/uploads`-volum), thumbnails/lightbox, og skjulbare Data Quality Quests i `RewardsPanel` (`184/184` pytest, `npm run build`, Playwright E2E) |
| **EPIC 6** | Economy Foundations *(Etter UX-konsolidering)* | `PRP-CAP-035`, `PRP-CAP-036` | Privat `Event`-synlighet (`SPACE \| PRIVATE`), forpliktelser/TCO/anskaffelsesplanlegging først, tidsstemplede saldobilder, `Decimal` + `currency`, adskilt fra `RewardLedger` |
| **EPIC 7** | Intelligent Planning | `PRP-CAP-037` | Kostholdsprofiler (`PRIVATE`), eventuell CSP kun ved dokumentert datatetthet, isolerte økonomiske scenarioer |
| **Future** | External Integrations | `PRP-CAP-006`–`011`, `015`–`016` | Fortsatt utsatt iht. [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) til lokale arbeidsflyter er validert |

---

## 5. Discovery-scenarier og status

### SC-01 — Bod / Quick Capture (`DONE` i kode — inkl. `PRP-CAP-018` Batch Paste)
Brukeren velger «Bod → Hylle A → Boks 3», registrerer 20 gjenstander på rad med `Save & Add Another` (`Ctrl+Enter`) eller limer inn en liste i `Batch Paste`-modus, og finner dem igjen senere.

### SC-02 — Vedlikehold gjennom bruk og berikelse (`DONE` i Sprint 1)
Brukeren finner igjen en gjenstand i boden, endrer status til `IN_USE`, `BORROWED` eller `CONSUMED`, justerer antall med `+`/`-`-knapper direkte i listen, og legger til strukturert metadata (merke, modell, dimensjoner, garanti eller lenke til manual/KCS) uten å måtte skrive rå JSON.

### SC-03 — Oda / kvittering til beholdning (`LATER` / `DEPENDENT`)
Brukeren laster opp en ordrebekreftelse for 20 varer og senere en kvittering. PRP gjenkjenner revisjoner, unngår dobbelttelling og foreslår nye beholdningsendringer.

### SC-04 — Størrelse, fasong, maler og lagring (`DONE` for maler / `LATER` for passform)
Brukeren oppretter nye bokser eller enheter fra en gjenbrukbar mal (`PRP-CAP-021`, levert) eller vurderer fysisk passform (`PRP-CAP-003` / `PRP-CAP-019`).

### SC-05 — Husarbeid, KCS-forbedring i bruk og kjedede oppgaver (`DONE` i Sprint 2)
Brukeren registrerer en hurtigoppgave (`DRAFT`) eller starter en oppgave i **Oppgaver & KCS** (f.eks. *Vaske daglig mørkt / farget tøy*), fullfører den med faktisk tidsbruk og legger til et nytt KCS-fallgruvetips i samme økt (`TaskCompletionModal`). Neste kjedede steg (*Henge opp våt klesvask på stativ*) dukker opp i *Pågår / Venter* med nedtelling, fristfullføring belønnes med +20 % tidsfristbonus i uforanderlig `RewardLedger`, og koblede forbruksvarer trekkes automatisk fra lageret (`Item.quantity`).

### SC-06 — Discovery Gate 1 & 2: Procurement til middag (`DONE i kode` — aktiv 14-dagers husholdningsvalidering)
1. **Gate 1 (EPIC 3, 14 dager — aktiv driftstest):** Når en oppgave bruker opp vaskemiddel eller en bruker legger til manglende varer, havner behovet på felles mobilvennlig handleliste. Etter handleturen bekreftes avkryssede varer, valgfri totalsum og plassering til fast container i ett klikk.
2. **Gate 2 (EPIC 4–5 + UX-1/UX-2, 14 dager — aktiv driftstest):** Matbeholdning, oppskriftsflyten (*«From Inventory to Dinner»*), start-fra-scratch onboarding og mobil/foto-flyt prøves i egen husholdning mot konkrete falsifiseringsgrenser (vedlikeholdstid `≤ 10 min/uke` og beholdningsnøyaktighet `≥ 60 %` etter dag 7) før inntak av `PRP-CAP-035` og `EPIC 6`.

---

## 6. Mal for nye Feature Requests (Inntak til neste Grooming Session)

Når nye ønsker eller idéer legges til i denne backloggen før neste grooming- og sprintplanleggingsmøte, legg dem inn i seksjon 7 nedenfor med følgende punkter:

1. **Tittel / Kort beskrivelse:** Hva ønsker du å kunne gjøre?
2. **Brukerreise / Kontekst:** I hvilken situasjon oppstår behovet (f.eks. i boden på mobil, ved arbeidsbenken på PC, under rydding, ved innkjøp)?
3. **Verdi vs. Friksjon (`P1`–`P4`):** Hvilken beslutning eller handling blir enklere, og krever det ekstra manuell registrering?
4. **Antatt prioritet:** `NOW` (neste sprint), `NEXT` (snart), eller `LATER` (idébank).

---

## 7. Innboks for nye Feature Requests (Tømt etter Grooming Session #7)

> *`FR-01` til `FR-05` fra runde 2 er groomet inn i tabellene i Seksjon 3 og 4 som `PRP-CAP-020` til `PRP-CAP-024`, brukertest-feedback fra Session #5 (2026-11-30) er groomet inn som `PRP-UX-002` i Seksjon 4.1, demonstrasjons-feedback fra fremtidige testere i Session #6 (2026-12-02) er groomet inn i `EPIC UX-1` (`PRP-UX-003`, `PRP-UX-004`, `PRP-UX-006`, `PRP-UX-007`) i Seksjon 4.3 samt utsatt til `LATER`/`DEPENDENT` (`PRP-CAP-038`, `PRP-CAP-039`), og Session #7 (2026-12-03) leverte `EPIC UX-2` (`PRP-UX-005`, `PRP-CAP-023B`, `PRP-CAP-022`) i Seksjon 4.4 med prioritert kandidatliste (`#1`–`#19`) i Seksjon 4. Legg gjerne inn nye forslag her før neste runde:*

- **[FR-06]:** *(Skriv inn ønsket funksjonalitet her...)*

---

## 8. Klare inntakskriterier (Definition of Ready) før en kandidat kan bli en Sprint-forpliktelse

1. Konkret brukerproblem og observasjon som kan falsifisere hypotesen.
2. Forventet nytte og merkostnad for brukeren (inkludert vedlikehold) er beskrevet (`P1` / `P3`).
3. Dataeier, datakilde, kvalitet, rettigheter og usikkerhet er undersøkt.
4. Domenekontrakt og grense mellom observasjon og autorisert endring er tydelig (`P2`).
5. Konsekvenser for eksisterende `v0.1.x`-kontrakter, `space_id`-isolasjon, RBAC og append-only `events` er vurdert.
6. Avgrensede akseptansekriterier er testbare.
7. UX-paritet (`UX-1`–`UX-4` i [.antigravity/rules.md](../.antigravity/rules.md)): nye eller endrede skjermbilder støtter progressiv registrering, dobbeltklikk + eksplisitt redigeringsknapp og `Escape`-lukking.
8. Prioritering er eksplisitt besluttet i sprintplanlegging; «listed» betyr ikke «committed».
