import uuid

from flask.testing import FlaskClient
from sqlalchemy.orm import Session

from app.models import Container, Item, Role, Space
from tests.helpers import create_test_member


def _create_space_context(db_session: Session, name: str = "Space B"):
    space = Space(id=uuid.uuid4(), name=name)
    role = Role(id=uuid.uuid4(), space_id=space.id, name="OWNER")
    db_session.add(space)
    db_session.flush()
    db_session.add(role)
    db_session.flush()
    user = create_test_member(
        db_session,
        space_id=space.id,
        role_id=role.id,
        subject_id=f"sub-{space.id.hex[:8]}",
        email=f"owner-{space.id.hex[:8]}@example.com",
    )
    db_session.commit()
    return space, user


def test_task_context_filtering_subtree_and_asset_links(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    """Verify container_id, include_subcontainers, and asset_id filters across definitions and instances."""
    sid = sample_space.id

    basement = Container(
        id=uuid.uuid4(),
        space_id=sid,
        name="Kjeller",
        container_type="LOCATION",
    )
    laundry = Container(
        id=uuid.uuid4(),
        space_id=sid,
        parent_id=basement.id,
        name="Vaskerom",
        container_type="LOCATION",
    )
    kitchen = Container(
        id=uuid.uuid4(),
        space_id=sid,
        name="Kjøkken",
        container_type="LOCATION",
    )
    db_session.add_all([basement, laundry, kitchen])
    db_session.flush()

    washer = Item(
        id=uuid.uuid4(),
        space_id=sid,
        container_id=laundry.id,
        name="Vaskemaskin",
        quantity=1,
        unit="pcs",
        status="AVAILABLE",
    )
    coffee_maker = Item(
        id=uuid.uuid4(),
        space_id=sid,
        container_id=kitchen.id,
        name="Kaffetrakter",
        quantity=1,
        unit="pcs",
        status="AVAILABLE",
    )
    db_session.add_all([washer, coffee_maker])
    db_session.commit()

    # 1. Task directly linked to Kjeller
    res_basement = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Feie kjellergulv",
            "container_id": str(basement.id),
            "create_immediate_instance": True,
        },
    )
    assert res_basement.status_code == 201
    t_basement_id = res_basement.get_json()["id"]

    # 2. Task directly linked to child Vaskerom
    res_laundry = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Vaske gulv på vaskerom",
            "container_id": str(laundry.id),
            "create_immediate_instance": True,
        },
    )
    assert res_laundry.status_code == 201
    t_laundry_id = res_laundry.get_json()["id"]

    # 3. Task linked ONLY via asset_id (Vaskemaskin inside Vaskerom, container_id omitted)
    res_washer = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Rense nålefelle på vaskemaskin",
            "asset_id": str(washer.id),
            "create_immediate_instance": True,
        },
    )
    assert res_washer.status_code == 201
    washer_def = res_washer.get_json()
    t_washer_id = washer_def["id"]
    # Verify container_path and asset_container_id fallback resolution
    assert washer_def["container_id"] is None
    assert washer_def["asset_container_id"] == str(laundry.id)
    assert washer_def["container_path"] == "Kjeller > Vaskerom"

    # 4. Unrelated task in Kjøkken
    res_kitchen = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Avkalke kaffetrakter",
            "container_id": str(kitchen.id),
            "asset_id": str(coffee_maker.id),
            "create_immediate_instance": True,
        },
    )
    assert res_kitchen.status_code == 201

    # Direct container_id=Kjeller (without subcontainers) -> only t_basement_id
    r_direct = client.get(
        f"/api/spaces/{sid}/tasks/definitions?container_id={basement.id}",
        headers=auth_headers,
    )
    assert r_direct.status_code == 200
    assert {d["id"] for d in r_direct.get_json()} == {t_basement_id}

    # Subtree container_id=Kjeller&include_subcontainers=true -> Kjeller + Vaskerom + Vaskemaskin
    r_sub_defs = client.get(
        f"/api/spaces/{sid}/tasks/definitions?container_id={basement.id}&include_subcontainers=true",
        headers=auth_headers,
    )
    assert r_sub_defs.status_code == 200
    assert {d["id"] for d in r_sub_defs.get_json()} == {t_basement_id, t_laundry_id, t_washer_id}

    # Same subtree filter on instances
    r_sub_inst = client.get(
        f"/api/spaces/{sid}/tasks/instances?view=ready_now&container_id={basement.id}&include_subcontainers=true",
        headers=auth_headers,
    )
    assert r_sub_inst.status_code == 200
    inst_data = r_sub_inst.get_json()
    assert {i["task_def_id"] for i in inst_data} == {t_basement_id, t_laundry_id, t_washer_id}
    washer_inst = next(i for i in inst_data if i["task_def_id"] == t_washer_id)
    assert washer_inst["asset_container_id"] == str(laundry.id)
    assert washer_inst["container_path"] == "Kjeller > Vaskerom"

    # Direct container_id=Vaskerom (without subcontainers) includes Vaskemaskin stored directly inside Vaskerom
    r_laundry_direct = client.get(
        f"/api/spaces/{sid}/tasks/definitions?container_id={laundry.id}",
        headers=auth_headers,
    )
    assert r_laundry_direct.status_code == 200
    assert {d["id"] for d in r_laundry_direct.get_json()} == {t_laundry_id, t_washer_id}

    # asset_id filter on definitions & instances
    r_asset_defs = client.get(
        f"/api/spaces/{sid}/tasks/definitions?asset_id={washer.id}",
        headers=auth_headers,
    )
    assert r_asset_defs.status_code == 200
    assert [d["id"] for d in r_asset_defs.get_json()] == [t_washer_id]

    r_asset_inst = client.get(
        f"/api/spaces/{sid}/tasks/instances?view=ready_now&asset_id={washer.id}",
        headers=auth_headers,
    )
    assert r_asset_inst.status_code == 200
    assert [i["task_def_id"] for i in r_asset_inst.get_json()] == [t_washer_id]


