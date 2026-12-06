import os
import uuid
from io import BytesIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image
from sqlalchemy import create_engine, inspect, select

from app.models import Container, Event, Item, MediaAttachment, Recipe, RewardLedger, Role, Space, SpaceMembership
from tests.helpers import create_test_member
from app.services.media_service import MAX_IMAGE_UPLOAD_BYTES


def _multipart_headers(auth_headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in auth_headers.items() if k.lower() != "content-type"}


def _make_jpeg_with_exif(width: int = 800, height: int = 500) -> bytes:
    img = Image.new("RGB", (width, height), color=(42, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "PRPTestCamera"
    exif[0x0110] = "EXIFStripTest"
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_png(width: int = 320, height: int = 240) -> bytes:
    img = Image.new("RGBA", (width, height), color=(180, 70, 50, 220))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_alembic_009_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_009_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    ini_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg = Config(ini_path)
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "009_media_attachments")
    eng = create_engine(db_url)
    insp = inspect(eng)
    assert "media_attachments" in set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("media_attachments")}
    assert {"space_id", "item_id", "container_id", "recipe_id", "storage_relpath", "thumb_relpath", "is_primary"}.issubset(cols)
    eng.dispose()

    command.downgrade(cfg, "008_recipes_meal_mvp")
    eng2 = create_engine(db_url)
    assert "media_attachments" not in set(inspect(eng2).get_table_names())
    eng2.dispose()

    command.upgrade(cfg, "head")
    eng3 = create_engine(db_url)
    assert "media_attachments" in set(inspect(eng3).get_table_names())
    eng3.dispose()


def test_media_upload_webp_thumbnail_and_exif_stripping(
    client, db_session, sample_space, sample_user, auth_headers, tmp_path, monkeypatch
):
    monkeypatch.setenv("PRP_UPLOADS_DIR", str(tmp_path / "uploads"))
    mp_headers = _multipart_headers(auth_headers)

    container = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Garasje",
        container_type="LOCATION",
    )
    db_session.add(container)
    db_session.flush()

    item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Drill DeWalt",
        domain="ASSET",
    )
    food_item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Helmelk",
        domain="FOOD",
        precision_level="UNCONFIRMED",
    )
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Pannekaker",
    )
    db_session.add_all([item, food_item, recipe])
    db_session.commit()

    jpeg_bytes = _make_jpeg_with_exif(2400, 1200)

    # 1. Upload JPEG with EXIF onto Item
    res_item = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(jpeg_bytes), "drill.jpg"), "item_id": str(item.id)},
        content_type="multipart/form-data",
    )
    assert res_item.status_code == 201, res_item.get_json()
    m_item = res_item.get_json()
    assert m_item["mime_type"] == "image/webp"
    assert m_item["is_primary"] is True
    assert m_item["width"] <= 1600
    assert m_item["height"] <= 1600

    # Verify EXIF stripped on content & thumbnail == 160x160 WEBP + security headers
    res_content = client.get(m_item["content_url"], headers=mp_headers)
    assert res_content.status_code == 200
    assert res_content.headers.get("X-Content-Type-Options") == "nosniff"
    assert res_content.headers.get("Content-Security-Policy") == "default-src 'none'"
    with Image.open(BytesIO(res_content.data)) as clean_main:
        assert clean_main.format == "WEBP"
        assert len(clean_main.getexif()) == 0

    res_thumb = client.get(m_item["thumbnail_url"], headers=mp_headers)
    assert res_thumb.status_code == 200
    with Image.open(BytesIO(res_thumb.data)) as thumb:
        assert thumb.format == "WEBP"
        assert thumb.size == (160, 160)
        assert len(thumb.getexif()) == 0

    # 2. Upload onto Container, Food Item, and Recipe
    res_cont = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "garage.png"), "container_id": str(container.id)},
        content_type="multipart/form-data",
    )
    assert res_cont.status_code == 201

    res_food = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "milk.png"), "item_id": str(food_item.id)},
        content_type="multipart/form-data",
    )
    assert res_food.status_code == 201

    res_rec = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "pancake.png"), "recipe_id": str(recipe.id)},
        content_type="multipart/form-data",
    )
    assert res_rec.status_code == 201

    # 3. Verify read endpoints enrich thumbnail_url and primary_media_id
    detail_res = client.get(
        f"/api/spaces/{sample_space.id}/containers/{container.id}", headers=auth_headers
    )
    assert detail_res.status_code == 200
    detail = detail_res.get_json()
    assert detail["thumbnail_url"] == res_cont.get_json()["thumbnail_url"]
    drill_row = next(it for it in detail["items"] if it["id"] == str(item.id))
    assert drill_row["primary_media_id"] == m_item["id"]
    assert drill_row["thumbnail_url"] == m_item["thumbnail_url"]

    search_res = client.get(
        f"/api/spaces/{sample_space.id}/items/search?q=Drill", headers=auth_headers
    )
    assert search_res.status_code == 200
    assert search_res.get_json()[0]["thumbnail_url"] == m_item["thumbnail_url"]

    food_res = client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=auth_headers)
    assert food_res.status_code == 200
    assert food_res.get_json()["items"][0]["thumbnail_url"] == res_food.get_json()["thumbnail_url"]

    recipes_res = client.get(f"/api/spaces/{sample_space.id}/recipes", headers=auth_headers)
    assert recipes_res.status_code == 200
    assert recipes_res.get_json()[0]["thumbnail_url"] == res_rec.get_json()["thumbnail_url"]

    # 4. Verify MEDIA_UPLOADED event recorded
    events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id, Event.event_type == "MEDIA_UPLOADED")
    ).scalars().all()
    assert len(events) == 4


