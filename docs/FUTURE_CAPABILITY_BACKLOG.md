# PRP — Future Capability Backlog

**Dokumenttype:** Opportunity / Discovery & Groomed Product Backlog  
**Status:** Groomed Backlog — **kandidater vurderes mot Definition of Ready før sprint-forpliktelse**  
**Sist oppdatert:** 2026-11-30 (Sprint 3 Inkrement 2 — `PRP-CAP-031` Toveis kontekstbro levert; `PRP-CAP-021` og `PRP-CAP-013` klare)  
**Gjeldende Sprint (Sprint 3 — Ready Candidates):** Maler og guidet plassering (`PRP-CAP-021`, `PRP-CAP-013`). (`PRP-CAP-031` Toveis kontekstbro mellom Lager og Oppgaver, `PRP-UX-002` Global Rewards-toggle & Header-opprydding samt `PRP-CAP-030` Oppgavemal-editor & UX-paritet `UX-1`–`UX-4` er levert i kodebasen.)  
**Levert i Sprint 2 (`DONE`):** Oppgave-, kunnskaps- (KCS), kjede- og belønningssystem (`PRP-CAP-025` til `PRP-CAP-029` / [Task System Spec](spesifikasjon_og_backlog_task_system.md) `WP-1`–`WP-6`, verifisert med `147` Pytest-tester og Alembic-migrasjon `004_task_system`).  
**Levert i Sprint 1 (`DONE`):** Livssyklus i bruk (`PRP-CAP-014`), progressiv berikelse med strukturerte felter (`PRP-CAP-002` + `PRP-CAP-020` Fase 1), automatiske kategori-ikoner (`PRP-CAP-023A`), klikkbare dokumentasjons-/KCS-lenker (`PRP-CAP-024A`) og batch-innliming (`PRP-CAP-018`).  
**Arkitekturhenvisninger:** [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md), [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md), [Task System Spec](spesifikasjon_og_backlog_task_system.md)

---

## 1. Hensikt

Beholde og strukturere produktmuligheter uten å trekke umodne eller destruktive endringer inn i `v0.1.x` som ukontrollert omfang. Hver mulighet må gjennom Discovery, sjekk mot [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) (`P1`–`P4`), sikkerhetsvurdering (`space_id`-isolasjon, RBAC, append-only audit-events) og egen prioritering før implementering.

---

## 2. Prioriteringskoder & Status