def test_task_context_filter_validation_and_space_isolation(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    """Invalid UUIDs return 400 and foreign space container/asset IDs never leak tasks."""
    sid = sample_space.id

    # Invalid UUID format -> 400
    assert (
        client.get(
            f"/api/spaces/{sid}/tasks/definitions?container_id=not-a-uuid",
            headers=auth_headers,
        ).status_code
        == 400
    )
    assert (
        client.get(
            f"/api/spaces/{sid}/tasks/instances?asset_id=not-a-uuid",
            headers=auth_headers,
        ).status_code
        == 400
    )

    # Create task in Space A
    c_a = Container(id=uuid.uuid4(), space_id=sid, name="Bod A", container_type="LOCATION")
    db_session.add(c_a)
    db_session.commit()
    res_a = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={"title": "Oppgave A", "container_id": str(c_a.id), "create_immediate_instance": True},
    )
    assert res_a.status_code == 201

    # Create container + item in Space B
    space_b, _ = _create_space_context(db_session, "Space B")
    c_b = Container(id=uuid.uuid4(), space_id=space_b.id, name="Bod B", container_type="LOCATION")
    db_session.add(c_b)
    db_session.flush()
    item_b = Item(
        id=uuid.uuid4(),
        space_id=space_b.id,
        container_id=c_b.id,
        name="Maskin B",
        quantity=1,
        unit="pcs",
        status="AVAILABLE",
    )
    db_session.add(item_b)
    db_session.commit()

    # Querying Space A with Space B's container_id or asset_id must return []
    res_cross_c = client.get(
        f"/api/spaces/{sid}/tasks/definitions?container_id={c_b.id}&include_subcontainers=true",
        headers=auth_headers,
    )
    assert res_cross_c.status_code == 200
    assert res_cross_c.get_json() == []

    res_cross_a = client.get(
        f"/api/spaces/{sid}/tasks/instances?asset_id={item_b.id}",
        headers=auth_headers,
    )
    assert res_cross_a.status_code == 200
    assert res_cross_a.get_json() == []


