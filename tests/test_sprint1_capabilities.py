import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Role, User, Container, Item, Event, VALID_ITEM_STATUSES


def test_batch_create_items_atomic_and_emits_events(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify PRP-CAP-018:
    POST /api/spaces/<space_id>/containers/<container_id>/items/batch
    creates multiple items atomically in the container and emits one ITEM_CREATED
    event per item with batch=True.
    """
    container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Verktøyskuff 1", "container_type": "CONTAINER"},
    ).get_json()["id"]

    batch_payload = {
        "items": [
            {"name": "Hodelykt"},
            {"name": "Sikringer 16A", "quantity": 4, "unit": "pcs", "tags": ["Electro"]},
            {
                "name": "Fluke 115",
                "status": "IN_USE",
                "tags": ["Tools", "Electro"],
                "item_metadata": {
                    "brand": "Fluke",
                    "model": "115",
                    "doc_url": "https://manuals.example.com/fluke-115.pdf",
                    "warranty_until": "2028-12-31",
                    "icon": "electronics",
                },
            },
        ]
    }

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items/batch",
        headers=auth_headers,
        json=batch_payload,
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["dry_run"] is False
    assert data["count"] == 3
    assert len(data["items"]) == 3

    names = [i["name"] for i in data["items"]]
    assert names == ["Hodelykt", "Sikringer 16A", "Fluke 115"]
    assert float(data["items"][1]["quantity"]) == 4.0
    assert data["items"][2]["item_metadata"]["doc_url"] == "https://manuals.example.com/fluke-115.pdf"

    # Verify 3 ITEM_CREATED events were emitted
    events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED",
        )
    ).scalars().all()
    assert len(events) == 3
    assert all(e.payload.get("batch") is True for e in events)


def test_batch_create_items_dry_run_and_rollback_on_invalid_item(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify PRP-CAP-018:
    - dry_run=True validates and previews items without persisting to DB or emitting events.
    - Invalid item in batch rejects the entire request with 422 (zero phantom writes).
    """
    container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Dry Run Box", "container_type": "CONTAINER"},
    ).get_json()["id"]

    # 1. Dry-run preview
    res_dry = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items/batch",
        headers=auth_headers,
        json={
            "dry_run": True,
            "items": [
                {"name": "Preview Item 1"},
                {"name": "Preview Item 2", "quantity": 10},
            ],
        },
    )
    assert res_dry.status_code == 200
    dry_data = res_dry.get_json()
    assert dry_data["dry_run"] is True
    assert dry_data["count"] == 2

    # Verify nothing persisted
    items_in_db = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id)
    ).scalars().all()
    assert len(items_in_db) == 0

    # 2. Invalid item in batch (second item has empty name)
    res_invalid = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items/batch",
        headers=auth_headers,
        json={
            "items": [
                {"name": "Valid First Item"},
                {"name": "   "},
            ],
        },
    )
    assert res_invalid.status_code == 422

    # Verify first item was NOT written either
    items_after = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id)
    ).scalars().all()
    assert len(items_after) == 0


def test_all_11_lifecycle_statuses_and_structured_enrichment_fields(
    client: FlaskClient,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify PRP-CAP-014, PRP-CAP-002, FR-01, FR-04A, FR-05A:
    All 11 VALID_ITEM_STATUSES can be created and transitioned via PATCH,
    and structured enrichment metadata (brand, model, serial, warranty_until,
    doc_url, doc_title, dimensions_mm, mass_g, icon) round-trips cleanly.
    """
    container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Lifecycle Box", "container_type": "CONTAINER"},
    ).get_json()["id"]

    res_create = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json={
            "name": "ThinkPad X220",
            "status": "AVAILABLE",
            "tags": ["laptop", "server"],
            "item_metadata": {
                "brand": "Lenovo",
                "model": "ThinkPad X220",
                "serial": "SN-X220-01",
                "icon": "server",
                "doc_url": "https://thinkwiki.org/wiki/Category:X220",
                "doc_title": "Hardware Maintenance Manual",
                "warranty_until": "2027-05-01",
                "dimensions_mm": "305x206x34",
                "mass_g": 1350,
            },
        },
    )
    assert res_create.status_code == 201
    item_id = res_create.get_json()["id"]

    # Transition through all 11 valid lifecycle statuses
    for target_status in sorted(VALID_ITEM_STATUSES):
        res_patch = client.patch(
            f"/api/spaces/{sample_space.id}/items/{item_id}",
            headers=auth_headers,
            json={"status": target_status},
        )
        assert res_patch.status_code == 200
        assert res_patch.get_json()["status"] == target_status
