import json
import uuid
from unittest.mock import patch, MagicMock
import pytest
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Container, Item, Event

MOCK_HA_CONFIG = {
    "location_name": "Retrogaming Smart Home",
    "version": "2026.10.1",
}

MOCK_HA_AREAS_DATA = [
    {
        "area_id": "living_room",
        "name": "Living Room",
        "devices": [
            {
                "device_id": "dev_hue_bridge",
                "name": "Philips Hue Bridge",
                "manufacturer": "Signify Netherlands B.V.",
                "model": "BSB002",
                "sw_version": "1.50.1950204030",
            },
            {
                "device_id": "dev_soundbar",
                "name": "Sonos Beam",
                "manufacturer": "Sonos",
                "model": "Beam Gen 2",
                "sw_version": "16.1",
            },
        ],
    },
    {
        "area_id": "home_lab",
        "name": "Home Lab & Server Room",
        "devices": [
            {
                "device_id": "dev_ups",
                "name": "CyberPower CP1500PFCLCD",
                "manufacturer": "CyberPower",
                "model": "CP1500",
                "sw_version": "1.0",
            }
        ],
    },
]


def test_ha_importer_creates_containers_and_items(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test importing Home Assistant Areas as Location Containers and Devices as Items.
    Verifies container/item creation, metadata mapping, and event emission.
    """
    def mock_requests_post(url, **kwargs):
        res = MagicMock()
        if "/api/template" in url:
            res.ok = True
            res.status_code = 200
            res.text = json.dumps(MOCK_HA_AREAS_DATA)
            return res
        res.status_code = 404
        return res

    def mock_requests_get(url, **kwargs):
        res = MagicMock()
        if "/api/config" in url:
            res.ok = True
            res.status_code = 200
            res.json.return_value = MOCK_HA_CONFIG
            return res
        res.status_code = 404
        return res

    with patch("requests.get", side_effect=mock_requests_get), \
         patch("requests.post", side_effect=mock_requests_post):

        response = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={
                "ha_url": "http://ha.local:8123",
                "ha_token": "fake_long_lived_access_token",
            },
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "success"
        assert data["ha_location"] == "Retrogaming Smart Home"
        assert data["containers_created"] == 2
        assert data["items_created"] == 3

    # Verify Containers in DB
    containers = db_session.execute(
        select(Container).where(Container.space_id == sample_space.id).order_by(Container.name)
    ).scalars().all()
    assert len(containers) == 2
    c_names = {c.name: c for c in containers}
    assert "Living Room" in c_names
    assert "Home Lab & Server Room" in c_names
    assert c_names["Living Room"].container_type == "LOCATION"
    assert c_names["Living Room"].code == "ha:living_room"

    # Verify Items in DB
    items = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id).order_by(Item.name)
    ).scalars().all()
    assert len(items) == 3
    items_by_name = {i.name: i for i in items}

    bridge = items_by_name["Philips Hue Bridge"]
    assert bridge.container_id == c_names["Living Room"].id
    assert bridge.item_metadata["ha_device_id"] == "dev_hue_bridge"
    assert bridge.item_metadata["manufacturer"] == "Signify Netherlands B.V."
    assert bridge.item_metadata["model"] == "BSB002"
    assert bridge.item_metadata["sw_version"] == "1.50.1950204030"
    assert "homeassistant" in bridge.tags

    ups = items_by_name["CyberPower CP1500PFCLCD"]
    assert ups.container_id == c_names["Home Lab & Server Room"].id
    assert ups.item_metadata["ha_device_id"] == "dev_ups"

    # Verify Events emitted
    container_events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "CONTAINER_CREATED"
        )
    ).scalars().all()
    assert len(container_events) == 2

    item_events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_CREATED"
        )
    ).scalars().all()
    assert len(item_events) == 3


def test_ha_importer_idempotency(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test running the import twice updates rather than duplicates containers and items.
    """
    def mock_requests_post(url, **kwargs):
        res = MagicMock()
        res.ok = True
        res.status_code = 200
        res.text = json.dumps(MOCK_HA_AREAS_DATA)
        return res

    def mock_requests_get(url, **kwargs):
        res = MagicMock()
        res.ok = True
        res.status_code = 200
        res.json.return_value = MOCK_HA_CONFIG
        return res

    with patch("requests.get", side_effect=mock_requests_get), \
         patch("requests.post", side_effect=mock_requests_post):

        # First import
        res1 = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res1.status_code == 200
        data1 = res1.get_json()
        assert data1["containers_created"] == 2
        assert data1["items_created"] == 3

        # Second import with identical data
        res2 = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res2.status_code == 200
        data2 = res2.get_json()
        assert data2["containers_created"] == 0
        assert data2["items_created"] == 0

    # Ensure counts remain 2 containers and 3 items
    containers = db_session.execute(
        select(Container).where(Container.space_id == sample_space.id)
    ).scalars().all()
    assert len(containers) == 2

    items = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id)
    ).scalars().all()
    assert len(items) == 3


