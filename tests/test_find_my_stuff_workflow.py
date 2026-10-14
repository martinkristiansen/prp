import uuid
from sqlalchemy.orm import Session
from flask.testing import FlaskClient
from app.models import Space


def test_full_find_my_stuff_journey(
    client: FlaskClient,
    db_session: Session,
    sample_space: Space,
    auth_headers: dict
):
    """
    End-to-end regression test for the Find My Stuff MVP journey:
    1. Create hierarchy: Garage > Shelf > Box
    2. Register item: Multimeter in Box
    3. Edit item properties (status, quantity, tags, metadata)
    4. Move container within hierarchy and prevent circular references
    5. Move item between containers
    6. Search for item and verify location path
    """
    space_id = str(sample_space.id)

    # 1. Create hierarchy: Garage -> Shelf -> Box
    # Create Root: Garage
    res_garage = client.post(
        f"/api/spaces/{space_id}/containers",
        headers=auth_headers,
        json={
            "name": "Garage",
            "container_type": "LOCATION",
            "description": "Main automotive and tool storage area",
            "parent_id": None,
        }
    )
    assert res_garage.status_code == 201, res_garage.text
    garage_id = res_garage.get_json()["id"]

    # Create Shelf inside Garage
    res_shelf = client.post(
        f"/api/spaces/{space_id}/containers",
        headers=auth_headers,
        json={
            "name": "Shelf",
            "container_type": "FURNITURE",
            "description": "Heavy duty steel shelving unit",
            "parent_id": garage_id,
        }
    )
    assert res_shelf.status_code == 201, res_shelf.text
    shelf_id = res_shelf.get_json()["id"]

    # Create Box inside Shelf
    res_box = client.post(
        f"/api/spaces/{space_id}/containers",
        headers=auth_headers,
        json={
            "name": "Box",
            "container_type": "CONTAINER",
            "description": "Plastic parts organizer bin #3",
            "parent_id": shelf_id,
        }
    )
    assert res_box.status_code == 201, res_box.text
    box_id = res_box.get_json()["id"]

    # Verify hierarchy in tree endpoint
    res_tree = client.get(
        f"/api/spaces/{space_id}/containers?tree=true",
        headers=auth_headers
    )
    assert res_tree.status_code == 200
    tree_data = res_tree.get_json()
    garage_node = next((n for n in tree_data if n["id"] == garage_id), None)
    assert garage_node is not None
    assert len(garage_node["children"]) == 1
    shelf_node = garage_node["children"][0]
    assert shelf_node["id"] == shelf_id
    assert len(shelf_node["children"]) == 1
    box_node = shelf_node["children"][0]
    assert box_node["id"] == box_id

    # 2. Register item: Multimeter inside Box
    res_item = client.post(
        f"/api/spaces/{space_id}/containers/{box_id}/items",
        headers=auth_headers,
        json={
            "name": "Multimeter",
            "quantity": 1,
            "unit": "pcs",
            "status": "AVAILABLE",
            "tags": ["tools", "electrical", "measurement"],
            "item_metadata": {"brand": "Fluke", "model": "115", "serial": "FLK-99201"},
        }
    )
    assert res_item.status_code == 201, res_item.text
    item_data = res_item.get_json()
    item_id = item_data["id"]
    assert item_data["name"] == "Multimeter"
    assert item_data["container_id"] == box_id
    assert float(item_data["quantity"]) == 1.0

    # 3. Edit item properties
    res_item_update = client.patch(
        f"/api/spaces/{space_id}/items/{item_id}",
        headers=auth_headers,
        json={
            "name": "Fluke True-RMS Multimeter",
            "quantity": 2,
            "status": "IN_USE",
            "tags": ["tools", "electrical", "measurement", "calibrated"],
            "item_metadata": {"brand": "Fluke", "model": "115", "calibration_date": "2026-10-01"},
        }
    )
    assert res_item_update.status_code == 200, res_item_update.text
    updated_item = res_item_update.get_json()
    assert updated_item["name"] == "Fluke True-RMS Multimeter"
    assert float(updated_item["quantity"]) == 2.0
    assert updated_item["status"] == "IN_USE"
    assert "calibrated" in updated_item["tags"]
    assert updated_item["item_metadata"]["calibration_date"] == "2026-10-01"

    # 4. Edit container properties
    res_box_update = client.patch(
        f"/api/spaces/{space_id}/containers/{box_id}",
        headers=auth_headers,
        json={
            "name": "Electronic Tools Box",
            "code": "BOX-ELEC-01",
            "description": "Insulated handheld electronic testing gear",
        }
    )
    assert res_box_update.status_code == 200
    assert res_box_update.get_json()["name"] == "Electronic Tools Box"
    assert res_box_update.get_json()["code"] == "BOX-ELEC-01"

    # 5. Prevent circular moves:
    # Attempt to move Garage into Shelf (its child) -> MUST FAIL (400)
    res_cycle = client.patch(
        f"/api/spaces/{space_id}/containers/{garage_id}",
        headers=auth_headers,
        json={"parent_id": shelf_id}
    )
    assert res_cycle.status_code == 400
    assert "Circular reference" in res_cycle.get_json()["error"]

    # Attempt to move Garage into Box (its grandchild) -> MUST FAIL (400)
    res_cycle_box = client.patch(
        f"/api/spaces/{space_id}/containers/{garage_id}",
        headers=auth_headers,
        json={"parent_id": box_id}
    )
    assert res_cycle_box.status_code == 400
    assert "Circular reference" in res_cycle_box.get_json()["error"]

    # Attempt to make a container its own parent -> MUST FAIL (400)
    res_self_parent = client.patch(
        f"/api/spaces/{space_id}/containers/{box_id}",
        headers=auth_headers,
        json={"parent_id": box_id}
    )
    assert res_self_parent.status_code == 400
    assert "cannot be its own parent" in res_self_parent.get_json()["error"]

    # 6. Move item: Move Multimeter from Box to Shelf
    res_move_item = client.patch(
        f"/api/spaces/{space_id}/items/{item_id}",
        headers=auth_headers,
        json={"container_id": shelf_id}
    )
    assert res_move_item.status_code == 200, res_move_item.text
    assert res_move_item.get_json()["container_id"] == shelf_id

    # Verify container details for old and new container
    res_box_detail = client.get(
        f"/api/spaces/{space_id}/containers/{box_id}",
        headers=auth_headers
    )
    assert len(res_box_detail.get_json()["items"]) == 0

    res_shelf_detail = client.get(
        f"/api/spaces/{space_id}/containers/{shelf_id}",
        headers=auth_headers
    )
    shelf_items = res_shelf_detail.get_json()["items"]
    assert len(shelf_items) == 1
    assert shelf_items[0]["id"] == item_id

    # 7. Global Search: Verify Multimeter path after move
    res_search = client.get(
        f"/api/spaces/{space_id}/items/search?q=Multimeter",
        headers=auth_headers
    )
    assert res_search.status_code == 200
    search_results = res_search.get_json()
    assert len(search_results) == 1
    found_item = search_results[0]
    assert found_item["id"] == item_id
    assert found_item["container_name"] == "Shelf"
    assert found_item["path"] == "Garage > Shelf"

    # 8. Move container within hierarchy: Move Box from Shelf to Garage directly
    res_move_box = client.patch(
        f"/api/spaces/{space_id}/containers/{box_id}",
        headers=auth_headers,
        json={"parent_id": garage_id}
    )
    assert res_move_box.status_code == 200
    assert res_move_box.get_json()["parent_id"] == garage_id

    # Verify updated tree hierarchy
    res_tree_after = client.get(
        f"/api/spaces/{space_id}/containers?tree=true",
        headers=auth_headers
    )
    assert res_tree_after.status_code == 200
    tree_after = res_tree_after.get_json()
    garage_after = next((n for n in tree_after if n["id"] == garage_id), None)
    assert garage_after is not None
    # Now Garage directly has both Shelf and Electronic Tools Box as children
    child_ids = {c["id"] for c in garage_after["children"]}
    assert shelf_id in child_ids
    assert box_id in child_ids
