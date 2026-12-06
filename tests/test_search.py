import uuid
from sqlalchemy.orm import Session
from flask.testing import FlaskClient

from app.models import Space, Container, Item


def test_search_items_with_container_path(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Test search endpoint GET /api/spaces/<space_id>/items/search
    verifies:
      - Name matching
      - Container path enrichment: 'Garasje > Hylle A > Plastkasse #4'
      - Container name inclusion
    """
    # 1. Create hierarchy: Garasje -> Hylle A -> Plastkasse #4
    res_garasje = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Garasje", "container_type": "LOCATION"}
    )
    garasje_id = res_garasje.get_json()["id"]

    res_hylle = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Hylle A", "container_type": "FURNITURE", "parent_id": garasje_id}
    )
    hylle_id = res_hylle.get_json()["id"]

    res_kasse = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=auth_headers,
        json={"name": "Plastkasse #4", "container_type": "CONTAINER", "parent_id": hylle_id}
    )
    kasse_id = res_kasse.get_json()["id"]

    # 2. Add items to Plastkasse #4
    client.post(
        f"/api/spaces/{sample_space.id}/containers/{kasse_id}/items",
        headers=auth_headers,
        json={
            "name": "Skrutrekker PZ2",
            "quantity": 1,
            "unit": "pcs",
            "status": "AVAILABLE",
            "tags": ["verktoy", "handverktoy"],
            "item_metadata": {"merke": "Wera", "type": "PZ2"}
        }
    )
    client.post(
        f"/api/spaces/{sample_space.id}/containers/{kasse_id}/items",
        headers=auth_headers,
        json={
            "name": "Batteridrill DCD796",
            "quantity": 1,
            "unit": "pcs",
            "status": "IN_USE",
            "tags": ["elverktoy", "batteri"],
            "item_metadata": {"merke": "DeWalt", "volt": "18V"}
        }
    )

    # 3. Search by name query: ?q=Skrutrekker
    res_search = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Skrutrekker",
        headers=auth_headers
    )
    assert res_search.status_code == 200
    results = res_search.get_json()
    assert len(results) == 1
    item = results[0]
    assert item["name"] == "Skrutrekker PZ2"
    assert item["container_name"] == "Plastkasse #4"
    assert item["path"] == "Garasje > Hylle A > Plastkasse #4"

    # 4. Search by metadata query: ?q=Wera
    res_meta = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Wera",
        headers=auth_headers
    )
    assert res_meta.status_code == 200
    meta_results = res_meta.get_json()
    assert len(meta_results) == 1
    assert meta_results[0]["name"] == "Skrutrekker PZ2"

    # 5. Filter by tag: ?tag=batteri
    res_tag = client.get(
        f"/api/spaces/{sample_space.id}/items/search?tag=batteri",
        headers=auth_headers
    )
    assert res_tag.status_code == 200
    tag_results = res_tag.get_json()
    assert len(tag_results) == 1
    assert tag_results[0]["name"] == "Batteridrill DCD796"
    assert tag_results[0]["path"] == "Garasje > Hylle A > Plastkasse #4"

    # 6. Filter by status: ?status=IN_USE
    res_status = client.get(
        f"/api/spaces/{sample_space.id}/items/search?status=IN_USE",
        headers=auth_headers
    )
    assert res_status.status_code == 200
    status_results = res_status.get_json()
    assert len(status_results) == 1
    assert status_results[0]["name"] == "Batteridrill DCD796"


def test_search_items_space_isolation(client: FlaskClient, db_session: Session, sample_space: Space, auth_headers: dict):
    """
    Search endpoint must never return items from other spaces.
    """
    space_other = Space(id=uuid.uuid4(), name="Other Space")
    db_session.add(space_other)
    db_session.commit()

    # Create user in other space
    from app.models import Role
    from tests.helpers import create_test_member
    import os
    role_other = Role(id=uuid.uuid4(), space_id=space_other.id, name="OWNER")
    db_session.add(role_other)
    db_session.flush()
    user_other = create_test_member(
        db_session,
        space_id=space_other.id,
        role_id=role_other.id,
        subject_id="sub-other-search",
        email="other_search@example.com",
    )
    db_session.commit()

    headers_other = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(user_other.id),
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }

    # Container and item in other space
    res_c = client.post(
        f"/api/spaces/{space_other.id}/containers",
        headers=headers_other,
        json={"name": "Other Container", "container_type": "BOX"}
    )
    other_c_id = res_c.get_json()["id"]

    client.post(
        f"/api/spaces/{space_other.id}/containers/{other_c_id}/items",
        headers=headers_other,
        json={"name": "Secret Widget", "tags": ["confidential"]}
    )

    # Search in sample_space
    res = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Secret",
        headers=auth_headers
    )
    assert res.status_code == 200
    assert len(res.get_json()) == 0