def test_ha_importer_device_relocation(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    When a device moves to a new Area in Home Assistant, the importer should update
    its container_id and emit ITEM_MOVED.
    """
    initial_data = [
        {
            "area_id": "living_room",
            "name": "Living Room",
            "devices": [{"device_id": "dev_speaker", "name": "Smart Speaker", "manufacturer": "Amazon", "model": "Echo", "sw_version": "1.0"}],
        },
        {
            "area_id": "bedroom",
            "name": "Bedroom",
            "devices": [],
        },
    ]

    moved_data = [
        {
            "area_id": "living_room",
            "name": "Living Room",
            "devices": [],
        },
        {
            "area_id": "bedroom",
            "name": "Bedroom",
            "devices": [{"device_id": "dev_speaker", "name": "Smart Speaker", "manufacturer": "Amazon", "model": "Echo", "sw_version": "1.1"}],
        },
    ]

    def mock_get(url, **kwargs):
        res = MagicMock()
        res.ok = True
        res.json.return_value = MOCK_HA_CONFIG
        return res

    # 1. Initial import: Speaker in Living Room
    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=MagicMock(ok=True, text=json.dumps(initial_data))):
        client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )

    # 2. Second import: Speaker moved to Bedroom
    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=MagicMock(ok=True, text=json.dumps(moved_data))):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 200

    # Verify speaker is now in Bedroom container
    bedroom = db_session.execute(
        select(Container).where(Container.space_id == sample_space.id, Container.name == "Bedroom")
    ).scalar_one()

    speaker = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Smart Speaker")
    ).scalar_one()

    assert speaker.container_id == bedroom.id
    assert speaker.item_metadata["sw_version"] == "1.1"

    # Verify ITEM_MOVED event
    move_event = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "ITEM_MOVED"
        )
    ).scalar_one()

    assert move_event.payload["new_container_id"] == str(bedroom.id)


def test_ha_importer_space_isolation(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Verify imported entities are isolated strictly to the target space.
    """
    space_other = Space(id=uuid.uuid4(), name="Isolated Space")
    db_session.add(space_other)
    db_session.commit()

    with patch("requests.get", return_value=MagicMock(ok=True, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, text=json.dumps(MOCK_HA_AREAS_DATA))):

        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 200

    # Ensure other space has zero containers or items
    other_containers = db_session.execute(
        select(Container).where(Container.space_id == space_other.id)
    ).scalars().all()
    assert len(other_containers) == 0

    other_items = db_session.execute(
        select(Item).where(Item.space_id == space_other.id)
    ).scalars().all()
    assert len(other_items) == 0


def test_ha_importer_missing_credentials(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Returns 400 Bad Request when HA credentials are missing.
    """
    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
        headers=auth_headers,
        json={},
    )
    assert res.status_code == 400
    assert "Missing Home Assistant configuration" in res.get_json()["error"]


def test_ha_template_query_jinja_scoping_reproduction_and_fix():
    """
    Reproduces the Jinja loop scoping bug in HA_TEMPLATE_QUERY:
    The buggy implementation with `{% set dev_list = [] %}` inside the outer loop
    reassigned `dev_list` in inner loop scope, causing devices to be dropped ([]).
    The fixed query uses `namespace` for devices to retain the populated list across iterations.
    """
    import jinja2
    from app.services.ha_importer import HA_TEMPLATE_QUERY

    # 1. Buggy version: variable reassignment inside loop
    buggy_query = (
        "{% set result = namespace(areas=[]) %}"
        "{% for a in areas() %}"
        "  {% set dev_list = [] %}"
        "  {% for d in area_devices(a) %}"
        "    {% set dev_list = dev_list + [{"
        "      'device_id': d,"
        "      'name': device_attr(d, 'name_by_user') or device_attr(d, 'name') or d,"
        "      'manufacturer': device_attr(d, 'manufacturer') or 'Unknown',"
        "      'model': device_attr(d, 'model') or 'Unknown',"
        "      'sw_version': device_attr(d, 'sw_version') or 'Unknown'"
        "    }] %}"
        "  {% endfor %}"
        "  {% set result.areas = result.areas + [{"
        "    'area_id': a,"
        "    'name': area_name(a) or a,"
        "    'devices': dev_list"
        "  }] %}"
        "{% endfor %}"
        "{{ result.areas | tojson }}"
    )

    context = {
        "areas": lambda: ["living_room", "office"],
        "area_devices": lambda a: ["dev_tv", "dev_speaker"] if a == "living_room" else ["dev_workstation"],
        "device_attr": lambda d, attr: f"{d}_{attr}",
        "area_name": lambda a: a.replace("_", " ").title(),
    }

    # Buggy query drops devices because dev_list is lost when inner loop ends
    buggy_rendered = json.loads(jinja2.Template(buggy_query).render(**context))
    assert len(buggy_rendered) == 2
    assert buggy_rendered[0]["devices"] == []  # Reproduced: devices dropped!
    assert buggy_rendered[1]["devices"] == []

    # Fixed HA_TEMPLATE_QUERY correctly retains devices across iterations
    fixed_rendered = json.loads(jinja2.Template(HA_TEMPLATE_QUERY).render(**context))
    assert len(fixed_rendered) == 2
    assert fixed_rendered[0]["area_id"] == "living_room"
    assert len(fixed_rendered[0]["devices"]) == 2
    assert fixed_rendered[0]["devices"][0]["device_id"] == "dev_tv"
    assert fixed_rendered[0]["devices"][1]["device_id"] == "dev_speaker"
    assert len(fixed_rendered[1]["devices"]) == 1
    assert fixed_rendered[1]["devices"][0]["device_id"] == "dev_workstation"


@pytest.mark.parametrize("unsafe_url,expected_err", [
    ("ftp://ha.local:8123", "Only 'http' and 'https' are supported"),
    ("file:///etc/passwd", "Only 'http' and 'https' are supported"),
    ("http://169.254.169.254/latest/meta-data", "link-local/metadata address"),
    ("http://metadata.google.internal/computeMetadata/v1/", "metadata endpoint"),
    ("http://user:secret@ha.local:8123", "Embedded credentials"),
    ("http://:8123", "must contain a valid hostname"),
    ("http://ha.local:70000", "Invalid port"),
])
def test_ha_importer_rejects_unsafe_endpoints(client: FlaskClient, sample_space: Space, auth_headers: dict, unsafe_url: str, expected_err: str):
    """
    Validate that SSRF vectors and unsafe endpoints are rejected with 400 Bad Request.
    """
    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
        headers=auth_headers,
        json={"ha_url": unsafe_url, "ha_token": "valid_token_123"},
    )
    assert res.status_code == 400
    assert expected_err in res.get_json()["error"]


def test_ha_importer_authentication_failure(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Test 401 Unauthorized and 403 Forbidden responses from Home Assistant.
    """
    # 1. 401 Unauthorized
    mock_res_401 = MagicMock()
    mock_res_401.status_code = 401
    mock_res_401.ok = False
    with patch("requests.get", return_value=mock_res_401):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "bad_token_secret"},
        )
        assert res.status_code == 502
        assert "Unauthorized" in res.get_json()["error"]
        assert "bad_token_secret" not in res.get_json()["error"]

    # 2. 403 Forbidden
    mock_res_403 = MagicMock()
    mock_res_403.status_code = 403
    mock_res_403.ok = False
    with patch("requests.get", return_value=mock_res_403):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "forbidden_token_secret"},
        )
        assert res.status_code == 502
        assert "Forbidden" in res.get_json()["error"]
        assert "forbidden_token_secret" not in res.get_json()["error"]