- **DONE (Code Complete):** Implementert og verifisert med automatiske tester i kodebasen; venter eventuelt på produksjonssetting eller empirisk bruker-måling (dogfooding).
- **SPRINT 3 READY (Next Commitment Candidates):** Fullt groomet (DoR >= 6/7) med avklart `space_id`-isolasjon og append-only `events`, klar til å trekkes inn i neste sprint.
- **NEXT / Discovery & Refinement:** Aktuelt å spesifisere og trekke inn etter at Sprint 3-kandidatene er vurdert.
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
| **PRP-CAP-023A** | **Automatiske kategori-ikoner & ikonvelger (`FR-04` Fase A)** | Automatisk tildeling av kategori-ikon basert på tags/navn (verktøy, elektronikk, kabler, batteri, server, etc.) + valgfri manuell ikonoverstyring i `item_metadata.icon`. | `frontend/src/utils/itemIcons.tsx`, `ContainerDetail.tsx` | Levert i Sprint 1. (Fase B: bildeopplasting ligger i `NEXT`). |
| **PRP-CAP-024A** | **Dokumentasjons- og KCS-lenker på gjenstander (`FR-05` Fase A)** | Støtte for `doc_url` / `manual_url` / `kcs_url` i strukturert metadata med direkte 1-klikk `Manual / Doc ↗`-knapp på gjenstandsraden. | `StructuredMetadataEditor.tsx`, `ContainerDetail.tsx` | Levert i Sprint 1. (Fase B: lokal PDF-opplasting ligger i `LATER`). |
| **PRP-CAP-025** | **Quick Task Capture & Progressiv KCS-kunnskapsbase (`WP-1`–`WP-6`)** | Hurtigopprettelse (`DRAFT`) med kun tittel, sjekkliste-steg, fallgruver og utstyr i `TaskCompletionModal`, KCS-status (`DRAFT`/`VERIFIED`) og filtrerbar kunnskapsbase i `Oppgaver & KCS`. | `app/models.py`, `app/api/tasks.py`, `TaskBoardView.tsx`, `TaskCompletionModal.tsx`, `tests/test_task_system.py` | Dogfooding i husstanden i 2 uker for å måle KCS-forbedring og opplevd nytte av forhåndsseedede maler (`23` stk). |
| **PRP-CAP-026** | **Smart Recurrence Engine (`FIXED`, `FLOATING`, `TRIGGER`)** | RFC 5545 `RRULE`-gjentakelse (`python-dateutil`), flytende intervaller fra `completed_at`, `SNOOZED` som bevarer aktiv instans, og `SKIPPED` med 0 poeng som genererer neste ordinære intervall og bryter kjeder. | `app/services/task_service.py`, `tests/test_task_system.py` | Dogfooding av `FIXED`/`FLOATING`-rytmer over én full kalendersyklus. |
| **PRP-CAP-027** | **Task Chaining Engine & DAG-syklusvalidering** | Kjedede flertrinnsprosesser (f.eks. klesvask og tørketrommel) med `SCHEDULED`-nedtelling, automatisk promotering, DFS DAG-validering (`400 Bad Request` ved syklus) og idempotent seed-katalog (`10` regler). | `app/services/task_service.py`, `app/services/task_seed_service.py`, `scripts/seed_tasks.py`, `tests/test_task_system.py` | Verifisert i enhets-/API-tester og nettleser; krever praktisk utprøving av klesvask-kjeden i drift. |
| **PRP-CAP-028** | **Task-to-Inventory Ressurskobling & Auto-forbruk** | `TaskResourceRequirement`-kobling mot `items.id` som atomisk trekker `quantity_needed` (clampet til `>= 0.00`), setter status `CONSUMED` ved 0 og emitterer `ITEM_UPDATED`-event ved fullføring. | `app/models.py`, `app/services/task_service.py`, `tests/test_task_system.py` | Levert; UI-kobling levert i `PRP-CAP-030`. |
| **PRP-CAP-029** | **Rettferdig oppgavefordeling & Uforanderlig `RewardLedger`** | `DIRECT`, `ROUND_ROBIN` og `BOUNTY_POOL` per `Space`, `+20 %` fristbonus på kjedede oppgaver, innløsning av poeng og append-only `reward_ledger`-beskyttelse (`UPDATE`/`DELETE` blokkert). | `app/models.py`, `migrations/versions/004_task_knowledge_chaining_system.py`, `TaskBoardView.tsx`, `tests/test_task_system.py` | Verifisert i kode og tester; flertallsbruker-testing av `ROUND_ROBIN` i husstand gjenstår. |
| **PRP-CAP-030** | **Strukturert Oppgavemal-editor & UX-paritet (`UX-1`–`UX-4`)** | Opprette oppgaver med `+ Detaljer` rett fra hurtigloggen (`UX-1`), og dobbeltklikk / `Rediger`-knapp (`UX-2`) på alle oppgavekort (`Klar nå`, `Pågår / Venter`, `Kunnskapsbase & Maler`) via `TaskDefinitionModal` for KCS-steg, fallgruver, `RecurrenceRule` og lagerkobling (`container_id`, `asset_id`, `TaskResourceRequirement`). | `TaskDefinitionModal.tsx`, `TaskBoardView.tsx`, `frontend/src/api/tasks.ts`, `npm run build` | Verifisert lokalt i kodebasen og nettleser. |
| **PRP-UX-002** | **Global togglebar `RewardLedger` (Poengoversikt) i header & «Mer»-meny** | Autentisert bruker fra `GET /api/auth/me` i header, poengsum rett bak bruker som global toggle for utskilt `RewardsPanel` på tvers av moduler (`< 2xl` gjensidig utelukkende med `ActivityFeed`, `>= 2xl` samtidig), konsekutiv rekkefølge (`Rewards`, `Activity`, `Dark Mode`) og «Mer»-meny sist i header (`Oppdater data`, `Import HA`, `Seed standardkatalog`). | `RewardsPanel.tsx`, `HeaderMoreMenu.tsx`, `frontend/src/api/auth.ts`, `App.tsx`, `TaskBoardView.tsx`, `npm run build` + Playwright-verifisering | Verifisert lokalt i kodebasen og nettleser (`1280x800` & `1600x900`, lys/mørk modus). |
| **PRP-CAP-031** | **Toveis Kontekstbro mellom Lager (`Container`/`Item`) og Oppgaver (`Tasks`)** | `container_id`/`asset_id`/`include_subcontainers`-filtrering med `space_id`-isolasjon, `container_path`, `asset_container_id` og lav-beholdning-berikelse (`is_low_stock`, `has_low_stock_resources`, `low_stock_resource_count`) i task-API; inline `ContainerTasksSection` og teller-badges i `ContainerDetail` (forhåndsutfylt opprettelse, fullfør/start/rediger); klikkbare lokasjonspiller, kontekstfilter-banner og klikkbare lav-beholdning-varsler i `TaskBoardView` med sømløs kryssnavigasjon i `App.tsx`. | `app/api/tasks.py`, `app/schemas.py`, `tests/test_context_bridge.py`, `ContainerTasksSection.tsx`, `ContainerDetail.tsx`, `TaskBoardView.tsx`, `App.tsx`, `npm run build`, `151/151` pytest + Playwright E2E | Verifisert lokalt i kodebasen og nettleser (lys/mørk modus, fullflyt `Vaskemaskin` + `Color-vaskemiddel`). |

