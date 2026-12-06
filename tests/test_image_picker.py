import os
import time
import uuid
from io import BytesIO

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image
from sqlalchemy import create_engine, inspect, select

from app.core.outbound_http import (
    RemotePayloadTooLargeError,
    UnsafeRemoteUrlError,
    fetch_public_bytes,
    validate_public_https_url,
)
from app.models import (
    Container,
    Event,
    Item,
    MediaAttachment,
    Recipe,
    RewardLedger,
    Role,
    Space,
    TaskDefinition,
)
from app.services import image_search_service
from app.services.image_search_service import (
    ImageSearchCandidate,
    issue_selection_token,
    verify_selection_token,
)
from tests.helpers import create_test_member


def _multipart_headers(auth_headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in auth_headers.items() if k.lower() != "content-type"}


def _make_jpeg_with_exif(width: int = 640, height: int = 480) -> bytes:
    img = Image.new("RGB", (width, height), color=(30, 140, 210))
    exif = Image.Exif()
    exif[0x010F] = "RemoteCameraMake"
    exif[0x0110] = "RemoteCameraModel"
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_png(width: int = 200, height: int = 200) -> bytes:
    img = Image.new("RGB", (width, height), color=(90, 180, 90))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_alembic_017_media_image_picker_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_017_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    ini_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg = Config(ini_path)
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "017_media_image_picker")
    eng = create_engine(db_url)
    insp = inspect(eng)
    cols = {c["name"] for c in insp.get_columns("media_attachments")}
    assert {
        "task_definition_id",
        "image_origin",
        "source_provider",
        "source_url",
        "source_author",
        "source_license",
        "source_license_url",
        "source_attribution",
    }.issubset(cols)
    eng.dispose()

    command.downgrade(cfg, "016_stabilization_integrity")
    eng2 = create_engine(db_url)
    cols_down = {c["name"] for c in inspect(eng2).get_columns("media_attachments")}
    assert "image_origin" not in cols_down
    assert "task_definition_id" not in cols_down
    eng2.dispose()

    command.upgrade(cfg, "head")
    eng3 = create_engine(db_url)
    cols_head = {c["name"] for c in inspect(eng3).get_columns("media_attachments")}
    assert "image_origin" in cols_head
    assert "task_definition_id" in cols_head
    eng3.dispose()


def test_image_search_config_disabled_and_provider_states(
    client, sample_space, auth_headers, monkeypatch
):
    monkeypatch.delenv("PRP_IMAGE_SEARCH_PROVIDER", raising=False)
    monkeypatch.delenv("PRP_BRAVE_SEARCH_API_KEY", raising=False)

    # 1. Disabled by default when unset
    r_cfg = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search/config", headers=auth_headers
    )
    assert r_cfg.status_code == 200
    assert r_cfg.get_json() == {"enabled": False, "provider": None, "missing_credentials": False}

    r_search = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search?q=hammer", headers=auth_headers
    )
    assert r_search.status_code == 503
    assert r_search.get_json()["error_code"] == "IMAGE_SEARCH_DISABLED"

    # 2. Brave selected without API key -> disabled + missing_credentials=True
    monkeypatch.setenv("PRP_IMAGE_SEARCH_PROVIDER", "brave")
    r_cfg2 = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search/config", headers=auth_headers
    )
    assert r_cfg2.status_code == 200
    assert r_cfg2.get_json() == {"enabled": False, "provider": "brave", "missing_credentials": True}

    # 3. Brave with key -> enabled=True and NEVER leaks API key
    secret_key = "BSA-super-secret-token-xyz"
    monkeypatch.setenv("PRP_BRAVE_SEARCH_API_KEY", secret_key)
    r_cfg3 = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search/config", headers=auth_headers
    )
    assert r_cfg3.status_code == 200
    assert r_cfg3.get_json() == {"enabled": True, "provider": "brave", "missing_credentials": False}
    assert secret_key not in r_cfg3.get_data(as_text=True)

    # 4. Wikimedia -> enabled with zero API key
    monkeypatch.setenv("PRP_IMAGE_SEARCH_PROVIDER", "wikimedia")
    monkeypatch.delenv("PRP_BRAVE_SEARCH_API_KEY", raising=False)
    r_cfg4 = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search/config", headers=auth_headers
    )
    assert r_cfg4.status_code == 200
    assert r_cfg4.get_json() == {
        "enabled": True,
        "provider": "wikimedia",
        "missing_credentials": False,
    }


