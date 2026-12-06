from flask.testing import FlaskClient
from app.models import Space, SpaceMembership


def test_activity_feed_root_container_and_item_scopes(
    client: FlaskClient,
    sample_space: Space,
    sample_user: SpaceMembership,
    auth_headers: dict[str, str],
):
    """
    Verify hierarchical activity feed filtering:
    1. Root level returns all space activity.
    2. Container level (container_id) returns activity for the container,
       any nested sub-containers, and any items inside them.
    3. Item level (item_id) returns activity for only that specific item.
    """
    space_id = str(sample_space.id)

    # Create two root containers: Garage and Kitchen
    res_garage = client.post(
        f"/api/spaces/{space_id}/containers",
        json={"name": "Garage", "container_type": "LOCATION"},
        headers=auth_headers,
    )
    assert res_garage.status_code == 201
    garage_id = res_garage.get_json()["id"]

    res_kitchen = client.post(
        f"/api/spaces/{space_id}/containers",
        json={"name": "Kitchen", "container_type": "LOCATION"},
        headers=auth_headers,
    )
    assert res_kitchen.status_code == 201
    kitchen_id = res_kitchen.get_json()["id"]

    # Create a nested sub-container inside Garage: Tool Chest
    res_chest = client.post(
        f"/api/spaces/{space_id}/containers",
        json={"name": "Tool Chest", "container_type": "FURNITURE", "parent_id": garage_id},
        headers=auth_headers,
    )
    assert res_chest.status_code == 201
    chest_id = res_chest.get_json()["id"]

    # Create an item inside Tool Chest: Cordless Drill
    res_drill = client.post(
        f"/api/spaces/{space_id}/containers/{chest_id}/items",
        json={"name": "Cordless Drill", "quantity": 1, "unit": "pcs"},
        headers=auth_headers,
    )
    assert res_drill.status_code == 201
    drill_id = res_drill.get_json()["id"]

    # Update the Cordless Drill
    res_drill_update = client.patch(
        f"/api/spaces/{space_id}/items/{drill_id}",
        json={"status": "IN_USE"},
        headers=auth_headers,
    )
    assert res_drill_update.status_code == 200

    # Create an item inside Kitchen: Blender
    res_blender = client.post(
        f"/api/spaces/{space_id}/containers/{kitchen_id}/items",
        json={"name": "Blender", "quantity": 1, "unit": "pcs"},
        headers=auth_headers,
    )
    assert res_blender.status_code == 201
    blender_id = res_blender.get_json()["id"]

    # 1. Root level: all 6 events should be returned
    res_root = client.get(
        f"/api/spaces/{space_id}/events?enrich=true",
        headers=auth_headers,
    )
    assert res_root.status_code == 200
    root_data = res_root.get_json()
    assert root_data["total"] == 6

    # 2. Container level for Garage: should include Garage creation, Tool Chest creation,
    # Cordless Drill creation, and Cordless Drill update (4 events), excluding Kitchen & Blender
    res_garage_events = client.get(
        f"/api/spaces/{space_id}/events?container_id={garage_id}&enrich=true",
        headers=auth_headers,
    )
    assert res_garage_events.status_code == 200
    garage_events_data = res_garage_events.get_json()
    assert garage_events_data["total"] == 4
    garage_event_types = [e["event_type"] for e in garage_events_data["events"]]
    assert "ITEM_UPDATED" in garage_event_types
    assert "ITEM_CREATED" in garage_event_types
    assert "CONTAINER_CREATED" in garage_event_types
    # Enriched ITEM_UPDATED payload should include the resolved item name and container name
    item_updated_ev = next(
        e for e in garage_events_data["events"] if e["event_type"] == "ITEM_UPDATED"
    )
    assert item_updated_ev["payload"]["name"] == "Cordless Drill"
    assert item_updated_ev["payload"]["container_name"] == "Tool Chest"

    # 3. Item level for Cordless Drill: should include only ITEM_CREATED and ITEM_UPDATED (2 events)
    res_drill_events = client.get(
        f"/api/spaces/{space_id}/events?item_id={drill_id}&enrich=true",
        headers=auth_headers,
    )
    assert res_drill_events.status_code == 200
    drill_events_data = res_drill_events.get_json()
    assert drill_events_data["total"] == 2
    assert all(e["payload"]["item_id"] == drill_id for e in drill_events_data["events"])

    # 4. Item level for Blender: should include only 1 event
    res_blender_events = client.get(
        f"/api/spaces/{space_id}/events?item_id={blender_id}",
        headers=auth_headers,
    )
    assert res_blender_events.status_code == 200
    assert res_blender_events.get_json()["total"] == 1
