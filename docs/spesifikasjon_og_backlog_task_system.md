# Personal Resource Manager — Task, Knowledge & Chaining System Specification

**Status:** **LEVERT I KODEBASEN** (`Sprint 2 — DONE`, 2026-11-13) — Alle arbeidspakker (`WP-1`–`WP-6`) er implementert og verifisert med `147/147` Pytest-tester, Alembic-migrasjon `004_task_system` og live React/Flask-kjøring (`npm run build` + nettleserverifisering).  
**Neste groomet backlog:** Se Seksjon 7 nedenfor og [Future Capability Backlog](FUTURE_CAPABILITY_BACKLOG.md) (`PRP-CAP-030`, `PRP-UX-002`, `PRP-CAP-031`, `PRP-CAP-032`).

Dette dokumentet er den komplette tekniske spesifikasjonen og implementerings-backloggen for oppgave-, kunnskaps- og belønningsmodulen i **Personal Resource Manager / Planner (PRP)**. Dokumentet fungerer som arbeidskontrakt for utvikling og integrasjon i den eksisterende kodebasen.

---

## 1. Instrukser til Antigravity (Kontekst og Integrasjonskrav)

Før du skriver kode eller genererer databasemigrasjoner, **må** du inspisere den eksisterende kodebasen og følge disse integrasjonsreglene:

1. **Bevar eksisterende arkitektur og tester:**
   * Inspiser eksisterende mappestruktur, Flask-blueprints / API-ruter, SQLAlchemy-basemodeller, feilhåndtering, Alembic-migrasjoner og React/TypeScript-komponenter.
   * Kjør hele den eksisterende testsuiten før du starter. Alle eksisterende tester skal forbli 100 % grønne gjennom hele implementeringen.
2. **Gjenbruk eksisterende entiteter (Assets, Containers og Resources):**
   * **Ikke** opprett duplikate tabeller for fysiske eiendeler, rom/plasseringer eller lagerbeholdning/forbruksmateriell.
   * Koble oppgavemaler (`TaskDefinition`) mot eksisterende tabeller for eiendeler og beholdere via fremmednøkler (`asset_id` / `container_id`) og bruk koblingstabellen `task_resource_requirements` mot eksisterende ressurs-/varetabell.
   * Dersom husstandsmedlem/bruker (`HouseholdMember` / `User`) allerede finnes, koble `assigned_to` og `member_id` mot denne. Hvis ikke, opprett en lettvekts `HouseholdMember`-modell.
3. **Inkrementell leveranse:**
   * Implementer backloggen i kronologisk rekkefølge (`WP-1` til `WP-6`). Hver arbeidspakke skal verifiseres med automatiserte tester før neste påbegynnes.

---

## 2. Systemoversikt og Kjerneprinsipper

Systemet løser fem sammenhengende behov i husstanden:
1. **Lavterskel registrering (Quick Capture):** Opprett en oppgave på sekunder med kun en tittel (`DRAFT`), og foredle den over tid.
2. **Innebygd kunnskapsbase (KCS - Knowledge-Centered Service):** Dokumenter utstyr, forbruksmateriell, sjekkliste-steg og fallgruver direkte på oppgavemalen mens oppgaven utføres.
3. **Smart gjentakelse (Recurrence Engine):** Støtt både faste kalenderintervaller (`FIXED`), dynamiske intervaller regnet fra siste utførelse (`FLOATING`) og hendelsesstyrte oppgaver (`TRIGGER`).
4. **Kjedede oppgaver (Task Chaining):** Støtt flertrinnsprosesser med tidsforsinkelse (f.eks. *Start vaskemaskin* -> 2 timer -> *Heng opp våt klesvask* -> 24 timer -> *Brett og legg på plass tørt tøy*).
5. **Rettferdig fordeling og belønning:** Støtt fast eier, rotasjon (`ROUND_ROBIN`) og åpen tavle (`BOUNTY_POOL`), samt en uforanderlig poenglogg (`RewardLedger`).

### Arkitektonisk skille: Sjekkliste-steg vs. Kjedede oppgaver
* **Sjekkliste-steg (`TaskDefinition.knowledge_content.steps`):** Handlinger som utføres i én sammenhengende økt av samme person (f.eks. *tøm lommer -> lukk glidelåser -> fyll maskin -> start program*).
* **Kjedede oppgaver (`TaskFollowUpRule`):** Separate oppgaver som utløses automatisk når en forrige oppgave fullføres, men som krever **tidsforsinkelse** (`delay_minutes`), har **eget forfallsvindu** (`due_window_minutes`), og kan utføres av en annen person i husstanden.

---

## 3. Konsolidert Datamodell (PostgreSQL & SQLAlchemy)