---

## 4. Groomed Kandidat-Backlog (`SPRINT 3 READY` / `NEXT` / `LATER` / `DEPENDENT`)

| ID | Mulighet | Ønsket brukerresultat | Fase | DoR | Viktigste ukjente / Discovery-gate / Krav før Sprint |
|---|---|---|---|---|---|
| **PRP-CAP-021** | **Gjenbrukbare Templates / Blueprints (`FR-02`)** | Lagre og gjenbruke standardiserte gjenstandsmaler (f.eks. «SAMLA 45L boks» eller «ThinkPad X220») for 1-klikks utfylling av tags, enhet, ikon, dimensjoner og metadata i `AddItemModal` | **SPRINT 3 READY** | 7/7 | Bygger direkte på `PRP-CAP-002` uten obligatorisk fremmednøkkel (`P1`). Lagres per `Space` (eller forhåndsdefinerte + brukerlagrede maler) med full `space_id`-isolasjon. |
| **PRP-CAP-013** | **Guidet plassering, lokalisering (`"Plasser i"` / `"Vis alt"`) og standardforslag** | Tydelig ikke-gamer terminologi på norsk/engelsk, filtrering av gyldige mål ved flytting, og `"Vis alt"` med forklarende `"Passer ikke"`-tooltips | **SPRINT 3 READY** | 6/7 | Henter UX-mekanismene fra [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md) inn i eksisterende flytte-modaler uten destruktiv database-omskriving. |
| **PRP-CAP-032** | **Automatisk Restock-forslag ved Lav Beholdning fra Oppgaveforbruk** | Når `PRP-CAP-028` trekker ned `Item.quantity` til `0` (`CONSUMED`) eller under terskel ved oppgavefullføring, dukker varen automatisk opp som restock-forslag | **NEXT** | 5/7 | Bygger direkte på hendelsene fra `PRP-CAP-028` (`ITEM_UPDATED` + `TASK_INSTANCE_COMPLETED`) og bør deles med/mate `PRP-CAP-005` Handleliste uten dobbelttelling (`P2`/`P3`). |
| **PRP-CAP-020** | **Utvidet Life-cycle: Proaktive varsler for service, garanti og utløp (`FR-01` Fase 2)** | Oversikt og varsling for utstyr der `warranty_until`, `expiry_date` eller `next_service_date` nærmer seg utløp, med 1-klikks opprettelse av vedlikeholdsoppgave (`TaskDefinition` koblet til `asset_id`) | **NEXT** | 6/7 | Fase 1 (strukturerte datofelter i `item_metadata` + badge i detaljvisning) er levert i Sprint 1. Fase 2 kobler utløpsdatoer direkte mot Oppgavetavlen. |
| **PRP-CAP-023B** | **Bildeopptak og bildeopplasting for gjenstander (`FR-04` Fase B)** | Knytte egne foto (f.eks. tatt med mobilkamera i boden med ett klikk) til en gjenstand med miniatyrbilde i listen | **NEXT** | 4/7 | Krever teknisk avklaring rundt lokal fillagring (Docker-volum `/data/uploads`), bildekomprimering/thumbnails og `space_id`-autorisert bildevisning. |
| **PRP-CAP-005** | **Handleliste / Restock-liste** | Planlegge kjøp (eller gjenanskaffelse når en vare settes til `CONSUMED`) og gjenbruke i beholdning | **NEXT** | 3/7 | Skal håndtere generiske behov, konkrete produkter eller begge? Må holde planlagte kjøp adskilt fra fysisk bekreftet beholdning (`P2`/`P3`). |
| **PRP-CAP-008** | **Kvitterings- eller CSV-import fra fil (Observasjons-staging)** | Skape strukturerte kjøps-/inventarobservasjoner fra CSV/PDF/bilde med forhåndsvisning før godkjenning | **NEXT** | 3/7 | Parsingskvalitet, duplikatkontroll og tydelig skille mellom *importert observasjon* og *bekreftet plassert i container*. |
| **PRP-CAP-022** | **Subtilt XP-poengsystem og Data Quality Quests (`FR-03`)** | Lettvekts gamification som gir poeng og små «quests» (f.eks. *«Berik 5 gjenstander som mangler tags eller mål»*) for å øke datakvaliteten over tid | **LATER** | 4/7 | Kan nå gjenbruke append-only `RewardLedger` fra Sprint 2 (`PRP-CAP-029`) + `events`-tabellen. Må ha en bryter for å skjule/vise slik at det aldri føles som støy. Bygger videre på den globale bryteren fra `PRP-UX-002`. |
| **PRP-CAP-024B** | **Lokal opplasting av PDF-manualer og vedlegg (`FR-05` Fase B)** | Laste opp PDF-datablader, kvitteringer og manualer direkte til PRP-serveren i stedet for kun eksterne URL-er | **LATER** | 3/7 | Bør dele fil-/blob-lagringsarkitektur og sikkerhetskontroller med `PRP-CAP-023B` (Bildeopplasting). |
| **PRP-CAP-019** | **Unified `Entity` Blueprint & Rigid Slot Mounting (`OCCUPIES_SLOT`)** | Modellere teknisk utstyr med dedikerte festepunkter/slots (`Monter i`), blåkopi-typer (`EntityType`), effektive dimensjoner ($W_e, H_e, D_e$) og graf-klare koblingstabeller | **LATER** | 2/7 | **Arkitektur-gate ([ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md)):** Må løse 4 blokkere før utførelse: (1) Bevare `P1` via standard/umålt `EntityType` og ubegrenset volum-fallback, (2) Legge til `space_id` på alle nye tabeller, (3) Legge til manglende `volumetric_capacity`-kolonne og eksisterende Item-felter, (4) Dokumentere migrerings- eller fasadestrategi. |
| **PRP-CAP-003** | **Fasong + relativ størrelse (`SC-04`)** | Omtrentlig romlig størrelse uten manuell oppmåling i millimeter | **LATER** | 2/7 | Er 3×3 formvalg + referanseslider forståelig og presist nok? Grovt volum alene er ikke nok til å avgjøre fysisk passform. |
| **PRP-CAP-004** | **Fysiske referanseobjekter** | Gjenkjennelige størrelsesankre og estimerte dimensjoner | **LATER** | 2/7 | Kildelisens, representativitet og tydelig markering av *estimert* vs. *bekreftet målt* (`P1`). |
| **PRP-CAP-006** | **Strekkodeskanning i butikk / bod** | Identifisere og avkrysse varer eller slå opp beholdning med mobilkamera | **LATER** | 2/7 | Gevinst vs. ekstra skanning; produktdekning og feiltreff. |
| **PRP-CAP-012** | **Anskaffelses- og leveringslivssyklus** | Skille planlagt, plukket, betalt, levert og beholdningsført | **LATER** | 2/7 | Hendelsesgrenser, korreksjoner og idempotente varelinjer. |
| **PRP-CAP-016** | **Generelt Integration Framework** | La flere leverandører levere observasjoner gjennom avgrensede adaptere | **LATER** | 1/7 | Utsatt iht. [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) til minst to reelle integrasjoner dokumenterer felles kontrakter. |
| **PRP-CAP-017** | **Home Assistant — videreutvikling** | Videreutvikle eksisterende HA-import ved reelt behov (f.eks. selektiv område-import, enhetsstatus eller hendelsesutløst `TRIGGER`-oppgave) | **LATER** | 3/7 | Hva mangler i dagens spesialintegrasjon? Ingen automatisk refaktorering uten konkret brukerbehov. |
| **PRP-CAP-007** | **Produktidentifikasjon og katalogoppslag (EAN/GTIN)** | Gjenbruke produktnavn, størrelse, modell og kategori fra strekkode | **DEPENDENT** | 1/7 | Datadekning, lisenser, EAN/GTIN-kvalitet, usikkerhet og kildeproveniens. |
| **PRP-CAP-009** | **E-postkvitteringer** | Fange ordrebekreftelser og kvitteringer uten dobbel inntasting | **DEPENDENT** | 1/7 | Brukerinitiert videresending først? E-posttilgang, samtykke og sikkerhet. |
| **PRP-CAP-010** | **Oda-ordreintegrasjon** | Gjenbruke varelinjer og leveringsstatus fra nettbutikken | **DEPENDENT** | 1/7 | Finnes dokumentert, autorisert tilgang for brukeren? Hva er faktisk levert vs. bestilt? |
| **PRP-CAP-011** | **REMA/Coop kvitteringsimport** | Gjenbruke eksisterende digital handlehistorikk | **DEPENDENT** | 1/7 | Eksport/API-rettigheter, format og vilkår; unngå uoffisiell scraping som standard. |
| **PRP-CAP-015** | **Duplikatkontroll og kildeproveniens** | Unngå dobbel import og kunne rette kildefeil på tvers av kilder | **DEPENDENT** | 2/7 | Nøkler og matching på tvers av ordre/kvittering/API, personvern. Må være på plass før automatiske importer (`PRP-CAP-008`–`011`). |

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

