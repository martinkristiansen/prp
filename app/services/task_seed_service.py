from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tasks import (
    RecurrenceRule,
    TaskDefinition,
    TaskFollowUpRule,
    TaskInstance,
)
from app.services.event_service import emit_event
from app.services.tasks import (
    calculate_base_points,
    validate_followup_dag,
)

HOUSEHOLD_TASK_CATALOG: list[dict[str, Any]] = [
    # 6.1 Klesvask-livssyklus
    {
        "title": "Sortere skittentøy etter farge og tekstil",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Del i mørkt, lyst, 60 grader (håndklær/sengetøy), treningstøy og ull."],
            "pitfalls": [],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 4},
    },
    {
        "title": "Vaske daglig mørkt / farget tøy (40 grader)",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Tøm lommer", "Lukk glidelåser", "Vreng plagg med trykk"],
            "pitfalls": ["Fyll maks 3/4 trommel for ren skylling."],
            "equipment_notes": ["Color-vaskemiddel", "Vaskepose"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 4},
    },
    {
        "title": "Vaske treningstøy og tekniske plagg",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Sport/Syntetisk program 30-40 grader."],
            "pitfalls": ["Bruk ALDRI tøymykner (tetter porer og låser svettelukt)."],
            "equipment_notes": ["Flytende vaskemiddel", "Evt. klar eddik"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 4},
    },
    {
        "title": "Vaske håndklær, kluter og badematte (60 grader)",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Vask på 60 grader med full sentrifuge."],
            "pitfalls": ["Ikke bruk tøymykner (reduserer oppsugingsevnen)."],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FIXED", "rrule_string": "FREQ=WEEKLY;BYDAY=SU"},
    },
    {
        "title": "Vaske sengetøy og laken (60 grader)",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Vask på 60 grader."],
            "pitfalls": ["Lukk glidelås/knapper på dynetrekk så småplagg ikke samler seg inne i trekket."],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 14},
    },
    {
        "title": "Vaske ull, silke og finvask (30 grader)",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Ullprogram 30 grader, lav sentrifuge (maks 800 omdr.)."],
            "pitfalls": [],
            "equipment_notes": ["Ullvaskemiddel uten enzymer (Milo)"],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Ved behov"},
    },
    {
        "title": "Henge opp våt klesvask på stativ",
        "category": "Klesvask",
        "estimated_minutes": 10,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Rist hvert plagg godt før oppheng", "Heng skjorter på henger"],
            "pitfalls": [],
            "equipment_notes": ["Tørkestativ", "Kleshengere"],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Kjedet"},
    },
    {
        "title": "Tørke håndklær og sengetøy i trommel",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Sjekk at lofilter er rent før start."],
            "pitfalls": [],
            "equipment_notes": ["Tørkeballer"],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Kjedet"},
    },
    {
        "title": "Tørke og forme ullplagg flatt",
        "category": "Klesvask",
        "estimated_minutes": 5,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Legg flatt på tørt håndkle over stativ og strekk forsiktig i fasong."],
            "pitfalls": ["Aldri heng våt ull på kleshenger."],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Kjedet"},
    },
    {
        "title": "Ta ned tørt tøy, brette og legge i skap",
        "category": "Klesvask",
        "estimated_minutes": 15,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Brett tøy, par sokker og legg på plass."],
            "pitfalls": ["Kjenn på tykke sømmer at plagget er 100 % tørt før skapet lukkes."],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Kjedet"},
    },
    {
        "title": "Tømme lofilter og vannbeholder på trommel",
        "category": "Klesvask",
        "estimated_minutes": 2,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": ["Fjern lo fra filteret og tøm kondensbeholderen."],
            "pitfalls": [],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "TRIGGER", "trigger_condition": "Kjedet"},
    },
    # 6.2 Generelt Husarbeid, Vedlikehold og Sikkerhet
    {
        "title": "Rense filter og kjøre maskinrens på oppvaskmaskin",
        "category": "Kjøkken",
        "estimated_minutes": 10,
        "difficulty_weight": 2,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Ta ut og skyll bunnfilter",
                "Sjekk dyser i spylearmer",
                "Kjør tom maskin på høy temperatur med maskinrens",
            ],
            "pitfalls": [],
            "equipment_notes": ["Maskinrens", "Glansemiddel", "Oppvasksalt"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 30},
    },
    {
        "title": "Avkalke og rengjøre kaffetrakter",
        "category": "Kjøkken",
        "estimated_minutes": 15,
        "difficulty_weight": 2,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": ["Kjør igjennom avkalkingsblanding, etterfulgt av 2 runder med helt rent vann."],
            "pitfalls": [],
            "equipment_notes": ["Avkalkingsmiddel"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 21},
    },
    {
        "title": "Tømme og vaske kjøleskap",
        "category": "Kjøkken",
        "estimated_minutes": 20,
        "difficulty_weight": 3,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Sjekk datostempling",
                "Vask hyller",
                "Stake opp dreneringshull i bakvegg",
            ],
            "pitfalls": [],
            "equipment_notes": ["Mildt såpevann", "Mikrofiberklut"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 30},
    },
    {
        "title": "Rengjøre fettfilter i kjøkkenvifte",
        "category": "Kjøkken",
        "estimated_minutes": 15,
        "difficulty_weight": 3,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Løsne metallfiltre og bløtlegg i varmt zalovann eller kjør i oppvaskmaskin på lav varme.",
                "La tørke helt før montering.",
            ],
            "pitfalls": [],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 45},
    },
    {
        "title": "Rense sluk og vannlås i dusj",
        "category": "Bad & VVS",
        "estimated_minutes": 10,
        "difficulty_weight": 4,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": ["Ta opp vannlås, fjern hår og såperester, skyll godt."],
            "pitfalls": ["Sørg for at pakningen sitter tett og etterfyll med vann for å hindre kloakklukt."],
            "equipment_notes": ["Gummihansker", "Slukkrok", "Bøtte"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 21},
    },
    {
        "title": "Rense nålefelle og kjøre trommelrens (90 grader)",
        "category": "Vaskerom",
        "estimated_minutes": 15,
        "difficulty_weight": 3,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Tøm restvann via taps-slange nederst",
                "Skru ut nålefelle",
                "Tørk gummibelg",
                "Kjør tom maskin på 90 grader",
            ],
            "pitfalls": [],
            "equipment_notes": ["Lav skål", "Håndkle", "Maskinrens"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 45},
    },
    {
        "title": "Bytte filter i balansert ventilasjon",
        "category": "Teknisk",
        "estimated_minutes": 15,
        "difficulty_weight": 2,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Trekk ut støpsel/slå av strøm før serviceluke åpnes",
                "Støvsug filterkammer",
                "Sett inn nye filtre i riktig luftretning",
            ],
            "pitfalls": [],
            "equipment_notes": ["Filtersett (F7/G4)"],
        },
        "recurrence": {"mode": "FIXED", "rrule_string": "FREQ=MONTHLY;INTERVAL=6"},
    },
    {
        "title": "Rense støvfilter på varmepumpe",
        "category": "Inneklima",
        "estimated_minutes": 10,
        "difficulty_weight": 2,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": ["Støvsug støvfiltrene forsiktig med børstemunnstykke."],
            "pitfalls": ["Bruk aldri varmt vann på filtrene (rammen kan krympe eller deformeres)."],
            "equipment_notes": ["Støvsuger med børstemunnstykke"],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 14},
    },
    {
        "title": "Skifte sengetøy og lufte dyner",
        "category": "Soverom",
        "estimated_minutes": 15,
        "difficulty_weight": 2,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": [
                "Ta av sengetøy, luft dyner og la madrass lufte i 20 min før nytt laken legges på.",
                "Roter overmadrass.",
            ],
            "pitfalls": [],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FLOATING", "interval_days": 14},
    },
    {
        "title": "Teste røykvarslere og sjekke brannslukningsapparat",
        "category": "Sikkerhet",
        "estimated_minutes": 10,
        "difficulty_weight": 1,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Trykk testknapp på alle varslere",
                "Støvsug dem forsiktig utvendig",
                "Snu pulverapparat opp-ned og sjekk at nålen står i grønt felt",
            ],
            "pitfalls": [],
            "equipment_notes": ["9V/litium-batteri ved behov"],
        },
        "recurrence": {"mode": "FIXED", "rrule_string": "FREQ=MONTHLY;INTERVAL=3"},
    },
    {
        "title": "Stenge utekran og drenere rør før frost",
        "category": "Utendørs",
        "estimated_minutes": 10,
        "difficulty_weight": 2,
        "default_assignment_mode": "ROUND_ROBIN",
        "knowledge_content": {
            "steps": [
                "Steng innvendig stoppekran",
                "Koble fra hageslange",
                "Åpne utekran helt slik at restvann renner ut",
            ],
            "pitfalls": [],
            "equipment_notes": [],
        },
        "recurrence": {"mode": "FIXED", "rrule_string": "FREQ=YEARLY;BYMONTH=10;BYMONTHDAY=1"},
    },
    {
        "title": "Bære ut rest-, mat- og plastavfall",
        "category": "Hverdag",
        "estimated_minutes": 5,
        "difficulty_weight": 1,
        "default_assignment_mode": "BOUNTY_POOL",
        "knowledge_content": {
            "steps": [
                "Knyt igjen poser",
                "Bær i riktig dunk ute",
                "Legg ny pose i bunnen av bøtten med en gang",
            ],
            "pitfalls": [],
            "equipment_notes": ["Nye avfallsposer"],
        },
        "recurrence": {"mode": "FIXED", "rrule_string": "FREQ=WEEKLY;BYDAY=MO"},
    },
]