Alle tabeller i PRP er underlagt **Space-isolasjon** (`space_id UUID NOT NULL REFERENCES spaces(id)`). Under `WP-1` er følgende eksisterende tabellkoblinger kartlagt i kodebasen (`app/models.py`):
- `space_id` -> `spaces.id`
- `asset_id` -> `items.id` (`ON DELETE SET NULL`)
- `container_id` -> `containers.id` (`ON DELETE SET NULL`)
- `resource_id` -> `items.id` (`ON DELETE CASCADE`)
- `default_assignee_id`, `last_assigned_member_id`, `assigned_to`, `member_id` -> `users.id`

For portabilitet mellom PostgreSQL (produksjon) og SQLite (lokal utvikling/test) bruker SQLAlchemy-modellene strengkolonner med `@validates`-sjekker og `CHECK`-begrensninger i tillegg til eventuelle Postgres-enum-typer.

```sql
-- Enums / Gyldige statusverdier
-- knowledge_status: ('DRAFT', 'VERIFIED')
-- assignment_mode: ('DIRECT', 'ROUND_ROBIN', 'BOUNTY_POOL')
-- recurrence_mode: ('FIXED', 'FLOATING', 'TRIGGER')
-- followup_assignment: ('INHERIT_PREVIOUS', 'BOUNTY_POOL', 'USE_TARGET_DEFAULT')
-- instance_status: ('SCHEDULED', 'OPEN', 'IN_PROGRESS', 'SNOOZED', 'DONE', 'SKIPPED')

-- 1. Oppgavemal og kunnskapsbærer (KCS)
CREATE TABLE task_definitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    title VARCHAR(200) NOT NULL,
    summary TEXT NULL,
    -- Kobling mot eksisterende PRP-entiteter
    asset_id UUID NULL REFERENCES items(id) ON DELETE SET NULL,
    container_id UUID NULL REFERENCES containers(id) ON DELETE SET NULL,
    category VARCHAR(100) NULL,
    estimated_minutes INTEGER NOT NULL DEFAULT 10 CHECK (estimated_minutes >= 1),
    difficulty_weight INTEGER NOT NULL DEFAULT 1 CHECK (difficulty_weight BETWEEN 1 AND 5),
    base_points INTEGER NOT NULL DEFAULT 10 CHECK (base_points >= 0),
    knowledge_status VARCHAR(20) NOT NULL DEFAULT 'DRAFT' CHECK (knowledge_status IN ('DRAFT', 'VERIFIED')),
    -- Struktur: {"steps": ["..."], "pitfalls": ["..."], "equipment_notes": ["..."]}
    knowledge_content JSONB NOT NULL DEFAULT '{"steps": [], "pitfalls": [], "equipment_notes": []}'::jsonb,
    default_assignment_mode VARCHAR(20) NOT NULL DEFAULT 'BOUNTY_POOL' CHECK (default_assignment_mode IN ('DIRECT', 'ROUND_ROBIN', 'BOUNTY_POOL')),
    default_assignee_id UUID NULL REFERENCES users(id),
    last_assigned_member_id UUID NULL REFERENCES users(id), -- Sporer siste tildeling ved ROUND_ROBIN
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Kobling mellom TaskDefinition og eksisterende ressurser/forbruksmateriell
CREATE TABLE task_resource_requirements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    task_def_id UUID NOT NULL REFERENCES task_definitions(id) ON DELETE CASCADE,
    resource_id UUID NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    quantity_needed NUMERIC(10, 2) NOT NULL DEFAULT 1 CHECK (quantity_needed >= 0),
    is_consumable BOOLEAN NOT NULL DEFAULT TRUE
);

-- 3. Gjentakelsesregler (Recurrence Engine)
CREATE TABLE recurrence_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    task_def_id UUID NOT NULL UNIQUE REFERENCES task_definitions(id) ON DELETE CASCADE,
    mode VARCHAR(20) NOT NULL DEFAULT 'FLOATING' CHECK (mode IN ('FIXED', 'FLOATING', 'TRIGGER')),
    rrule_string VARCHAR(255) NULL,       -- Brukes når mode = FIXED (RFC 5545)
    interval_days INTEGER NULL CHECK (interval_days >= 1), -- Brukes når mode = FLOATING (dager etter completed_at)
    trigger_condition VARCHAR(255) NULL,  -- Brukes når mode = TRIGGER
    grace_period_days INTEGER NOT NULL DEFAULT 2 CHECK (grace_period_days >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 4. Regler for kjedede oppfølgingsoppgaver (Task Chaining)
CREATE TABLE task_follow_up_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    source_task_def_id UUID NOT NULL REFERENCES task_definitions(id) ON DELETE CASCADE,
    target_task_def_id UUID NOT NULL REFERENCES task_definitions(id) ON DELETE CASCADE,
    trigger_status VARCHAR(20) NOT NULL DEFAULT 'DONE',
    delay_minutes INTEGER NOT NULL DEFAULT 0 CHECK (delay_minutes >= 0),
    due_window_minutes INTEGER NULL CHECK (due_window_minutes >= 1),
    assignment_mode VARCHAR(30) NOT NULL DEFAULT 'USE_TARGET_DEFAULT' CHECK (assignment_mode IN ('INHERIT_PREVIOUS', 'BOUNTY_POOL', 'USE_TARGET_DEFAULT')),
    is_optional BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT no_self_followup CHECK (source_task_def_id <> target_task_def_id)
);

-- 5. Konkrete oppgaveinstanser
CREATE TABLE task_instances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    task_def_id UUID NOT NULL REFERENCES task_definitions(id) ON DELETE CASCADE,
    assigned_to UUID NULL REFERENCES users(id),
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('SCHEDULED', 'OPEN', 'IN_PROGRESS', 'SNOOZED', 'DONE', 'SKIPPED')),
    parent_instance_id UUID NULL REFERENCES task_instances(id) ON DELETE SET NULL,
    chain_root_id UUID NULL REFERENCES task_instances(id) ON DELETE SET NULL,
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    due_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL,
    actual_minutes INTEGER NULL CHECK (actual_minutes >= 1),
    completion_notes TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Uforanderlig poeng- og belønningslogg (Append-only)
CREATE TABLE reward_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    space_id UUID NOT NULL REFERENCES spaces(id),
    member_id UUID NOT NULL REFERENCES users(id),
    instance_id UUID NULL REFERENCES task_instances(id) ON DELETE SET NULL,
    points_delta INTEGER NOT NULL,
    reason VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indekser
CREATE INDEX idx_task_definitions_space ON task_definitions(space_id);
CREATE INDEX idx_task_resource_req_space ON task_resource_requirements(space_id, task_def_id);
CREATE INDEX idx_task_instances_status_avail ON task_instances(space_id, status, available_at);
CREATE INDEX idx_task_instances_chain_root ON task_instances(chain_root_id);
CREATE INDEX idx_followup_source ON task_follow_up_rules(space_id, source_task_def_id);
CREATE INDEX idx_reward_ledger_member ON reward_ledger(space_id, member_id, created_at);
```

