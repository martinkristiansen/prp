import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Role, SpaceMembership, Container, Item, Event
from tests.helpers import create_test_member


def test_quick_capture_minimal_input_defaults_and_event(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify P1 ('Capture first. Enrich progressively. Ask only what matters.'):
    Registering an item with ONLY a name in a selected container succeeds,
    applies defaults (quantity=1, unit='pcs', status='AVAILABLE', tags=[], item_metadata={}),
    and emits an immutable ITEM_CREATED audit event.
    """
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Boks 3", "code": "BOKS-03", "container_type": "CONTAINER"},
    )
    assert res_c.status_code == 201
    container_id = res_c.get_json()["id"]

    # Minimal payload: name only
    res_item = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json={"name": "  Vinkelsliper  "},
    )
    assert res_item.status_code == 201
    data = res_item.get_json()

    assert data["name"] == "Vinkelsliper"
    assert float(data["quantity"]) == 1.0
    assert data["unit"] == "pcs"
    assert data["status"] == "AVAILABLE"
    assert data["tags"] == []
    assert data["item_metadata"] == {}
    assert data["container_id"] == container_id
    assert data["space_id"] == str(sample_space.id)

    # Verify exactly one ITEM_CREATED event was emitted
    events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED",
        )
    ).scalars().all()
    assert len(events) == 1
    assert events[0].payload["item_id"] == data["id"]
    assert events[0].payload["container_id"] == container_id
    assert events[0].payload["name"] == "Vinkelsliper"


def test_quick_capture_consecutive_items_in_nested_hierarchy(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify SC-01 ('Bod -> Hylle A -> Boks 3'):
    Registering multiple consecutive items into the same selected container
    persists all items in that container, emits one ITEM_CREATED event per item,
    and resolves the full breadcrumb path in global search.
    """
    # Create hierarchy: Bod -> Hylle A -> Boks 3
    bod_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Bod", "container_type": "LOCATION"},
    ).get_json()["id"]

    hylle_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Hylle A", "container_type": "FURNITURE", "parent_id": bod_id},
    ).get_json()["id"]

    boks_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Boks 3", "code": "BOKS-03", "container_type": "CONTAINER", "parent_id": hylle_id},
    ).get_json()["id"]

    item_names = [
        "Hodelykt",
        "Skjøteledning 10m",
        "Sikringer 16A",
        "Loddetinn",
        "Kabelstrips",
    ]

    created_ids = []
    for item_name in item_names:
        res = client.post(
            f"/api/spaces/{sample_space.id}/containers/{boks_id}/items",
            headers=auth_headers,
            json={"name": item_name},
        )
        assert res.status_code == 201
        created_ids.append(res.get_json()["id"])

    # Verify container detail contains all 5 items
    res_detail = client.get(
        f"/api/spaces/{sample_space.id}/containers/{boks_id}",
        headers=auth_headers,
    )
    assert res_detail.status_code == 200
    stored_items = res_detail.get_json()["items"]
    assert len(stored_items) == 5
    assert {i["name"] for i in stored_items} == set(item_names)

    # Verify global search resolves full path 'Bod > Hylle A > Boks 3'
    res_search = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Skjøteledning",
        headers=auth_headers,
    )
    assert res_search.status_code == 200
    search_results = res_search.get_json()
    assert len(search_results) == 1
    assert search_results[0]["name"] == "Skjøteledning 10m"
    assert search_results[0]["container_id"] == boks_id
    assert search_results[0]["container_name"] == "Boks 3"
    assert search_results[0]["path"] == "Bod > Hylle A > Boks 3"

    # Verify 5 ITEM_CREATED events were emitted
    events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED",
        )
    ).scalars().all()
    assert len(events) == 5


