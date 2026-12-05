# ADR-0003 — Modulær monolitt, modulregister per Space og grenser for persondata

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decision owners:** PRP Product Owner / Maintainers
- **Baseline:** Post-EPIC UX-2 (`c0d5b99`), Alembic-revisjon `009_media_attachments`, pre-`MemberProfile`
- **Relatert plan:** [TECHNICAL_MODULARIZATION_PLAN.md](../TECHNICAL_MODULARIZATION_PLAN.md)

---

## 1. Kontekst

Personal Resource Planner (PRP) har vokst raskt gjennom funksjonelle faser for lager/containere, oppgave- og kunnskapssystem (KCS), innkjøp, matlager, oppskrifter, måltidsplan, medieopplasting og Data Quality Quests. Kodebasen har allerede sterke grunnprinsipper: Space-basert isolasjon (`space_id`), append-only hendelseslogg (`events` og `reward_ledger`), ekstern brukeridentitet (`subject_id`) og solid sikkerhets- og autorisasjonstestdekning.

Samtidig har den lagdelte monolitten fått voksende strukturelle flaskehalser i sentrale tverrdomene-filer (`app/models.py`, `app/schemas.py`, `app/api/tasks.py`, `app/services/recipe_service.py`, `FoodView.tsx`, `ContainerDetail.tsx`, `App.tsx`). Før vi introduserer persondata (`MemberProfile`), allergi-/kostholdsprofiler og utvidet flerbrukerstøtte (lokalt selvhostet og eventuell fremtidig driftet flerbrukertjeneste), må modulgrensene, aktivering per Space, lagringsabstraksjonen og persondata-hygienen formaliseres.

---

## 2. Beslutninger

### D1 — Modulær monolitt uten mikrotjenester

PRP forblir én samlet applikasjonsmonolitt (Flask + SQLAlchemy + React SPA), men refaktoreres til tydelige domenemoduler:

- **Backend:** Felles kjerne (`app/core/`) pluss domeneoppdelte modeller (`app/models/<domene>.py` med full re-eksport i `app/models/__init__.py` for Alembic), domeneoppdelte Pydantic-skjemaer (`app/schemas/<domene>.py`) og dekomponerte domenetjenester.
- **Frontend:** Slankt applikasjonsskall (`frontend/src/app/`), delte byggesteiner (`frontend/src/shared/`) og domeneorienterte feature-mapper (`frontend/src/features/<domene>/`).
- **Migrasjonshistorikk:** Eksisterende historiske Alembic-migrasjoner (`001`–`009`) endres ikke retroaktivt.

### D2 — Kjerneplattform vs. valgfrie Space-moduler (`space_modules`)

Funksjonaliteten deles i alltid-aktiv kjerneplattform og valgfrie forretningsmoduler som kan skrus av og på per `Space` via tabellen `space_modules`:

- **Kjerneplattform (alltid aktiv, kan ikke deaktiveres):**
  - `auth` (autentisering og `subject_id`-tilknytning)
  - `spaces` (Space-grense, medlemskap, roller, modulkonfigurasjon)
  - `events` (append-only hendelseslogg)
  - `media` (vedleggstjeneste for aktive moduler)
  - `search` (globalt søk som respekterer `space_id` og kun returnerer data fra aktive moduler)
- **Valgfrie forretningsmoduler (`default_enabled = True`):**
  - `inventory` (containere, gjenstander med `ASSET`/`CONSUMABLE`, maler, livssyklus)
  - `tasks` (oppgavedefinisjoner, kjøringer, kjeding, kunnskapsbase, belønninger og quests)
  - `procurement` (innkjøpsliste, påfyll, handleturer)
  - `food` (matlager med `FOOD`-domenet, utløpsdatoer, svinn, oppskrifter, måltidsplan)
  - `integrations` (Home Assistant-importør og fremtidige eksterne adaptere)

**Håndheving og sikkerhetsinvariant:**

1. `require_module_enabled` og `require_any_module_enabled` skal **alltid** kjøres **etter** Space-autentisering og medlemskapssjekk (`authorize_space_access`). En uautentisert bruker får `401`, og en bruker som ikke tilhører målets `Space` får `404 Space not found` — aldri `403 MODULE_DISABLED` (for å hindre lekkasje av Space-eksistens eller konfigurasjon).
2. Når et verifisert medlem kaller et endepunkt for en deaktivert modul, returnerer API-et **HTTP `403 Forbidden`** med standardisert JSON-payload:
   ```json
   {
     "error": "Module '<module_key>' is disabled for this space",
     "code": "MODULE_DISABLED",
     "module_key": "<module_key>",
     "space_id": "<space_id>"
   }
   ```
3. Kun `OWNER` (`space:admin`) kan endre modulkonfigurasjon (`PATCH /api/spaces/<space_id>/modules/<module_key>`), og endringen logges i `events` som `SPACE_MODULE_UPDATED` uten persondata i klartekst.
4. Delte lagringstabeller (`containers`, `items`, `item_templates`, `lifecycle`) skiller domener ved at `ASSET`/`CONSUMABLE` styres av `inventory` og `FOOD` styres av `food`. Globalt søk (`GET /items/search`) filtrerer automatisk bort domener hvis tilhørende modul er deaktivert.