---

## 5. Discovery-scenarier og status

### SC-01 — Bod / Quick Capture (`DONE` i kode — inkl. `PRP-CAP-018` Batch Paste)
Brukeren velger «Bod → Hylle A → Boks 3», registrerer 20 gjenstander på rad med `Save & Add Another` (`Ctrl+Enter`) eller limer inn en liste i `Batch Paste`-modus, og finner dem igjen senere.

### SC-02 — Vedlikehold gjennom bruk og berikelse (`DONE` i Sprint 1)
Brukeren finner igjen en gjenstand i boden, endrer status til `IN_USE`, `BORROWED` eller `CONSUMED`, justerer antall med `+`/`-`-knapper direkte i listen, og legger til strukturert metadata (merke, modell, dimensjoner, garanti eller lenke til manual/KCS) uten å måtte skrive rå JSON.

### SC-03 — Oda / kvittering til beholdning (`LATER` / `DEPENDENT`)
Brukeren laster opp en ordrebekreftelse for 20 varer og senere en kvittering. PRP gjenkjenner revisjoner, unngår dobbelttelling og foreslår nye beholdningsendringer.

### SC-04 — Størrelse, fasong, maler og lagring (`SPRINT 3 READY` / `LATER`)
Brukeren oppretter nye bokser eller enheter fra en gjenbrukbar mal (`PRP-CAP-021`) eller vurderer fysisk passform (`PRP-CAP-003` / `PRP-CAP-019`).