def test_quick_capture_retaining_advanced_properties_and_progressive_enrichment(
    client: FlaskClient,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify that optional advanced properties (quantity, unit, status, tags, item_metadata)
    are preserved during creation and across consecutive items, and that a minimally
    captured item can be progressively enriched later via PATCH.
    """
    container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Verktøykasse", "container_type": "CONTAINER"},
    ).get_json()["id"]

    # 1. Create consecutive items retaining shared advanced properties
    shared_advanced = {
        "quantity": 4,
        "unit": "m",
        "status": "RESERVED",
        "tags": ["Electro", "Cable"],
        "item_metadata": {"gauge": "2.5mm2", "color": "black"},
    }

    res_1 = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json={"name": "PN-ledning Svart", **shared_advanced},
    )
    assert res_1.status_code == 201
    item_1 = res_1.get_json()
    assert float(item_1["quantity"]) == 4.0
    assert item_1["unit"] == "m"
    assert item_1["status"] == "RESERVED"
    assert item_1["tags"] == ["electro", "cable"]
    assert item_1["item_metadata"] == {"gauge": "2.5mm2", "color": "black"}

    res_2 = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json={"name": "PN-ledning Blå", **shared_advanced},
    )
    assert res_2.status_code == 201
    item_2 = res_2.get_json()
    assert float(item_2["quantity"]) == 4.0
    assert item_2["unit"] == "m"
    assert item_2["status"] == "RESERVED"
    assert item_2["tags"] == ["electro", "cable"]

    # 2. Minimal capture followed by progressive enrichment
    res_min = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json={"name": "Kabelsko"},
    )
    assert res_min.status_code == 201
    min_id = res_min.get_json()["id"]

    res_enrich = client.patch(
        f"/api/spaces/{sample_space.id}/items/{min_id}",
        headers=auth_headers,
        json={
            "quantity": 50,
            "unit": "pcs",
            "tags": ["electro", "crimp"],
            "item_metadata": {"size": "1.5-2.5mm2", "insulated": True},
        },
    )
    assert res_enrich.status_code == 200
    enriched = res_enrich.get_json()
    assert float(enriched["quantity"]) == 50.0
    assert enriched["tags"] == ["electro", "crimp"]
    assert enriched["item_metadata"]["insulated"] is True


def test_quick_capture_validation_errors_produce_no_phantom_writes(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify that invalid payloads fail with 422/400 and never create partial items
    or emit phantom ITEM_CREATED events.
    """
    container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Test Box", "container_type": "CONTAINER"},
    ).get_json()["id"]

    invalid_payloads = [
        {"name": ""},
        {"name": "   "},
        {"name": "Valid Name", "quantity": -5},
        {"name": "Valid Name", "status": "INVALID_STATUS"},
        {"name": "Valid Name", "item_metadata": "not-a-dict"},
    ]

    for bad_payload in invalid_payloads:
        res = client.post(
            f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
            headers=auth_headers,
            json=bad_payload,
        )
        assert res.status_code == 422

    # Verify zero items and zero ITEM_CREATED events were persisted
    items = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id)
    ).scalars().all()
    assert len(items) == 0

    item_events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED",
        )
    ).scalars().all()
    assert len(item_events) == 0


def test_quick_capture_enforces_space_and_rbac_boundaries(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict,
):
    """
    Verify that Quick Capture strictly enforces Space isolation and RBAC:
    - Cannot create items in a container belonging to another Space (404).
    - VIEWER role cannot create items (403).
    """
    # Create container in another Space
    other_space = Space(id=uuid.uuid4(), name="Other Space")
    db_session.add(other_space)
    db_session.flush()

    other_container = Container(
        id=uuid.uuid4(),
        space_id=other_space.id,
        name="Other Container",
        container_type="CONTAINER",
    )
    db_session.add(other_container)

    # Create a VIEWER user in sample_space
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    db_session.add(viewer_role)
    db_session.flush()
    viewer_user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer-qc",
        email="viewer-qc@example.com",
    )
    db_session.commit()

    # 1. Attempt to create item in other_space's container via sample_space route -> 404
    res_cross = client.post(
        f"/api/spaces/{sample_space.id}/containers/{other_container.id}/items",
        headers=auth_headers,
        json={"name": "Cross Space Item"},
    )
    assert res_cross.status_code == 404

    # 2. Attempt to create item as VIEWER in sample_space -> 403
    own_container_id = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Own Box", "container_type": "CONTAINER"},
    ).get_json()["id"]

    viewer_headers = {
        **auth_headers,
        "Remote-User": str(viewer_user.id),
    }
    res_viewer = client.post(
        f"/api/spaces/{sample_space.id}/containers/{own_container_id}/items",
        headers=viewer_headers,
        json={"name": "Unauthorized Item"},
    )
    assert res_viewer.status_code == 403