HOUSEHOLD_FOLLOWUP_RULES: list[dict[str, Any]] = [
    {
        "source_title": "Vaske daglig mørkt / farget tøy (40 grader)",
        "target_title": "Henge opp våt klesvask på stativ",
        "delay_minutes": 120,
        "due_window_minutes": 60,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Vaske treningstøy og tekniske plagg",
        "target_title": "Henge opp våt klesvask på stativ",
        "delay_minutes": 90,
        "due_window_minutes": 60,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Vaske håndklær, kluter og badematte (60 grader)",
        "target_title": "Tørke håndklær og sengetøy i trommel",
        "delay_minutes": 150,
        "due_window_minutes": 90,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Vaske sengetøy og laken (60 grader)",
        "target_title": "Tørke håndklær og sengetøy i trommel",
        "delay_minutes": 150,
        "due_window_minutes": 90,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Vaske ull, silke og finvask (30 grader)",
        "target_title": "Tørke og forme ullplagg flatt",
        "delay_minutes": 60,
        "due_window_minutes": 30,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Henge opp våt klesvask på stativ",
        "target_title": "Ta ned tørt tøy, brette og legge i skap",
        "delay_minutes": 1440,
        "due_window_minutes": 2880,
        "assignment_mode": "BOUNTY_POOL",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Tørke håndklær og sengetøy i trommel",
        "target_title": "Ta ned tørt tøy, brette og legge i skap",
        "delay_minutes": 150,
        "due_window_minutes": 720,
        "assignment_mode": "BOUNTY_POOL",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Tørke håndklær og sengetøy i trommel",
        "target_title": "Tømme lofilter og vannbeholder på trommel",
        "delay_minutes": 150,
        "due_window_minutes": 240,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": False,
        "sort_order": 1,
    },
    {
        "source_title": "Tørke og forme ullplagg flatt",
        "target_title": "Ta ned tørt tøy, brette og legge i skap",
        "delay_minutes": 1440,
        "due_window_minutes": 2880,
        "assignment_mode": "BOUNTY_POOL",
        "is_optional": False,
        "sort_order": 0,
    },
    {
        "source_title": "Skifte sengetøy og lufte dyner",
        "target_title": "Vaske sengetøy og laken (60 grader)",
        "delay_minutes": 0,
        "due_window_minutes": 180,
        "assignment_mode": "INHERIT_PREVIOUS",
        "is_optional": True,
        "sort_order": 0,
    },
]