def test_wikimedia_and_brave_provider_search_and_preview_proxy(
    client, sample_space, auth_headers, monkeypatch
):
    # Test Wikimedia Commons adapter parsing + HTML stripping
    monkeypatch.setenv("PRP_IMAGE_SEARCH_PROVIDER", "wikimedia")

    def fake_wiki_json(url, *, params=None, headers=None, **kwargs):
        assert "commons.wikimedia.org" in url
        assert "cordless drill" in params["gsrsearch"]
        return {
            "query": {
                "pages": {
                    "10": {
                        "index": 1,
                        "title": "File:Cordless_Drill_Example.jpg",
                        "imageinfo": [
                            {
                                "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Cordless_Drill.jpg",
                                "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Cordless_Drill.jpg/400px.jpg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Cordless_Drill_Example.jpg",
                                "mime": "image/jpeg",
                                "width": 1200,
                                "height": 900,
                                "extmetadata": {
                                    "Artist": {"value": '<a href="https://example.org">Jane Doe</a>'},
                                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                                },
                            }
                        ],
                    }
                }
            }
        }

    monkeypatch.setattr(image_search_service, "fetch_public_json", fake_wiki_json)

    res = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search?q=cordless+drill",
        headers=auth_headers,
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["provider"] == "wikimedia"
    assert len(body["results"]) == 1
    cand = body["results"][0]
    assert cand["author"] == "Jane Doe"
    assert cand["license"] == "CC BY-SA 4.0"
    assert cand["license_url"] == "https://creativecommons.org/licenses/by-sa/4.0"
    assert cand["preview_url"].startswith(
        f"/api/spaces/{sample_space.id}/media/image-search/preview?token="
    )

    # Preview proxy streams bytes with strict security headers
    png_bytes = _make_png()
    monkeypatch.setattr(
        image_search_service,
        "fetch_public_bytes",
        lambda url, **kw: (png_bytes, "image/png"),
    )
    prev_res = client.get(cand["preview_url"], headers=auth_headers)
    assert prev_res.status_code == 200
    assert prev_res.headers.get("X-Content-Type-Options") == "nosniff"
    assert prev_res.headers.get("Content-Security-Policy") == "default-src 'none'"
    assert prev_res.data == png_bytes

    # Empty query rejected with 400
    empty_res = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search?q=   ",
        headers=auth_headers,
    )
    assert empty_res.status_code == 400

    # Test Brave provider parsing + header credential passing
    monkeypatch.setenv("PRP_IMAGE_SEARCH_PROVIDER", "brave")
    monkeypatch.setenv("PRP_BRAVE_SEARCH_API_KEY", "brave-test-key-123")

    def fake_brave_json(url, *, params=None, headers=None, **kwargs):
        assert "api.search.brave.com" in url
        assert headers["X-Subscription-Token"] == "brave-test-key-123"
        assert params["safesearch"] == "strict"
        return {
            "results": [
                {
                    "title": "DeWalt Drill",
                    "url": "https://example.com/drill",
                    "source": "example.com",
                    "properties": {
                        "url": "https://cdn.example.com/drill.jpg",
                        "width": 800,
                        "height": 600,
                    },
                    "thumbnail": {"src": "https://imgs.search.brave.com/thumb/drill.jpg"},
                }
            ]
        }

    monkeypatch.setattr(image_search_service, "fetch_public_json", fake_brave_json)
    b_res = client.get(
        f"/api/spaces/{sample_space.id}/media/image-search?q=drill",
        headers=auth_headers,
    )
    assert b_res.status_code == 200
    b_body = b_res.get_json()
    assert b_body["provider"] == "brave"
    assert len(b_body["results"]) == 1
    assert b_body["results"][0]["author"] == "example.com"
    assert "brave-test-key-123" not in b_res.get_data(as_text=True)


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "",
        "http://example.com/image.jpg",
        "file:///etc/passwd",
        "https://user:pass@example.com/image.jpg",
        "https://localhost/secret.png",
        "https://127.0.0.1/secret.png",
        "https://10.0.0.1/internal.png",
        "https://192.168.1.50/lan.png",
        "https://169.254.169.254/latest/meta-data/",
        "https://100.64.0.1/tailscale.png",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://service.internal/image.png",
    ],
)
def test_outbound_http_blocks_unsafe_ssrf_urls(unsafe_url):
    with pytest.raises(UnsafeRemoteUrlError):
        validate_public_https_url(unsafe_url)


