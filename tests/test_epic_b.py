import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Container, Item, Event


def test_container_creation_and_event(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test creating a container emits CONTAINER_CREATED event into the events table.
    """
    payload = {
        "name": "Main Warehouse",
        "code": "WH-01",
        "container_type": "LOCATION",
        "description": "Primary storage facility"
    }

    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json=payload
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["name"] == "Main Warehouse"
    assert data["code"] == "WH-01"
    assert data["container_type"] == "LOCATION"
    container_id = data["id"]

    # Verify event was written to event log
    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED"
        )
    ).scalar_one()

    assert event.payload["container_id"] == container_id
    assert event.payload["name"] == "Main Warehouse"
    assert event.payload["code"] == "WH-01"
    assert event.payload["container_type"] == "LOCATION"


def test_nested_tree_fetching(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Test hierarchical container tree output when querying ?tree=true vs flat output.
    """
    # 1. Create hierarchy: Building 1 -> Floor 2 -> Cabinet A
    res_bld = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Building 1", "container_type": "LOCATION"}
    )
    bld_id = res_bld.get_json()["id"]

    res_flr = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Floor 2", "container_type": "LOCATION", "parent_id": bld_id}
    )
    flr_id = res_flr.get_json()["id"]

    res_cab = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Cabinet A", "container_type": "SHELF", "parent_id": flr_id}
    )
    cab_id = res_cab.get_json()["id"]

    # 2. Create another independent root container
    res_shed = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Tool Shed", "container_type": "LOCATION"}
    )
    shed_id = res_shed.get_json()["id"]

    # 3. Test flat list
    flat_res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers)
    assert flat_res.status_code == 200
    flat_data = flat_res.get_json()
    assert len(flat_data) == 4

    # 4. Test tree list (?tree=true)
    tree_res = client.get(f"/api/spaces/{sample_space.id}/containers?tree=true", headers=auth_headers)
    assert tree_res.status_code == 200
    tree_data = tree_res.get_json()

    # There should only be 2 root containers at top-level
    assert len(tree_data) == 2
    roots_by_id = {node["id"]: node for node in tree_data}
    assert bld_id in roots_by_id
    assert shed_id in roots_by_id

    # Verify Building 1 hierarchy
    bld_node = roots_by_id[bldld_id := bld_id]
    assert len(bld_node["children"]) == 1
    flr_node = bld_node["children"][0]
    assert flr_node["id"] == flr_id
    assert len(flr_node["children"]) == 1
    cab_node = flr_node["children"][0]
    assert cab_node["id"] == cab_id
    assert len(cab_node["children"]) == 0

    # Verify Tool Shed has no children
    assert len(roots_by_id[shed_id]["children"]) == 0


def test_container_details_with_children_and_items(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Test GET single container details bundles its child containers and stored items.
    """
    # Create parent container
    res_parent = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Box 100", "container_type": "BOX"}
    )
    parent_id = res_parent.get_json()["id"]

    # Create child container
    res_child = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Inner Tray", "container_type": "TRAY", "parent_id": parent_id}
    )
    child_id = res_child.get_json()["id"]

    # Add item directly into Box 100
    res_item = client.post(
        f"/api/spaces/{sample_space.id}/containers/{parent_id}/items",
        headers=auth_headers,
        json={"name": "Screwdriver Set", "quantity": 1, "unit": "set"}
    )
    item_id = res_item.get_json()["id"]

    # Fetch container details
    res_detail = client.get(f"/api/spaces/{sample_space.id}/containers/{parent_id}", headers=auth_headers)
    assert res_detail.status_code == 200
    detail = res_detail.get_json()

    assert detail["id"] == parent_id
    assert len(detail["children"]) == 1
    assert detail["children"][0]["id"] == child_id
    assert len(detail["items"]) == 1
    assert detail["items"][0]["id"] == item_id
    assert detail["items"][0]["name"] == "Screwdriver Set"


def test_item_placement_and_event(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test adding an item to a container emits ITEM_CREATED event.
    """
    # Create container
    res_c = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Electronics Bin", "container_type": "BIN"}
    )
    container_id = res_c.get_json()["id"]

    # Add item
    item_payload = {
        "name": "Raspberry Pi 4",
        "quantity": 2.5,
        "unit": "pcs",
        "status": "AVAILABLE",
        "tags": ["iot", "compute"],
        "item_metadata": {"ram": "8GB", "condition": "new"}
    }
    res_item = client.post(
        f"/api/spaces/{sample_space.id}/containers/{container_id}/items",
        headers=auth_headers,
        json=item_payload
    )
    assert res_item.status_code == 201
    item_data = res_item.get_json()
    item_id = item_data["id"]

    # Verify ITEM_CREATED event
    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED"
        )
    ).scalar_one()

    assert event.payload["item_id"] == item_id
    assert event.payload["container_id"] == container_id
    assert event.payload["name"] == "Raspberry Pi 4"
    assert event.payload["tags"] == ["iot", "compute"]
    assert event.payload["item_metadata"] == {"ram": "8GB", "condition": "new"}