def test_media_primary_promotion_delete_isolation_and_rbac(
    client, db_session, sample_space, sample_user, auth_headers, tmp_path, monkeypatch
):
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setenv("PRP_UPLOADS_DIR", str(uploads_dir))
    mp_headers = _multipart_headers(auth_headers)

    container = Container(
        id=uuid.uuid4(), space_id=sample_space.id, name="Bod", container_type="LOCATION"
    )
    db_session.add(container)
    db_session.flush()
    item = Item(
        id=uuid.uuid4(), space_id=sample_space.id, container_id=container.id, name="Sag"
    )
    db_session.add(item)

    # Viewer user in sample_space
    viewer_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="VIEWER")
    # Second isolated Space B
    space_b = Space(id=uuid.uuid4(), name="Space B")
    role_b = Role(id=uuid.uuid4(), space_id=space_b.id, name="OWNER")
    db_session.add(space_b)
    db_session.flush()
    db_session.add_all([viewer_role, role_b])
    db_session.flush()
    viewer_user = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        subject_id="sub-viewer",
        email="viewer@example.com",
    )
    user_b = create_test_member(
        db_session,
        space_id=space_b.id,
        role_id=role_b.id,
        subject_id="sub-b",
        email="b@example.com",
    )
    db_session.commit()

    viewer_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(viewer_user.id),
        "X-Requested-With": "XMLHttpRequest",
    }
    user_b_headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": str(user_b.id),
        "X-Requested-With": "XMLHttpRequest",
    }

    # Upload two images onto item
    r1 = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "first.png"), "item_id": str(item.id)},
        content_type="multipart/form-data",
    )
    assert r1.status_code == 201
    m1 = r1.get_json()
    assert m1["is_primary"] is True

    r2 = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "second.png"), "item_id": str(item.id)},
        content_type="multipart/form-data",
    )
    assert r2.status_code == 201
    m2 = r2.get_json()
    assert m2["is_primary"] is False

    # Promote m2 -> primary
    p_res = client.patch(
        f"/api/spaces/{sample_space.id}/media/{m2['id']}/primary", headers=auth_headers
    )
    assert p_res.status_code == 200
    assert p_res.get_json()["is_primary"] is True

    # Delete m2 -> promotes m1 back to primary & emits MEDIA_DELETED
    del_res = client.delete(
        f"/api/spaces/{sample_space.id}/media/{m2['id']}", headers=auth_headers
    )
    assert del_res.status_code == 200

    list_res = client.get(
        f"/api/spaces/{sample_space.id}/media?item_id={item.id}", headers=auth_headers
    )
    assert list_res.status_code == 200
    remaining = list_res.get_json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == m1["id"]
    assert remaining[0]["is_primary"] is True

    del_events = db_session.execute(
        select(Event).where(Event.space_id == sample_space.id, Event.event_type == "MEDIA_DELETED")
    ).scalars().all()
    assert len(del_events) == 1

    # VIEWER RBAC: can GET content/thumbnail, rejected (403) on upload/patch/delete
    assert client.get(m1["thumbnail_url"], headers=viewer_headers).status_code == 200
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/media",
            headers=viewer_headers,
            data={"file": (BytesIO(_make_png()), "v.png"), "item_id": str(item.id)},
            content_type="multipart/form-data",
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/spaces/{sample_space.id}/media/{m1['id']}", headers=viewer_headers
        ).status_code
        == 403
    )

    # Cross-space isolation: Space B user cannot access Space A's media or upload onto Space A's item
    assert client.get(m1["thumbnail_url"], headers=user_b_headers).status_code in (403, 404)
    assert (
        client.post(
            f"/api/spaces/{space_b.id}/media",
            headers=user_b_headers,
            data={"file": (BytesIO(_make_png()), "x.png"), "item_id": str(item.id)},
            content_type="multipart/form-data",
        ).status_code
        == 404
    )

    # Validation: non-image rejected with 400
    bad_res = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(b"not-an-image-payload"), "evil.txt"), "item_id": str(item.id)},
        content_type="multipart/form-data",
    )
    assert bad_res.status_code == 400

    # Validation: >10 MB rejected with 413
    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (MAX_IMAGE_UPLOAD_BYTES + 128))
    big_res = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(oversized), "huge.png"), "item_id": str(item.id)},
        content_type="multipart/form-data",
    )
    assert big_res.status_code == 413