def test_ha_importer_timeout_handling(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Test that request timeouts are cleanly handled and never loop or leak credentials.
    """
    with patch("requests.get", side_effect=requests.Timeout("Connection timed out")):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "secret_token_123"},
        )
        assert res.status_code == 502
        assert "timed out" in res.get_json()["error"]
        assert "secret_token_123" not in res.get_json()["error"]


def test_ha_importer_rejects_malformed_and_incomplete_data(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Do not silently treat incomplete or malformed data as a successful full import.
    """
    def mock_get(url, **kwargs):
        res = MagicMock()
        res.ok = True
        res.status_code = 200
        res.json.return_value = MOCK_HA_CONFIG
        return res

    # 1. Non-JSON response (e.g. gateway HTML error)
    mock_bad_json = MagicMock()
    mock_bad_json.ok = True
    mock_bad_json.status_code = 200
    mock_bad_json.text = "<html>502 Bad Gateway</html>"

    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=mock_bad_json):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 502
        assert "Malformed" in res.get_json()["error"]

    # 2. Template error payload
    mock_tpl_err = MagicMock()
    mock_tpl_err.ok = True
    mock_tpl_err.status_code = 200
    mock_tpl_err.text = json.dumps({"message": "TemplateSyntaxError: unexpected end of template"})

    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=mock_tpl_err):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 502
        assert "template error" in res.get_json()["error"].lower() or "malformed" in res.get_json()["error"].lower()

    # 3. Area missing area_id (incomplete data)
    mock_missing_area_id = MagicMock()
    mock_missing_area_id.ok = True
    mock_missing_area_id.status_code = 200
    mock_missing_area_id.text = json.dumps([{"name": "No Area ID", "devices": []}])

    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=mock_missing_area_id):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 502
        assert "missing required 'area_id'" in res.get_json()["error"]

    # 4. Device missing device_id (incomplete data)
    mock_missing_dev_id = MagicMock()
    mock_missing_dev_id.ok = True
    mock_missing_dev_id.status_code = 200
    mock_missing_dev_id.text = json.dumps([{
        "area_id": "living_room",
        "name": "Living Room",
        "devices": [{"name": "Device Without ID"}],
    }])

    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=mock_missing_dev_id):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 502
        assert "missing required 'device_id'" in res.get_json()["error"]