---

## 4. Forretningslogikk og Tjenestelag (Service Layer Rules)

### 4.1 KCS-arbeidsflyt (Capture -> Structure -> Reuse & Improve -> Verify)
* **Hurtigopprettelse:** En oppgave skal kunne opprettes med kun `title` (og et flagg `create_immediate_instance=True`). Den får da `knowledge_status = DRAFT`.
* **In-line forbedring ved fullføring:** Endepunktet `POST /api/spaces/<space_id>/tasks/instances/<id>/complete` (samt alias `POST /api/tasks/instances/<id>/complete`) skal akseptere valgfrie KCS-oppdateringer i samme payload:
  * `actual_minutes`: Lagres på `TaskInstance`. Dersom `update_estimate = True`, oppdateres også `estimated_minutes` på `TaskDefinition`.
  * `append_pitfall` / `append_step` / `append_equipment_note`: Legger til nye punkter i `knowledge_content` på `TaskDefinition`.
  * `mark_verified`: Setter `knowledge_status = VERIFIED`.
* **Automatisk forbrukstrekk (Lagerintegrasjon):** Når en `TaskInstance` settes til `DONE`, skal alle koblede `TaskResourceRequirement` der `is_consumable = True` automatisk trekke `quantity_needed` fra den tilknyttede gjenstandens `Item.quantity` (begrenset nedad til `0.00`). Dersom `Item.quantity` når `0` og gjenstandens status er `AVAILABLE` eller `IN_USE`, settes `Item.status = 'CONSUMED'`. Hver slik beholdningsendring skal logge et `ITEM_UPDATED`-event via `emit_event(...)` i samme transaksjon.
* **Append-only revisjonslogg (`events`):** Alle tilstandsendringer på definisjoner, regler, instanser og belønninger skal logge et uforanderlig event via `emit_event(...)`.

### 4.2 Gjentakelsesmotor (`RecurrenceEngine`)
Når en `TaskInstance` skifter status til `DONE` eller `SKIPPED`:
* **`FIXED`:** Beregn neste `due_at` ut fra planlagt forfallsdato og `rrule_string` (bruk `python-dateutil.rrule`).
* **`FLOATING`:** Beregn neste `due_at` som `completed_at + interval_days` dager.
* **`SNOOZED` vs. `SKIPPED`:**
  * `SNOOZED` flytter kun `due_at` på den aktive instansen og genererer **ingen** ny instans.
  * `SKIPPED` lukker instansen med $0$ poeng, genererer neste ordinære gjentakelse (hvis `RecurrenceRule` finnes), men **bryter** alle utgående `TaskFollowUpRule`-kjeder.