def test_item_moving_and_event(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test moving an item from one container to another emits ITEM_MOVED event.
    """
    # Create two containers
    res_c1 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Source Bin", "container_type": "BIN"}
    )
    c1_id = res_c1.get_json()["id"]

    res_c2 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Destination Shelf", "container_type": "SHELF"}
    )
    c2_id = res_c2.get_json()["id"]

    # Place item in Source Bin
    res_item = client.post(
        f"/api/spaces/{sample_space.id}/containers/{c1_id}/items",
        headers=auth_headers,
        json={"name": "Soldering Iron", "quantity": 1}
    )
    item_id = res_item.get_json()["id"]

    # Move item to Destination Shelf
    res_move = client.patch(
        f"/api/spaces/{sample_space.id}/items/{item_id}",
        headers=auth_headers,
        json={"container_id": c2_id}
    )
    assert res_move.status_code == 200
    assert res_move.get_json()["container_id"] == c2_id

    # Verify ITEM_MOVED event
    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_MOVED"
        )
    ).scalar_one()

    assert event.payload["item_id"] == item_id
    assert event.payload["old_container_id"] == c1_id
    assert event.payload["new_container_id"] == c2_id

    # Verify container 2 details now contain the item
    detail_c2 = client.get(f"/api/spaces/{sample_space.id}/containers/{c2_id}", headers=auth_headers).get_json()
    assert any(i["id"] == item_id for i in detail_c2["items"])

    # Verify container 1 details no longer contain the item
    detail_c1 = client.get(f"/api/spaces/{sample_space.id}/containers/{c1_id}", headers=auth_headers).get_json()
    assert not any(i["id"] == item_id for i in detail_c1["items"])


def test_container_move_and_cycle_prevention(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test container move emits CONTAINER_MOVED and circular nesting is rejected.
    """
    # Create Box A and Box B
    res_a = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Box A", "container_type": "BOX"})
    box_a_id = res_a.get_json()["id"]

    res_b = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Box B", "container_type": "BOX", "parent_id": box_a_id})
    box_b_id = res_b.get_json()["id"]

    # Create Box C under Box B
    res_c = client.post(f"/api/spaces/{sample_space.id}/containers", headers=auth_headers, json={"name": "Box C", "container_type": "BOX", "parent_id": box_b_id})
    box_c_id = res_c.get_json()["id"]

    # 1. Attempt to set Box A's parent to itself -> 400
    res_self = client.patch(f"/api/spaces/{sample_space.id}/containers/{box_a_id}", headers=auth_headers, json={"parent_id": box_a_id})
    assert res_self.status_code == 400

    # 2. Attempt circular reference: move Box A inside Box C (descendant of A) -> 400
    res_cycle = client.patch(f"/api/spaces/{sample_space.id}/containers/{box_a_id}", headers=auth_headers, json={"parent_id": box_c_id})
    assert res_cycle.status_code == 400

    # 3. Valid move: move Box C to be root (parent_id = None)
    res_unparent = client.patch(f"/api/spaces/{sample_space.id}/containers/{box_c_id}", headers=auth_headers, json={"parent_id": None})
    assert res_unparent.status_code == 200
    assert res_unparent.get_json()["parent_id"] is None

    # Check CONTAINER_MOVED event
    event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_MOVED"
        )
    ).scalar_one()

    assert event.payload["container_id"] == box_c_id
    assert event.payload["old_parent_id"] == box_b_id
    assert event.payload["new_parent_id"] is None