def seed_household_tasks(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID | None = None,
    spawn_initial_instances: bool = True,
) -> dict[str, int]:
    """
    Idempotently seeds the 23 household & laundry TaskDefinitions, RecurrenceRules,
    and TaskFollowUpRules from Section 6 of the specification.
    Safe to run multiple times without creating duplicates.
    """
    existing_defs = session.execute(
        select(TaskDefinition).where(TaskDefinition.space_id == space_id)
    ).scalars().all()
    by_title: dict[str, TaskDefinition] = {td.title: td for td in existing_defs}

    created_defs = 0
    created_rules = 0
    created_instances = 0
    now_utc = datetime.now(timezone.utc)

    for entry in HOUSEHOLD_TASK_CATALOG:
        title = entry["title"]
        if title in by_title:
            task_def = by_title[title]
        else:
            est_min = entry["estimated_minutes"]
            diff = entry["difficulty_weight"]
            task_def = TaskDefinition(
                id=uuid.uuid4(),
                space_id=space_id,
                title=title,
                category=entry["category"],
                estimated_minutes=est_min,
                difficulty_weight=diff,
                base_points=calculate_base_points(est_min, diff),
                knowledge_status="VERIFIED",
                knowledge_content=entry["knowledge_content"],
                default_assignment_mode=entry.get("default_assignment_mode", "BOUNTY_POOL"),
            )
            session.add(task_def)
            session.flush()
            by_title[title] = task_def
            created_defs += 1

        # Idempotent RecurrenceRule
        rec_cfg = entry.get("recurrence")
        if rec_cfg:
            existing_rec = session.execute(
                select(RecurrenceRule).where(
                    RecurrenceRule.task_def_id == task_def.id,
                    RecurrenceRule.space_id == space_id,
                )
            ).scalar_one_or_none()
            if not existing_rec:
                session.add(
                    RecurrenceRule(
                        id=uuid.uuid4(),
                        space_id=space_id,
                        task_def_id=task_def.id,
                        mode=rec_cfg["mode"],
                        rrule_string=rec_cfg.get("rrule_string"),
                        interval_days=rec_cfg.get("interval_days"),
                        trigger_condition=rec_cfg.get("trigger_condition"),
                        grace_period_days=2,
                        is_active=True,
                    )
                )
                session.flush()

        # Optionally spawn one initial OPEN instance for non-TRIGGER recurring tasks if none exists
        if spawn_initial_instances and rec_cfg and rec_cfg["mode"] in ("FIXED", "FLOATING"):
            existing_inst = session.execute(
                select(TaskInstance.id).where(
                    TaskInstance.space_id == space_id,
                    TaskInstance.task_def_id == task_def.id,
                )
            ).scalars().first()
            if not existing_inst:
                session.add(
                    TaskInstance(
                        id=uuid.uuid4(),
                        space_id=space_id,
                        task_def_id=task_def.id,
                        assigned_profile_id=None,
                        status="OPEN",
                        available_at=now_utc,
                    )
                )
                created_instances += 1

    session.flush()

    # Idempotent TaskFollowUpRules
    existing_followups = session.execute(
        select(TaskFollowUpRule).where(TaskFollowUpRule.space_id == space_id)
    ).scalars().all()
    existing_edges = {(r.source_task_def_id, r.target_task_def_id) for r in existing_followups}

    for rule_cfg in HOUSEHOLD_FOLLOWUP_RULES:
        src_def = by_title.get(rule_cfg["source_title"])
        tgt_def = by_title.get(rule_cfg["target_title"])
        if not src_def or not tgt_def:
            continue
        edge = (src_def.id, tgt_def.id)
        if edge in existing_edges:
            continue
        validate_followup_dag(session, space_id, src_def.id, tgt_def.id)
        session.add(
            TaskFollowUpRule(
                id=uuid.uuid4(),
                space_id=space_id,
                source_task_def_id=src_def.id,
                target_task_def_id=tgt_def.id,
                trigger_status="DONE",
                delay_minutes=rule_cfg["delay_minutes"],
                due_window_minutes=rule_cfg["due_window_minutes"],
                assignment_mode=rule_cfg["assignment_mode"],
                is_optional=rule_cfg["is_optional"],
                sort_order=rule_cfg["sort_order"],
            )
        )
        existing_edges.add(edge)
        created_rules += 1

    session.flush()

    if actor_id is not None and (created_defs > 0 or created_rules > 0 or created_instances > 0):
        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="TASK_CATALOG_SEEDED",
            payload={
                "created_definitions": created_defs,
                "created_follow_up_rules": created_rules,
                "created_initial_instances": created_instances,
            },
        )

    return {
        "created_definitions": created_defs,
        "created_follow_up_rules": created_rules,
        "created_initial_instances": created_instances,
        "total_catalog_definitions": len(HOUSEHOLD_TASK_CATALOG),
    }