def test_data_quality_quests_progress_idempotent_claim_and_rewards(
    client, db_session, sample_space, sample_user, auth_headers
):
    # 1. Initial quests state has 4 tracks, 0 claimable
    res = client.get(f"/api/spaces/{sample_space.id}/quests", headers=auth_headers)
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["quests"]) == 4
    keys = {q["quest_key"]: q for q in data["quests"]}
    assert set(keys.keys()) == {"PHOTO_3", "FOOD_CONFIRM_3", "ASSET_ENRICH_5", "KCS_VERIFY_1"}
    assert data["claimable_count"] == 0

    # 2. Premature claim returns 400
    premature = client.post(
        f"/api/spaces/{sample_space.id}/quests/KCS_VERIFY_1/claim", headers=auth_headers
    )
    assert premature.status_code == 400

    # 3. Create 1 VERIFIED recipe -> KCS_VERIFY_1 becomes CLAIMABLE
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Verifisert oppskrift",
        knowledge_status="VERIFIED",
    )
    db_session.add(recipe)
    db_session.commit()

    res2 = client.get(f"/api/spaces/{sample_space.id}/quests", headers=auth_headers)
    assert res2.status_code == 200
    kcs_q = next(q for q in res2.get_json()["quests"] if q["quest_key"] == "KCS_VERIFY_1")
    assert kcs_q["status"] == "CLAIMABLE"
    assert res2.get_json()["claimable_count"] == 1

    # 4. Claim KCS_VERIFY_1 -> awards +10 points, emits DATA_QUALITY_QUEST_COMPLETED, advances to KCS_VERIFY_5
    claim_res = client.post(
        f"/api/spaces/{sample_space.id}/quests/KCS_VERIFY_1/claim", headers=auth_headers
    )
    assert claim_res.status_code == 200
    claim_body = claim_res.get_json()
    assert claim_body["points_awarded"] == 10
    assert claim_body["new_balance"] == 10
    next_kcs = next(q for q in claim_body["overview"]["quests"] if q["track"] == "KCS_VERIFY")
    assert next_kcs["quest_key"] == "KCS_VERIFY_5"
    assert next_kcs["status"] == "IN_PROGRESS"

    # Verify append-only RewardLedger & Event rows
    ledger = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id)
    ).scalars().all()
    assert sum(row.points_delta for row in ledger) == 10

    quest_events = db_session.execute(
        select(Event).where(
            Event.space_id == sample_space.id,
            Event.event_type == "DATA_QUALITY_QUEST_COMPLETED",
        )
    ).scalars().all()
    assert len(quest_events) == 1

    # 5. Repeat claim returns 409 Conflict (idempotency guard)
    repeat_res = client.post(
        f"/api/spaces/{sample_space.id}/quests/KCS_VERIFY_1/claim", headers=auth_headers
    )
    assert repeat_res.status_code == 409


def test_one_tap_stock_confirm_preserves_allergen_safety_invariant(
    client, db_session, sample_space, sample_user, auth_headers
):
    kitchen = Container(
        id=uuid.uuid4(), space_id=sample_space.id, name="Kjøleskap", container_type="FURNITURE"
    )
    db_session.add(kitchen)
    db_session.flush()
    food = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=kitchen.id,
        name="Fløte",
        domain="FOOD",
        precision_level="UNCONFIRMED",
        item_metadata={"ingredient_key": "fløte"},
    )
    db_session.add(food)
    db_session.commit()

    # Confirm precision via food endpoint (1-tap confirm behavior)
    post_res = client.post(
        f"/api/spaces/{sample_space.id}/food/items/{food.id}/precision",
        headers=auth_headers,
        json={"precision_level": "CONFIRMED"},
    )
    assert post_res.status_code == 200

    ov_res = client.get(f"/api/spaces/{sample_space.id}/food/overview", headers=auth_headers)
    assert ov_res.status_code == 200
    lot = next(l for l in ov_res.get_json()["items"] if l["id"] == str(food.id))
    assert lot["precision_level"] == "CONFIRMED"
    # Invariant 5: confirming stock presence MUST NOT mark unverified allergens as safe
    assert lot["allergen_state"] == "UNKNOWN"