### D3 — Infrastrukturadaptere og mediehygiene

- Filsystem-operasjoner i `media_service.py` abstraheres bak et tynt `StorageBackend`-grensesnitt (`put`, `get`, `delete`) med `LocalFilesystemStorage` som standard for selvhostet drift.
- Opplastede bilder skal alltid valideres og strippes for EXIF/GPS- og kamera-metadata ved opplasting.

### D4 — Pseudonym hendelseslogg og grenser for persondata (pre-`MemberProfile`)

- Append-only tabeller (`events`, `reward_ledger`) er uforanderlige historikklogger og skal behandles som **pseudonyme revisjonslogger**.
- **Invariant for hendelses-payload (`events.payload`):**
  - Skal **kun** inneholde stabile pseudonyme UUID-er (`actor_id`, `entity_id`, `space_id`) og tekniske diff-/tilstandsfelter.
  - Skal **aldri** inneholde brukerens navn, e-postadresse, helse-/allergidata eller andre frie personopplysninger i klartekst (eksisterende `sanitize_payload` utvides med PII-regler i oppryddingsløpet).
  - Visningsnavn for aktører løses opp dynamisk ved lesing mot bruker-/profiltabell med trygg fallback (f.eks. «Tidligere medlem») når profiler slettes eller anonymiseres.
- `UserAccount` (autentisering/`subject_id`) og `MemberProfile` (husholdningsmedlemmer, preferanser, eventuelle kostholds-/allergidata) holdes konseptuelt og datamessig adskilt fra hendelsesloggen.

---

## 3. Konsekvenser og Guardrails

### Fordeler

- Gir nye og selvhostede brukere en roligere opplevelse ved å kunne deaktivere uønskede moduler per Space.
- Etablerer et direkte koblingspunkt for fremtidige rettighets-/pakkenivåer uten å bygge faktureringslogikk nå.
- Hindrer at persondata låses inn i uforanderlige `events`-rader før `MemberProfile` innføres.
- Muliggjør stegvis, testbar refaktorering uten funksjonell regresjon.

### Kjente avveininger

- `containers` og `items` deles fortsatt mellom `inventory` og `food` (i tråd med regel #5 i `.antigravity/rules.md`), noe som krever eksplisitte domenevakter på delte ruter (`items.py`, `templates.py`, `lifecycle.py`).
- Frem til Fase 4 er fullført vil deaktivering av moduler håndheves i API-et før frontend-skallet skjuler menyvalg dynamisk.

### Guardrails for videre implementasjon

1. **Null lekkasje på tvers av Spaces:** Alle nye tabeller (`space_modules` og kommende tabeller) skal ha `space_id` med eksplisitt filtrering.
2. **Bakoverkompatibel standardaktivering:** Alle eksisterende og nyopprettede Spaces starter med alle 5 forretningsmoduler aktivert (`enabled = True`), og oppslag uten rad i `space_modules` faller trygt tilbake til `default_enabled = True`.
3. **Ingen ekstra støy-events ved Space-opprettelse:** Standardseeding av `space_modules` ved `POST /api/spaces` skal ikke utstede egne hendelser utover `SPACE_OWNERSHIP_INITIALIZED`.

---

## 4. Kodebasereferanser

- `app/core/module_registry.py` — sentralt modulregister, standardverdier og HTTP-vakter (`require_module_enabled`, `require_any_module_enabled`)
- `app/core/auth.py` og `app/core/authorization.py` — proxy-autentisering (`get_current_actor`, `get_actor_id`), Space- og kapabilitetsautorisering (`authorize_space_access`, `ROLE_CAPABILITIES`), og Space-scoping-hjelpere (`space_scoped_select`, `get_space_entity`, `require_space_entity`)
- `app/core/storage.py` og `app/services/media_service.py` — `StorageBackend`-grensesnitt (`LocalFilesystemStorage`, `InMemoryStorage`), filsystemfri media-tjeneste og EXIF/GPS-stripping
- `app/services/event_service.py` — Space-isolerte, append-only hendelser med automatisk redaksjon av både hemmeligheter og person-PII (`SENSITIVE_KEY_PATTERNS`, `PII_KEY_PATTERNS`)
- `app/models/identity.py` (`SpaceModule`, `VALID_SPACE_MODULES`, re-eksportert via `app/models/__init__.py`) — ORM-modell for per-Space modulkonfigurasjon
- `app/schemas/` (`common.py`, `identity.py`, `events.py`, `media.py`, `inventory.py`, `tasks.py`, `procurement.py`, `food.py`, med re-eksport i `__init__.py`) — domeneoppdelte Pydantic-skjemaer
- `app/api/tasks/`, `app/services/tasks/` og `app/services/recipes/` — oppdelte domene-pakker for oppgaver, belønning, oppskrifter og måltidsplan
- `migrations/versions/010_space_modules.py` — Alembic-migrasjon og idempotent backfill for eksisterende Spaces
- `app/api/spaces.py` (`GET/PATCH /api/spaces/<space_id>/modules`) — API for modulstyring
- `app/api/auth.py` (`GET /api/auth/me`) — eksponerer `enabled_modules` for aktivt Space (delegerer proxy-autentisering til `app/core/auth.py`)