### 4.3 Kjedemotor (`TaskChainingEngine`) og DAG-validering
Når en `TaskInstance` skifter status til `DONE`:
1. Hent alle `TaskFollowUpRule` der `source_task_def_id` matcher oppgavemalen og der `is_optional = FALSE` (samt eventuelle valgfrie regler brukeren har valgt å trigge ved fullføring).
2. For hver regel opprettes en ny `TaskInstance`:
   * `parent_instance_id` = fullført instans sin `id`.
   * `chain_root_id` = fullført instans sin `chain_root_id` (eller fullført instans sin `id` dersom den var starten på kjeden).
   * `available_at` = `completed_at + delay_minutes`.
   * `status` = `SCHEDULED` dersom `delay_minutes` $> 0$, ellers `OPEN`.
   * `due_at` = `available_at + due_window_minutes` (hvis definert).
   * `assigned_to`:
     * `INHERIT_PREVIOUS`: Samme `member_id` som fullførte forrige steg.
     * `BOUNTY_POOL`: `NULL` (åpen for alle).
     * `USE_TARGET_DEFAULT`: Følger måloppgavens `default_assignment_mode`.
3. **Eksponering av `SCHEDULED`-instanser:** Spørringer etter aktive oppgaver (`OPEN`) skal automatisk inkludere (eller promotere) instanser der `status = SCHEDULED` og `available_at` $\le$ nåtid. Instanser der `available_at` $>$ nåtid returneres i en egen liste (`scheduled_waiting`) slik at grensesnittet kan vise nedtelling til oppgaven er klar.
4. **Sirkelsjekk (DAG-validering):** Ved opprettelse eller oppdatering av en `TaskFollowUpRule` skal tjenestelaget kjøre et dybde-først-søk (DFS) i grafen og kaste en valideringsfeil (`400 Bad Request`) dersom regelen skaper en syklus (`A -> B -> A`).

### 4.4 Poeng- og Belønningsmotor (`RewardEngine`)
* Standardberegning av `base_points` på en mal (kan overstyres manuelt):
  $$\text{base\_points} = \text{round}(\text{estimated\_minutes} \times (1 + (\text{difficulty\_weight} - 1) \times 0.25))$$
* Når en `TaskInstance` settes til `DONE`, opprettes en transaksjon i `reward_ledger`:
  * **Kjede-/Tidsfristbonus:** Dersom instansen har `parent_instance_id` og fullføres innen `due_at` (f.eks. henge opp våt vask før den blir sur), gis $+20\,\%$ bonuspoeng.

---

## 5. Implementerings-Backlog (Arbeidspakker)

> **Leveransestatus:** Samtlige 6 arbeidspakker (`WP-1` til `WP-6`) er fullført i Sprint 2 (`147` beståtte Pytest-tester inkludert `11` nye tester i `tests/test_task_system.py`, samt feilfri `tsc && vite build`).

### WP-1: Kodebase-inspeksjon og Arkitekturkartlegging (`Status: DONE`)
* **Oppgave:** Inspiser eksisterende modeller, migrasjoner, service-struktur og ruter i PRP-repoet. Identifiser nøyaktige tabell- og modellnavn for Assets, Containers, Resources og Users/Members.
* **Leveranse:** Kartlagt `spaces.id`, `items.id`, `containers.id`, `users.id` og `emit_event(...)` i Seksjon 3 og `app/models.py`.
* **Akseptansekriterium:** Alle eksisterende tester passerer uten endringer (`136/136` eksisterende tester grønne).

### WP-2: SQLAlchemy-modeller og Alembic-migrasjon (`Status: DONE`)
* **Oppgave:**
  1. Opprett SQLAlchemy-modeller for `TaskDefinition`, `TaskResourceRequirement`, `RecurrenceRule`, `TaskFollowUpRule`, `TaskInstance` og `RewardLedger`.
  2. Generer og verifiser Alembic-migrasjon som oppretter tabeller, enums og indekser.
* **Leveranse:** `app/models.py`, `app/schemas.py` (Pydantic v2-kontrakter) og `migrations/versions/004_task_knowledge_chaining_system.py` (`revision = '004_task_system'`, `down_revision = '003_data_integrity'`).
* **Akseptansekriterium:** `alembic upgrade head` og `alembic downgrade -1` fungerer feilfritt (verifisert i `tests/test_task_system.py::test_alembic_upgrade_and_downgrade_task_migration`). Enhetstester bekrefter CRUD, relasjoner og append-only `RewardLedger`.