def test_low_stock_resource_enrichment_and_auto_deduction_transition(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict[str, str],
):
    """Verify is_low_stock / has_low_stock_resources across consumable, depleted, non-consumable, and completion flows."""
    sid = sample_space.id

    shelf = Container(id=uuid.uuid4(), space_id=sid, name="Vaskeskap", container_type="FURNITURE")
    db_session.add(shelf)
    db_session.flush()

    detergent = Item(
        id=uuid.uuid4(),
        space_id=sid,
        container_id=shelf.id,
        name="Color-vaskemiddel",
        quantity=1.0,
        unit="stk",
        status="AVAILABLE",
    )
    depleted_zero_req = Item(
        id=uuid.uuid4(),
        space_id=sid,
        container_id=shelf.id,
        name="Tom sprayflaske",
        quantity=0.0,
        unit="stk",
        status="CONSUMED",
    )
    reusable_tool = Item(
        id=uuid.uuid4(),
        space_id=sid,
        container_id=shelf.id,
        name="Mikrofiberklut (verktøy)",
        quantity=0.0,
        unit="stk",
        status="AVAILABLE",
    )
    db_session.add_all([detergent, depleted_zero_req, reusable_tool])
    db_session.commit()

    # Task 1: requires 1.0 consumable (currently 1.0 AVAILABLE -> NOT low stock), plus non-consumable at 0 (NOT low stock)
    res_t1 = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Vaske mørkt tøy",
            "container_id": str(shelf.id),
            "create_immediate_instance": True,
            "resource_requirements": [
                {"resource_id": str(detergent.id), "quantity_needed": 1.0, "is_consumable": True},
                {"resource_id": str(reusable_tool.id), "quantity_needed": 1.0, "is_consumable": False},
            ],
        },
    )
    assert res_t1.status_code == 201
    t1_def = res_t1.get_json()
    assert t1_def["has_low_stock_resources"] is False
    assert t1_def["low_stock_resource_count"] == 0
    req_det = next(r for r in t1_def["resource_requirements"] if r["resource_id"] == str(detergent.id))
    assert req_det["is_low_stock"] is False
    assert req_det["container_id"] == str(shelf.id)
    assert req_det["container_name"] == "Vaskeskap"

    # Task 2: consumable in CONSUMED status even with quantity_needed=0 -> IS low stock
    res_t2 = client.post(
        f"/api/spaces/{sid}/tasks/definitions",
        headers=auth_headers,
        json={
            "title": "Rengjøre benk",
            "resource_requirements": [
                {"resource_id": str(depleted_zero_req.id), "quantity_needed": 0.0, "is_consumable": True},
            ],
        },
    )
    assert res_t2.status_code == 201
    t2_def = res_t2.get_json()
    assert t2_def["has_low_stock_resources"] is True
    assert t2_def["low_stock_resource_count"] == 1
    assert t2_def["resource_requirements"][0]["is_low_stock"] is True

    # Complete Task 1's active instance -> auto-deducts Color-vaskemiddel from 1.0 to 0.0 (CONSUMED)
    inst_res = client.get(
        f"/api/spaces/{sid}/tasks/instances?view=ready_now&container_id={shelf.id}",
        headers=auth_headers,
    )
    assert inst_res.status_code == 200
    inst_id = inst_res.get_json()[0]["id"]

    complete_res = client.post(
        f"/api/spaces/{sid}/tasks/instances/{inst_id}/complete",
        headers=auth_headers,
        json={"actual_minutes": 10},
    )
    assert complete_res.status_code == 200

    # Re-fetch Task 1 definition -> should now report has_low_stock_resources=True (count=1, tool still False)
    refetched_def = client.get(
        f"/api/spaces/{sid}/tasks/definitions/{t1_def['id']}",
        headers=auth_headers,
    )
    assert refetched_def.status_code == 200
    def_json = refetched_def.get_json()
    assert def_json["has_low_stock_resources"] is True
    assert def_json["low_stock_resource_count"] == 1
    det_after = next(r for r in def_json["resource_requirements"] if r["resource_id"] == str(detergent.id))
    tool_after = next(r for r in def_json["resource_requirements"] if r["resource_id"] == str(reusable_tool.id))
    assert det_after["is_low_stock"] is True
    assert tool_after["is_low_stock"] is False