def test_outbound_http_blocks_bad_redirect_svg_and_oversized_payload(monkeypatch):
    # Mock DNS resolution to a public IP
    monkeypatch.setattr(
        "app.core.outbound_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )

    class FakeResponse:
        def __init__(self, status_code=200, headers=None, chunks=None):
            self.status_code = status_code
            self.headers = headers or {}
            self._chunks = chunks or []

        def iter_content(self, chunk_size=65536):
            for c in self._chunks:
                yield c

        def close(self):
            pass

    class FakeSession:
        trust_env = False

        def __init__(self, responses):
            self._responses = list(responses)

        def get(self, url, **kwargs):
            return self._responses.pop(0)

        def close(self):
            pass

    # 1. Redirect to private IP blocked
    monkeypatch.setattr(
        "app.core.outbound_http.build_safe_public_session",
        lambda: FakeSession([FakeResponse(302, {"Location": "https://127.0.0.1/evil.png"})]),
    )
    with pytest.raises(UnsafeRemoteUrlError):
        fetch_public_bytes("https://example.com/pic.png", max_bytes=1024, require_image_content_type=True)

    # 2. SVG content type blocked
    monkeypatch.setattr(
        "app.core.outbound_http.build_safe_public_session",
        lambda: FakeSession([FakeResponse(200, {"Content-Type": "image/svg+xml"}, [b"<svg/>"])]),
    )
    with pytest.raises(UnsafeRemoteUrlError):
        fetch_public_bytes("https://example.com/pic.svg", max_bytes=1024, require_image_content_type=True)

    # 3. Oversized stream rejected
    monkeypatch.setattr(
        "app.core.outbound_http.build_safe_public_session",
        lambda: FakeSession([FakeResponse(200, {"Content-Type": "image/png"}, [b"x" * 600, b"y" * 600])]),
    )
    with pytest.raises(RemotePayloadTooLargeError):
        fetch_public_bytes("https://example.com/big.png", max_bytes=1024, require_image_content_type=True)


def test_import_representative_image_points_quests_tasks_rbac_and_rename_preservation(
    client, db_session, sample_space, sample_user, auth_headers, tmp_path, monkeypatch
):
    monkeypatch.setenv("PRP_UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PRP_IMAGE_SEARCH_PROVIDER", "wikimedia")
    mp_headers = _multipart_headers(auth_headers)

    container = Container(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="Workshop",
        container_type="LOCATION",
    )
    db_session.add(container)
    db_session.flush()

    item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=container.id,
        name="Cordless Drill",
        domain="ASSET",
    )
    recipe = Recipe(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Tomato Soup",
    )
    task_def = TaskDefinition(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Clean Washing Machine Filter",
    )
    db_session.add_all([item, recipe, task_def])
    db_session.commit()

    # Create a signed candidate token for sample_space
    cand = ImageSearchCandidate(
        provider="wikimedia",
        title="Cordless Drill",
        thumbnail_url="https://upload.wikimedia.org/thumb/drill.jpg",
        image_url="https://upload.wikimedia.org/drill.jpg",
        width=640,
        height=480,
        source_url="https://commons.wikimedia.org/wiki/File:Drill.jpg",
        author="Jane Photographer",
        license="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0",
        attribution="Jane Photographer · CC BY-SA 4.0 · Wikimedia Commons",
    )
    token = issue_selection_token(sample_space.id, cand)
    jpeg_bytes = _make_jpeg_with_exif()
    monkeypatch.setattr(
        image_search_service,
        "fetch_public_bytes",
        lambda url, **kw: (jpeg_bytes, "image/jpeg"),
    )

    # 1. Import representative image onto Item -> +1 point, REPRESENTATIVE origin, EXIF stripped, provenance preserved
    imp_res = client.post(
        f"/api/spaces/{sample_space.id}/media/import",
        headers=auth_headers,
        json={"selection_token": token, "item_id": str(item.id)},
    )
    assert imp_res.status_code == 201, imp_res.get_json()
    imp_data = imp_res.get_json()
    assert imp_data["image_origin"] == "REPRESENTATIVE"
    assert imp_data["source_provider"] == "wikimedia"
    assert imp_data["source_author"] == "Jane Photographer"
    assert imp_data["source_license"] == "CC BY-SA 4.0"
    assert imp_data["source_license_url"] == "https://creativecommons.org/licenses/by-sa/4.0"
    assert imp_data["source_url"] == "https://commons.wikimedia.org/wiki/File:Drill.jpg"
    assert imp_data["mime_type"] == "image/webp"
    assert imp_data["points_awarded"] == 1

    # Verify EXIF stripped on imported WebP
    content_res = client.get(imp_data["content_url"], headers=mp_headers)
    assert content_res.status_code == 200
    with Image.open(BytesIO(content_res.data)) as saved_img:
        assert saved_img.format == "WEBP"
        assert len(saved_img.getexif()) == 0

    # Verify PII-free MEDIA_UPLOADED event (no raw query/title)
    ev = (
        db_session.execute(
            select(Event)
            .where(Event.space_id == sample_space.id, Event.event_type == "MEDIA_UPLOADED")
            .order_by(Event.timestamp.desc())
        )
        .scalars()
        .first()
    )
    assert ev is not None
    assert ev.payload["image_origin"] == "REPRESENTATIVE"
    assert ev.payload["source_provider"] == "wikimedia"
    assert "Cordless Drill" not in str(ev.payload)

    # 2. Upload own photo onto Container -> +3 points (more than representative!)
    up_res = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=mp_headers,
        data={"file": (BytesIO(_make_png()), "workshop.png"), "container_id": str(container.id)},
        content_type="multipart/form-data",
    )
    assert up_res.status_code == 201
    up_data = up_res.get_json()
    assert up_data["image_origin"] == "ACTUAL_PHOTO"
    assert up_data["points_awarded"] == 3

    # 3. Import representative image onto TaskDefinition -> +1 point, visible in Tasks API + quests count reaches 3!
    td_imp = client.post(
        f"/api/spaces/{sample_space.id}/media/import",
        headers=auth_headers,
        json={"selection_token": token, "task_definition_id": str(task_def.id)},
    )
    assert td_imp.status_code == 201
    td_media = td_imp.get_json()
    assert td_media["task_definition_id"] == str(task_def.id)
    assert td_media["points_awarded"] == 1

    # Verify total points in RewardLedger = 1 + 3 + 1 = 5
    ledgers = db_session.execute(
        select(RewardLedger).where(RewardLedger.space_id == sample_space.id)
    ).scalars().all()
    assert sum(r.points_delta for r in ledgers) == 5
    assert all(r.reason_code == "MEDIA_ADDED" for r in ledgers)

    # Verify PHOTO_3 quest is now CLAIMABLE (item + container + task_definition = 3)
    q_res = client.get(f"/api/spaces/{sample_space.id}/quests", headers=auth_headers)
    assert q_res.status_code == 200
    photo_q = next(q for q in q_res.get_json()["quests"] if q["track"] == "PHOTOS")
    assert photo_q["current_count"] == 3
    assert photo_q["status"] == "CLAIMABLE"

    # Verify TaskDefinition & TaskInstance include thumbnail_url & primary_media_origin
    td_list = client.get(f"/api/spaces/{sample_space.id}/tasks/definitions", headers=auth_headers)
    assert td_list.status_code == 200
    td_entry = next(d for d in td_list.get_json() if d["id"] == str(task_def.id))
    assert td_entry["primary_media_id"] == td_media["id"]
    assert td_entry["primary_media_origin"] == "REPRESENTATIVE"
    assert td_entry["thumbnail_url"] == td_media["thumbnail_url"]

    trig = client.post(
        f"/api/spaces/{sample_space.id}/tasks/definitions/{task_def.id}/trigger",
        headers=auth_headers,
        json={},
    )
    assert trig.status_code == 201
    assert trig.get_json()["primary_media_origin"] == "REPRESENTATIVE"

    # 4. Rename preservation: renaming Item, Container, and TaskDefinition keeps image associations intact
    assert (
        client.patch(
            f"/api/spaces/{sample_space.id}/items/{item.id}",
            headers=auth_headers,
            json={"name": "DeWalt 18V Drill Renamed"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/spaces/{sample_space.id}/containers/{container.id}",
            headers=auth_headers,
            json={"name": "Garage Workshop Renamed"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/spaces/{sample_space.id}/tasks/definitions/{task_def.id}",
            headers=auth_headers,
            json={"title": "Clean Filter Renamed"},
        ).status_code
        == 200
    )

    item_media_after = client.get(
        f"/api/spaces/{sample_space.id}/media?item_id={item.id}", headers=auth_headers
    ).get_json()
    assert len(item_media_after) == 1
    assert item_media_after[0]["id"] == imp_data["id"]
    assert item_media_after[0]["image_origin"] == "REPRESENTATIVE"
    assert item_media_after[0]["source_license"] == "CC BY-SA 4.0"

    td_media_after = client.get(
        f"/api/spaces/{sample_space.id}/media?task_definition_id={task_def.id}",
        headers=auth_headers,
    ).get_json()
    assert len(td_media_after) == 1
    assert td_media_after[0]["id"] == td_media["id"]

    # 5. Tampered / cross-space token rejected
    bad_tampered = client.post(
        f"/api/spaces/{sample_space.id}/media/import",
        headers=auth_headers,
        json={"selection_token": token + "tamper", "item_id": str(item.id)},
    )
    assert bad_tampered.status_code == 400

    space_b = Space(id=uuid.uuid4(), name="Other Space")
    db_session.add(space_b)
    db_session.flush()
    role_b = Role(
        id=uuid.uuid4(),
        space_id=space_b.id,
        name="OWNER",
    )
    viewer_role = Role(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        name="VIEWER",
    )
    db_session.add_all([role_b, viewer_role])
    db_session.flush()

    owner_b = create_test_member(
        db_session,
        space_id=space_b.id,
        role_id=role_b.id,
        email="owner-b@prp.local",
        subject_id="owner-b-sub",
    )
    viewer_member = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=viewer_role.id,
        email="viewer-img@prp.local",
        subject_id="viewer-img-sub",
    )
    container_b = Container(
        id=uuid.uuid4(), space_id=space_b.id, name="Other Box", container_type="CONTAINER"
    )
    db_session.add(container_b)
    db_session.commit()

    owner_b_headers = {
        **auth_headers,
        "Remote-User": str(owner_b.id),
    }
    viewer_headers = {
        **auth_headers,
        "Remote-User": str(viewer_member.id),
    }

    cross_space_res = client.post(
        f"/api/spaces/{space_b.id}/media/import",
        headers=owner_b_headers,
        json={"selection_token": token, "container_id": str(container_b.id)},
    )
    assert cross_space_res.status_code == 400

    # 6. VIEWER RBAC denied on search & import
    assert (
        client.get(
            f"/api/spaces/{sample_space.id}/media/image-search?q=drill", headers=viewer_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/spaces/{sample_space.id}/media/import",
            headers=viewer_headers,
            json={"selection_token": token, "item_id": str(item.id)},
        ).status_code
        == 403
    )

    # 7. Disabled tasks module blocks task_definition media import with 403 MODULE_DISABLED
    mod_res = client.patch(
        f"/api/spaces/{sample_space.id}/modules/tasks",
        headers=auth_headers,
        json={"enabled": False},
    )
    assert mod_res.status_code == 200
    disabled_td = client.post(
        f"/api/spaces/{sample_space.id}/media/import",
        headers=auth_headers,
        json={"selection_token": token, "task_definition_id": str(task_def.id)},
    )
    assert disabled_td.status_code == 403
    assert disabled_td.get_json().get("code") == "MODULE_DISABLED"