def test_ha_importer_fallback_to_states_on_404(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test that when /api/template returns 404 (not supported on this HA instance),
    the importer successfully falls back to /api/states.
    """
    mock_tpl_404 = MagicMock()
    mock_tpl_404.ok = False
    mock_tpl_404.status_code = 404

    states_data = [
        {
            "entity_id": "light.living_room_lamp",
            "state": "on",
            "attributes": {
                "area_id": "living_room",
                "area_name": "Living Room",
                "device_id": "dev_lamp",
                "friendly_name": "Living Room Lamp",
                "manufacturer": "IKEA",
                "model": "TRADFRI bulb",
                "sw_version": "2.0.0",
            },
        },
        {
            "entity_id": "sensor.unassigned_temp",
            "state": "21.5",
            "attributes": {},  # no area -> skipped
        },
    ]

    def mock_get(url, **kwargs):
        res = MagicMock()
        res.ok = True
        res.status_code = 200
        if "/api/config" in url:
            res.json.return_value = MOCK_HA_CONFIG
        elif "/api/states" in url:
            res.json.return_value = states_data
        return res

    with patch("requests.get", side_effect=mock_get), \
         patch("requests.post", return_value=mock_tpl_404):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["containers_created"] == 1
        assert data["items_created"] == 1

    item = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Living Room Lamp")
    ).scalar_one()
    assert item.item_metadata["ha_device_id"] == "dev_lamp"
    assert item.item_metadata["manufacturer"] == "IKEA"


def test_ha_importer_preview_dry_run_mode(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test preview/dry-run mode: calculates proposed creates, updates, and moves
    without modifying the database or emitting events.
    """
    # 1. Preview using dry_run: true in payload
    with patch("requests.get", return_value=MagicMock(ok=True, status_code=200, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, status_code=200, text=json.dumps(MOCK_HA_AREAS_DATA))):

        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token", "dry_run": True},
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["dry_run"] is True
        assert data["preview"] is True
        assert data["status"] == "preview"
        assert data["containers_created"] == 2
        assert data["items_created"] == 3
        assert "proposed_changes" in data
        assert len(data["proposed_changes"]["containers_to_create"]) == 2
        assert len(data["proposed_changes"]["items_to_create"]) == 3

    # CRITICAL: Verify nothing was committed to DB
    containers = db_session.execute(select(Container).where(Container.space_id == sample_space.id)).scalars().all()
    assert len(containers) == 0

    items = db_session.execute(select(Item).where(Item.space_id == sample_space.id)).scalars().all()
    assert len(items) == 0

    events = db_session.execute(select(Event).where(Event.space_id == sample_space.id)).scalars().all()
    assert len(events) == 0

    # 2. Also verify the dedicated /preview endpoint behaves identically
    with patch("requests.get", return_value=MagicMock(ok=True, status_code=200, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, status_code=200, text=json.dumps(MOCK_HA_AREAS_DATA))):

        preview_res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert preview_res.status_code == 200
        assert preview_res.get_json()["dry_run"] is True


def test_ha_importer_preserves_manually_created_prp_data(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test that manually created containers and items in PRP are strictly preserved.
    """
    # 1. User manually creates a container with custom code and custom type
    manual_container = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Living Room",
        code="CUSTOM-LIV-99",
        container_type="ROOM",
        description="User-crafted room description",
    )
    db_session.add(manual_container)

    # 2. User manually creates an item without HA metadata
    manual_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=manual_container.id,
        name="Vintage Record Player",
        quantity=1.0,
        unit="pcs",
        status="AVAILABLE",
        tags=["audio", "vintage"],
        item_metadata={"serial": "REC-777", "owner": "Alice"},
    )
    db_session.add(manual_item)
    db_session.commit()

    # 3. Import from HA with area "Living Room" containing "Echo Dot"
    ha_data = [
        {
            "area_id": "living_room",
            "name": "Living Room",
            "devices": [{"device_id": "dev_echo", "name": "Echo Dot", "manufacturer": "Amazon", "model": "Dot 4", "sw_version": "1.0"}],
        }
    ]

    with patch("requests.get", return_value=MagicMock(ok=True, status_code=200, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, status_code=200, text=json.dumps(ha_data))):

        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 200

    # 4. Verify manual container properties are strictly preserved
    refreshed_c = db_session.execute(
        select(Container).where(Container.id == manual_container.id)
    ).scalar_one()
    assert refreshed_c.code == "CUSTOM-LIV-99"  # Not overwritten to ha:living_room
    assert refreshed_c.container_type == "ROOM"  # Not overwritten to LOCATION
    assert refreshed_c.description == "User-crafted room description"

    # 5. Verify manual item is completely untouched
    refreshed_i = db_session.execute(
        select(Item).where(Item.id == manual_item.id)
    ).scalar_one()
    assert refreshed_i.name == "Vintage Record Player"
    assert refreshed_i.tags == ["audio", "vintage"]
    assert refreshed_i.item_metadata == {"serial": "REC-777", "owner": "Alice"}

    # 6. Verify HA device was created in the existing container
    ha_item = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Echo Dot")
    ).scalar_one()
    assert ha_item.container_id == manual_container.id
    assert ha_item.item_metadata["ha_device_id"] == "dev_echo"


def test_ha_importer_preserves_user_customizations_on_device_updates(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test that existing imported devices preserve custom user modifications (tags, quantity, status, custom metadata)
    when Home Assistant sends updated hardware metadata.
    """
    # 1. Initial import
    with patch("requests.get", return_value=MagicMock(ok=True, status_code=200, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, status_code=200, text=json.dumps(MOCK_HA_AREAS_DATA))):
        client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )

    # 2. User modifies the imported device in PRP
    item = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Philips Hue Bridge")
    ).scalar_one()
    item.tags = ["homeassistant", "device", "critical-infrastructure"]
    item.status = "IN_USE"
    item.item_metadata = {
        **item.item_metadata,
        "warranty_until": "2029-01-01",
        "custom_label": "Rack-Slot-4",
    }
    db_session.commit()

    # 3. HA sends updated firmware version for this device
    updated_data = [
        {
            "area_id": "living_room",
            "name": "Living Room",
            "devices": [
                {
                    "device_id": "dev_hue_bridge",
                    "name": "Philips Hue Bridge",
                    "manufacturer": "Signify Netherlands B.V.",
                    "model": "BSB002",
                    "sw_version": "1.55.99999",  # updated firmware
                },
                {
                    "device_id": "dev_soundbar",
                    "name": "Sonos Beam",
                    "manufacturer": "Sonos",
                    "model": "Beam Gen 2",
                    "sw_version": "16.1",
                },
            ],
        },
        {
            "area_id": "home_lab",
            "name": "Home Lab & Server Room",
            "devices": [
                {
                    "device_id": "dev_ups",
                    "name": "CyberPower CP1500PFCLCD",
                    "manufacturer": "CyberPower",
                    "model": "CP1500",
                    "sw_version": "1.0",
                }
            ],
        },
    ]

    with patch("requests.get", return_value=MagicMock(ok=True, status_code=200, json=lambda: MOCK_HA_CONFIG)), \
         patch("requests.post", return_value=MagicMock(ok=True, status_code=200, text=json.dumps(updated_data))):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "token"},
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["items_created"] == 0
        assert data["items_updated"] == 1  # Only Hue Bridge had updates

    # 4. Check preserved fields
    refreshed_item = db_session.execute(
        select(Item).where(Item.space_id == sample_space.id, Item.name == "Philips Hue Bridge")
    ).scalar_one()
    assert "critical-infrastructure" in refreshed_item.tags
    assert refreshed_item.status == "IN_USE"
    assert refreshed_item.item_metadata["warranty_until"] == "2029-01-01"
    assert refreshed_item.item_metadata["custom_label"] == "Rack-Slot-4"
    assert refreshed_item.item_metadata["sw_version"] == "1.55.99999"


def test_ha_importer_never_exposes_token(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Ensure the access token is never leaked in errors, logs, or responses.
    """
    secret_token = "SECRET_HA_TOKEN_999888"
    with patch("requests.get", side_effect=requests.RequestException(f"Failed to connect with token {secret_token}")):
        res = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": secret_token},
        )
        assert res.status_code == 502
        err_msg = res.get_json()["error"]
        assert secret_token not in err_msg
        assert "[REDACTED]" in err_msg


def test_ha_importer_parent_container_validation(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Ensure parent_container_id is strictly validated to belong to the target space.
    """
    other_space = Space(id=uuid.uuid4(), name="Other Space")
    foreign_container = Container(
        id=uuid.uuid4(),
        space_id=other_space.id,
        name="Foreign Container",
        container_type="LOCATION",
    )
    db_session.add_all([other_space, foreign_container])
    db_session.commit()

    res = client.post(
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
        headers=auth_headers,
        json={
            "ha_url": "http://ha.local:8123",
            "ha_token": "token",
            "parent_container_id": str(foreign_container.id),
        },
    )
    assert res.status_code == 400
    assert "not found in this space" in res.get_json()["error"]