### WP-3: Tjenestelag (Recurrence, Chaining, DAG-validering og Rewards) (`Status: DONE`)
* **Oppgave:** Implementer `app/services/task_service.py` med atomisk transaksjonshåndtering for:
  * `create_quick_task(...)`
  * `add_follow_up_rule(...)` med DFS-validering mot sirkulære avhengigheter (`TaskCycleValidationError`)
  * `complete_task_instance(...)` (inkl. KCS-oppdateringer, `+20 %` kjedefristbonus i `RewardLedger` og automatisk `Item.quantity`-forbrukstrekk)
  * `snooze_task_instance(...)` og `skip_task_instance(...)`
  * `promote_due_scheduled_instances(...)`
* **Leveranse:** `app/services/task_service.py`.
* **Akseptansekriterium:** Enhetstester i `tests/test_task_system.py` dekker `FLOATING` vs. `FIXED` gjentakelse, komplett 3-stegs klesvask-kjede, parallell tørketrommel-kjede, avvisning av sykluser (`A -> B -> C -> A`), `ROUND_ROBIN`-fordeling, auto-forbruk av `Item` og verifisering av at `SKIPPED` bryter kjeden mens `SNOOZED` bevarer aktiv instans.

### WP-4: REST API-endepunkter og Integrasjonstester (`Status: DONE`)
* **Oppgave:** Eksponer funksjonaliteten via Flask Blueprint (`app/api/tasks.py`, registrert i `app/__init__.py`) med kanoniske space-scopede ruter (`/api/spaces/<uuid:space_id>/tasks/...` og `/api/spaces/<uuid:space_id>/rewards/...`) beskyttet av `authorize_space_access(...)`, samt bakoverkompatible alias-ruter (`/api/tasks/...` og `/api/rewards/...` som løser `space_id` fra query/body/default):
  * `GET /api/spaces/<space_id>/tasks/definitions` og `POST /api/spaces/<space_id>/tasks/definitions`
  * `GET /api/spaces/<space_id>/tasks/definitions/<id>` og `PATCH /api/spaces/<space_id>/tasks/definitions/<id>`
  * `POST /api/spaces/<space_id>/tasks/definitions/<id>/follow-ups`
  * `POST /api/spaces/<space_id>/tasks/definitions/<id>/trigger` (manuell opprettelse av ny instans)
  * `GET /api/spaces/<space_id>/tasks/instances` (støtt filtrering på `view=ready_now`, `view=scheduled_waiting`, `view=bounty_pool`, `view=all`, `assigned_to`)
  * `POST /api/spaces/<space_id>/tasks/instances/<id>/complete`
  * `POST /api/spaces/<space_id>/tasks/instances/<id>/snooze`
  * `POST /api/spaces/<space_id>/tasks/instances/<id>/skip`
  * `POST /api/spaces/<space_id>/tasks/instances/<id>/claim`
  * `POST /api/spaces/<space_id>/tasks/seed` (idempotent seeding av husholdningskatalog)
  * `GET /api/spaces/<space_id>/rewards/summary` og `POST /api/spaces/<space_id>/rewards/redeem`
  * *(Samtlige endepunkter eksponeres også som `/api/tasks/...` og `/api/rewards/...` alias).*
* **Akseptansekriterium:** Ende-til-ende integrasjonstester via HTTP-klient i `tests/test_task_system.py` dekker hele livssyklusen, space-isolasjon og RBAC. Alle 147 Pytest-tester kjører grønt.

### WP-5: Idempotent Seed-script med Husstands- og Klesvask-katalog (`Status: DONE`)
* **Oppgave:** Implementer idempotent seeding som legger inn oppgavekatalogen i Seksjon 6 nedenfor (`23` oppgavemaler og `10` kjedede `TaskFollowUpRule`-regler), ferdig satt opp med `RecurrenceRule` og `knowledge_content`.
* **Leveranse:** `app/services/task_seed_service.py`, `scripts/seed_tasks.py` samt automatisk oppstartsseeding i `app/database.py::bootstrap_database` (kun ikke-produksjon) og `POST .../tasks/seed`.
* **Akseptansekriterium:** Verifisert via `test_seed_household_tasks_is_idempotent` at gjentatte kjøringer ikke skaper duplikater.