### SC-05 — Husarbeid, KCS-forbedring i bruk og kjedede oppgaver (`DONE` i Sprint 2)
Brukeren registrerer en hurtigoppgave (`DRAFT`) eller starter en oppgave i **Oppgaver & KCS** (f.eks. *Vaske daglig mørkt / farget tøy*), fullfører den med faktisk tidsbruk og legger til et nytt KCS-fallgruvetips i samme økt (`TaskCompletionModal`). Neste kjedede steg (*Henge opp våt klesvask på stativ*) dukker opp i *Pågår / Venter* med nedtelling, fristfullføring belønnes med +20 % tidsfristbonus i uforanderlig `RewardLedger`, og koblede forbruksvarer trekkes automatisk fra lageret (`Item.quantity`).

---

## 6. Mal for nye Feature Requests (Inntak til neste Grooming Session)

Når nye ønsker eller idéer legges til i denne backloggen før neste grooming- og sprintplanleggingsmøte, legg dem inn i seksjon 7 nedenfor med følgende punkter:

1. **Tittel / Kort beskrivelse:** Hva ønsker du å kunne gjøre?
2. **Brukerreise / Kontekst:** I hvilken situasjon oppstår behovet (f.eks. i boden på mobil, ved arbeidsbenken på PC, under rydding, ved innkjøp)?
3. **Verdi vs. Friksjon (`P1`–`P4`):** Hvilken beslutning eller handling blir enklere, og krever det ekstra manuell registrering?
4. **Antatt prioritet:** `NOW` (neste sprint), `NEXT` (snart), eller `LATER` (idébank).

---

## 7. Innboks for nye Feature Requests (Tømt etter Grooming Session #5)

> *`FR-01` til `FR-05` fra runde 2 er groomet inn i tabellene i Seksjon 3 og 4 som `PRP-CAP-020` til `PRP-CAP-024`, og brukertest-feedback fra Session #5 (2026-11-30) er groomet direkte inn som `PRP-UX-002` i Seksjon 4 og 4.1. Legg gjerne inn nye forslag her før neste runde:*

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