### WP-6: React/TypeScript Frontend-moduler (`Status: DONE`)
* **Oppgave:** Bygg grensesnittet i tråd med eksisterende designsystem i PRP:
  1. **Hurtiglogg-linje (Quick Capture Bar):** Skriv oppgavetittel + Enter for umiddelbar registrering.
  2. **Oppgavetavle med faner:**
     * *Klar nå (`OPEN` / `IN_PROGRESS`)* — uthev tidskritiske kjedeoppgaver og åpne Bounty-oppgaver.
     * *Pågår / Venter (`SCHEDULED`)* — vis nedtelling til kjedede oppgaver blir klare (f.eks. *«Henge opp våt klesvask — klar om 45 min»*).
     * *Kunnskapsbase & Maler (`TaskDefinition`)* — filtrer på kategori og `DRAFT` / `VERIFIED`, samt kjede-editor.
  3. **Oppgavekort & Fullføringsmodal:** Vis sjekkliste, nødvendig utstyr/ressurser og KCS-fallgruver. Ved fullføring kan brukeren registrere faktisk tid og legge til nye KCS-tips med ett klikk.
  4. **Poengoversikt:** Vis poengsaldo per husstandsmedlem, innløsning og siste hendelser fra `RewardLedger`.
* **Leveranse:** `frontend/src/types/domain.ts`, `frontend/src/api/tasks.ts`, `frontend/src/components/TaskBoardView.tsx`, `frontend/src/components/TaskCompletionModal.tsx` og toppmeny-veksler i `frontend/src/App.tsx`.
* **Akseptansekriterium:** `npm run build` (`tsc && vite build`) passerer med exit code `0`, og live-visning i nettleser på `http://localhost:5000` fungerer uten konsoll- eller API-feil.

---

## 6. Komplett Seed-katalog for WP-5

Bruk følgende domenedata som grunnlag for seed-scriptet i `WP-5`.

### 6.1 Klesvask-livssyklus (Med kjedede oppfølgingsregler)

| Tittel | Kategori | Rytme (`mode`) | Tid (min) | Tyngde (1-5) | KCS-innhold (Utstyr, Steg og Fallgruver) | Oppfølgingsregel (`TaskFollowUpRule`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Sortere skittentøy etter farge og tekstil** | Klesvask | `FLOATING`: 4 dager | 5 | 1 | **Steg:** Del i mørkt, lyst, 60 grader (håndklær/sengetøy), treningstøy og ull. | Ingen |
| **Vaske daglig mørkt / farget tøy (40 grader)** | Klesvask | `FLOATING`: 4 dager | 5 | 1 | **Utstyr:** Color-vaskemiddel, vaskepose. **Steg:** Tøm lommer, lukk glidelåser, vreng plagg med trykk. **Fallgruve:** Fyll maks 3/4 trommel for ren skylling. | -> *Henge opp våt klesvask på stativ* (`delay`: 120 min, `window`: 60 min, `INHERIT_PREVIOUS`) |
| **Vaske treningstøy og tekniske plagg** | Klesvask | `FLOATING`: 4 dager | 5 | 2 | **Utstyr:** Flytende vaskemiddel, evt. klar eddik. **Steg:** Sport/Syntetisk program 30-40 grader. **Fallgruve:** Bruk ALDRI tøymykner (tetter porer og låser svettelukt). | -> *Henge opp våt klesvask på stativ* (`delay`: 90 min, `window`: 60 min, `INHERIT_PREVIOUS`) |
| **Vaske håndklær, kluter og badematte (60 grader)** | Klesvask | `FIXED`: Hver søndag | 5 | 1 | **Steg:** Vask på 60 grader med full sentrifuge. **Fallgruve:** Ikke bruk tøymykner (reduserer oppsugingsevnen). | -> *Tørke håndklær og sengetøy i trommel* (`delay`: 150 min, `window`: 90 min, `INHERIT_PREVIOUS`) |
| **Vaske sengetøy og laken (60 grader)** | Klesvask | `FLOATING`: 14 dager | 5 | 2 | **Steg:** Vask på 60 grader. **Fallgruve:** Lukk glidelås/knapper på dynetrekk så småplagg ikke samler seg inne i trekket. | -> *Tørke håndklær og sengetøy i trommel* (`delay`: 150 min, `window`: 90 min, `INHERIT_PREVIOUS`) |
| **Vaske ull, silke og finvask (30 grader)** | Klesvask | `TRIGGER`: Ved behov | 5 | 2 | **Utstyr:** Ullvaskemiddel uten enzymer (Milo). **Steg:** Ullprogram 30 grader, lav sentrifuge (maks 800 omdr.). | -> *Tørke og forme ullplagg flatt* (`delay`: 60 min, `window`: 30 min, `INHERIT_PREVIOUS`) |
| **Henge opp våt klesvask på stativ** | Klesvask | `TRIGGER`: Kjedet | 10 | 2 | **Utstyr:** Tørkestativ, kleshengere. **Steg:** Rist hvert plagg godt før oppheng; heng skjorter på henger. | -> *Ta ned tørt tøy, brette og legge i skap* (`delay`: 1440 min, `window`: 2880 min, `BOUNTY_POOL`) |
| **Tørke håndklær og sengetøy i trommel** | Klesvask | `TRIGGER`: Kjedet | 5 | 1 | **Utstyr:** Tørkeballer. **Steg:** Sjekk at lofilter er rent før start. | -> *Ta ned tørt tøy, brette og legge i skap* (`delay`: 150 min, `window`: 720 min, `BOUNTY_POOL`) + -> *Tømme lofilter og vannbeholder på trommel* (`delay`: 150 min, `window`: 240 min, `INHERIT_PREVIOUS`) |
| **Tørke og forme ullplagg flatt** | Klesvask | `TRIGGER`: Kjedet | 5 | 2 | **Steg:** Legg flatt på tørt håndkle over stativ og strekk forsiktig i fasong. **Fallgruve:** Aldri heng våt ull på kleshenger. | -> *Ta ned tørt tøy, brette og legge i skap* (`delay`: 1440 min, `window`: 2880 min, `BOUNTY_POOL`) |
| **Ta ned tørt tøy, brette og legge i skap** | Klesvask | `TRIGGER`: Kjedet | 15 | 2 | **Steg:** Brett tøy, par sokker og legg på plass. **Fallgruve:** Kjenn på tykke sømmer at plagget er 100 % tørt før skapet lukkes. | Ingen |
| **Tømme lofilter og vannbeholder på trommel** | Klesvask | `TRIGGER`: Kjedet | 2 | 1 | **Steg:** Fjern lo fra filteret og tøm kondensbeholderen. | Ingen |

### 6.2 Generelt Husarbeid, Vedlikehold og Sikkerhet

| Tittel | Kategori | Rytme (`mode`) | Tid (min) | Tyngde (1-5) | KCS-innhold (Utstyr, Steg og Fallgruver) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Rense filter og kjøre maskinrens på oppvaskmaskin** | Kjøkken | `FLOATING`: 30 dager | 10 | 2 | **Utstyr:** Maskinrens, glansemiddel, oppvasksalt. **Steg:** Ta ut og skyll bunnfilter, sjekk dyser i spylearmer, kjør tom maskin på høy temperatur med maskinrens. |
| **Avkalke og rengjøre kaffetrakter** | Kjøkken | `FLOATING`: 21 dager | 15 | 2 | **Utstyr:** Avkalkingsmiddel. **Steg:** Kjør igjennom avkalkingsblanding, etterfulgt av 2 runder med helt rent vann. |
| **Tømme og vaske kjøleskap** | Kjøkken | `FLOATING`: 30 dager | 20 | 3 | **Utstyr:** Mildt såpevann, mikrofiberklut. **Steg:** Sjekk datostempling, vask hyller, stake opp dreneringshull i bakvegg. |
| **Rengjøre fettfilter i kjøkkenvifte** | Kjøkken | `FLOATING`: 45 dager | 15 | 3 | **Steg:** Løsne metallfiltre og bløtlegg i varmt zalovann eller kjør i oppvaskmaskin på lav varme. La tørke helt før montering. |
| **Rense sluk og vannlås i dusj** | Bad & VVS | `FLOATING`: 21 dager | 10 | 4 | **Utstyr:** Gummihansker, slukkrok, bøtte. **Steg:** Ta opp vannlås, fjern hår og såperester, skyll godt. **Fallgruve:** Sørg for at pakningen sitter tett og etterfyll med vann for å hindre kloakklukt. |
| **Rense nålefelle og kjøre trommelrens (90 grader)** | Vaskerom | `FLOATING`: 45 dager | 15 | 3 | **Utstyr:** Lav skål, håndkle, maskinrens. **Steg:** Tøm restvann via taps-slange nederst, skru ut nålefelle, tørk gummibelg, kjør tom maskin på 90 grader. |
| **Bytte filter i balansert ventilasjon** | Teknisk | `FIXED`: Hver 6. måned | 15 | 2 | **Utstyr:** Filtersett (F7/G4). **Steg:** Trekk ut støpsel/slå av strøm før serviceluke åpnes, støvsug filterkammer, sett inn nye filtre i riktig luftretning. |
| **Rense støvfilter på varmepumpe** | Inneklima | `FLOATING`: 14 dager | 10 | 2 | **Utstyr:** Støvsuger med børstemunnstykke. **Fallgruve:** Bruk aldri varmt vann på filtrene (rammen kan krympe eller deformeres). |
| **Skifte sengetøy og lufte dyner** | Soverom | `FLOATING`: 14 dager | 15 | 2 | **Steg:** Ta av sengetøy, luft dyner og la madrass lufte i 20 min før nytt laken legges på. Roter overmadrass. *(Kan kjedes direkte til Vaske sengetøy 60 grader).* |
| **Teste røykvarslere og sjekke brannslukningsapparat** | Sikkerhet | `FIXED`: Kvartalsvis | 10 | 1 | **Utstyr:** 9V/litium-batteri ved behov. **Steg:** Trykk testknapp på alle varslere, støvsug dem forsiktig utvendig, snu pulverapparat opp-ned og sjekk at nålen står i grønt felt. |
| **Stenge utekran og drenere rør før frost** | Utendørs | `FIXED`: Årlig (oktober) | 10 | 2 | **Steg:** Steng innvendig stoppekran, koble fra hageslange, åpne utekran helt slik at restvann renner ut. |
| **Bære ut rest-, mat- og plastavfall** | Hverdag | `FIXED`: Ukentlig før tømming | 5 | 1 | **Utstyr:** Nye avfallsposer. **Steg:** Knyt igjen poser, bær i riktig dunk ute, legg ny pose i bunnen av bøtten med en gang. |

---

## 7. Fase 2-utvidelser og Kryssdomene-backlog (Groomet etter Sprint 2)

Etter at kjernesystemet (`WP-1`–`WP-6`) er levert i kodebasen og verifisert i nettleseren, er følgende konkrete oppfølgingskapabiliteter groomet inn i [Future Capability Backlog](FUTURE_CAPABILITY_BACKLOG.md) for neste inkrement (Sprint 3+):

1. **`PRP-CAP-030` (`DONE` — 2026-11-13) — Strukturert Oppgavemal-editor & UX-paritet (`UX-1`–`UX-4`):**
   * Levert i `frontend/src/components/TaskDefinitionModal.tsx` og `TaskBoardView.tsx`: støtte for `+ Detaljer` direkte ved opprettelse (`UX-1`) og dobbeltklikk / `Rediger`-knapp (`UX-2`) på alle oppgavekort (`Klar nå`, `Pågår / Venter`, `Kunnskapsbase & Maler`) for å redigere sjekkliste, fallgruver, utstyr, `RecurrenceRule`, `container_id`, `asset_id` og `TaskResourceRequirement`.
2. **`PRP-CAP-031` (`DONE` — 2026-11-30) — Toveis Kontekstbro mellom Lager (`Container`/`Item`) og Oppgaver (`TaskDefinition`/`TaskInstance`):**
   * Levert i `app/api/tasks.py`, `app/schemas.py`, `tests/test_context_bridge.py`, `frontend/src/components/ContainerTasksSection.tsx`, `ContainerDetail.tsx`, `TaskBoardView.tsx`, `TaskDefinitionModal.tsx` og `App.tsx`: `container_id`/`asset_id`/`include_subcontainers`-filtrering og `container_path`/`asset_container_id`/lav-beholdning-berikelse i task-API; inline vedlikeholdsseksjon og teller-badges i `ContainerDetail` med forhåndsutfylt opprettelse og fullføring på stedet; klikkbare sti-piller, kontekstfilter-banner og klikkbare lav-beholdning-varsler i `TaskBoardView` med sømløs navigasjon begge veier.
3. **`PRP-CAP-032` (`NEXT`, DoR 5/7) — Automatisk Restock-forslag ved Lav Beholdning fra Oppgaveforbruk:**
   * Knytte automatisk beholdningstrekk (`PRP-CAP-028`, som setter `Item.status = 'CONSUMED'` ved `0.00`) opp mot fremtidig handle-/restock-liste (`PRP-CAP-005`), slik at tomt vaskemiddel eller ventilasjonsfilter automatisk foreslås for innkjøp uten dobbeltregistrering (`P2`/`P3`).
4. **`PRP-UX-002` (`DONE` — 2026-11-30) — Global togglebar `RewardLedger` (Poengoversikt) i header & «Mer»-meny:**
   * Levert i `frontend/src/components/RewardsPanel.tsx`, `HeaderMoreMenu.tsx`, `frontend/src/api/auth.ts`, `App.tsx` og `TaskBoardView.tsx`: løfter `Poengoversikt` (`WP-6` punkt 4) ut av `TaskBoardView.tsx` til en global, togglebar sidekomponent styrt fra headerbarens poengsum rett bak innlogget bruker (`GET /api/auth/me`), med `Oppdater data`, `Import HA` og `Seed standardkatalog` samlet i «Mer»-menyen sist på headerbaren. Se full beskrivelse og akseptansekriterier i [Future Capability Backlog](FUTURE_CAPABILITY_BACKLOG.md) (Seksjon 3 & 4.1).
