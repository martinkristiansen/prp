from __future__ import annotations

import ast
from io import BytesIO
from pathlib import Path
import uuid

from PIL import Image
import pytest

from app.core.module_registry import set_space_module_enabled
from app.core.storage import (
    InMemoryStorage,
    LocalFilesystemStorage,
    StorageBackend,
    StorageObjectNotFoundError,
    StoragePathError,
    set_storage_backend,
)
from app.models.inventory import Container
from app.services.event_service import emit_event, is_redacted_payload_key, sanitize_payload
from app.services.media_service import _encode_clean_webp_variants


def _multipart_headers(auth_headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in auth_headers.items() if k.lower() != "content-type"}


def _make_jpeg_with_gps_and_orientation(width: int = 400, height: int = 200) -> bytes:
    """
    Creates a JPEG containing camera Make/Model, Artist, DateTimeOriginal, Orientation=6 (90 deg CW),
    and a GPS IFD (0x8825) so tests prove all EXIF/GPS metadata is stripped while orientation is applied.
    """
    img = Image.new("RGB", (width, height), color=(30, 140, 210))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMake"
    exif[0x0110] = "SecretCameraModel"
    exif[0x013B] = "Jane Doe Private Artist"
    exif[0x0132] = "2026:12:05 12:00:00"
    exif[0x0112] = 6  # Rotate 90 CW -> 400x200 becomes 200x400 after exif_transpose
    exif[0x8825] = {
        1: "N",
        2: (59.0, 54.0, 50.0),
        3: "E",
        4: (10.0, 45.0, 8.0),
    }
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


# ==============================================================================
# 1. StorageBackend & LocalFilesystemStorage / InMemoryStorage
# ==============================================================================

def test_local_filesystem_storage_crud_and_traversal_guards(tmp_path: Path):
    storage = LocalFilesystemStorage(root=tmp_path / "media_root")
    assert isinstance(storage, StorageBackend)

    key = "space-1/abc123.webp"
    assert storage.exists(key) is False
    with pytest.raises(StorageObjectNotFoundError):
        storage.get(key)

    storage.put(key, b"webp-binary-data", content_type="image/webp")
    assert storage.exists(key) is True
    assert storage.get(key) == b"webp-binary-data"

    # Atomic overwrite
    storage.put(key, b"updated-bytes", content_type="image/webp")
    assert storage.get(key) == b"updated-bytes"

    storage.delete(key)
    assert storage.exists(key) is False
    # Idempotent delete
    storage.delete(key)

    for bad_key in ("../escape.webp", "a/../../escape.webp", "/etc/passwd", "C:/secret.webp", "bad\\slash.webp", ""):
        with pytest.raises(StoragePathError):
            storage.put(bad_key, b"nope")
        with pytest.raises(StoragePathError):
            storage.get(bad_key)


def test_media_api_works_with_in_memory_storage_without_local_disk(
    client, db_session, sample_space, auth_headers, tmp_path, monkeypatch
):
    """Media upload, content/thumbnail serving, and delete operate cleanly via any StorageBackend."""
    unused_disk_dir = tmp_path / "must_stay_empty"
    monkeypatch.setenv("PRP_UPLOADS_DIR", str(unused_disk_dir))

    memory_backend = InMemoryStorage()
    set_storage_backend(memory_backend)
    try:
        container = Container(
            id=uuid.uuid4(),
            space_id=sample_space.id,
            name="Kjellerbod",
            container_type="LOCATION",
        )
        db_session.add(container)
        db_session.commit()

        jpeg_bytes = _make_jpeg_with_gps_and_orientation(400, 200)
        res_up = client.post(
            f"/api/spaces/{sample_space.id}/media",
            headers=_multipart_headers(auth_headers),
            data={"file": (BytesIO(jpeg_bytes), "gps_photo.jpg"), "container_id": str(container.id)},
            content_type="multipart/form-data",
        )
        assert res_up.status_code == 201, res_up.get_json()
        body = res_up.get_json()
        media_id = body["id"]

        # Verify nothing was written to local disk
        assert not unused_disk_dir.exists()

        main_key = f"{sample_space.id}/{media_id}.webp"
        thumb_key = f"{sample_space.id}/{media_id}_thumb.webp"
        assert memory_backend.exists(main_key)
        assert memory_backend.exists(thumb_key)
        assert memory_backend.content_type_for(main_key) == "image/webp"

        # Content & thumbnail endpoints stream bytes via StorageBackend
        res_content = client.get(body["content_url"], headers=_multipart_headers(auth_headers))
        assert res_content.status_code == 200
        assert res_content.headers.get("X-Content-Type-Options") == "nosniff"
        assert res_content.headers.get("Content-Security-Policy") == "default-src 'none'"
        assert res_content.data == memory_backend.get(main_key)

        res_thumb = client.get(body["thumbnail_url"], headers=_multipart_headers(auth_headers))
        assert res_thumb.status_code == 200
        assert res_thumb.data == memory_backend.get(thumb_key)

        # Delete removes objects from StorageBackend
        res_del = client.delete(f"/api/spaces/{sample_space.id}/media/{media_id}", headers=auth_headers)
        assert res_del.status_code == 200
        assert not memory_backend.exists(main_key)
        assert not memory_backend.exists(thumb_key)
    finally:
        set_storage_backend(None)


# ==============================================================================
# 2. EXIF / GPS / Orientation Stripping Verification
# ==============================================================================

def test_encode_clean_webp_strips_gps_exif_and_applies_orientation():
    raw_jpeg = _make_jpeg_with_gps_and_orientation(400, 200)
    # Sanity check: source JPEG actually carries EXIF + GPS tag 0x8825
    with Image.open(BytesIO(raw_jpeg)) as src:
        src_exif = src.getexif()
        assert 0x010F in src_exif
        assert 0x8825 in src_exif

    main_bytes, thumb_bytes, width, height = _encode_clean_webp_variants(raw_jpeg)

    # Orientation=6 rotates 400x200 into 200x400
    assert (width, height) == (200, 400)

    for variant_bytes in (main_bytes, thumb_bytes):
        for leaked_marker in (b"SecretCameraMake", b"SecretCameraModel", b"Jane Doe Private Artist"):
            assert leaked_marker not in variant_bytes
        with Image.open(BytesIO(variant_bytes)) as clean:
            assert clean.format == "WEBP"
            assert len(clean.getexif()) == 0
            assert "exif" not in clean.info
            assert "xmp" not in clean.info
            assert "icc_profile" not in clean.info


# ==============================================================================
# 3. Event Log PII Hygiene & Static Emitter Audit
# ==============================================================================

def test_event_payload_sanitization_redacts_pii_and_preserves_domain_fields(
    db_session, sample_space, sample_user
):
    raw_payload = {
        "item_id": str(uuid.uuid4()),
        "name": "Helmelk",
        "space_name": "Hjemme",
        "owner_subject_id": "sub-opaque-123",
        "email": "user@example.com",
        "actor_email": "actor@example.com",
        "member_email": "member@example.com",
        "full_name": "Ola Nordmann",
        "display_name": "Ola",
        "phone_number": "+47 90000000",
        "birth_date": "1990-01-01",
        "personal_allergies": ["peanuts"],
        "nested": {
            "api_key": "super-secret",
            "user_full_name": "Kari Nordmann",
            "store_name": "Rema 1000",
        },
        "items": [{"title": "Egg", "actor_name": "Ola"}],
    }

    cleaned = sanitize_payload(raw_payload)
    assert cleaned["name"] == "Helmelk"
    assert cleaned["space_name"] == "Hjemme"
    assert cleaned["owner_subject_id"] == "[REDACTED]"
    assert cleaned["nested"]["store_name"] == "Rema 1000"
    assert cleaned["items"][0]["title"] == "Egg"

    for pii_key in (
        "email",
        "actor_email",
        "member_email",
        "full_name",
        "display_name",
        "phone_number",
        "birth_date",
        "personal_allergies",
    ):
        assert cleaned[pii_key] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["user_full_name"] == "[REDACTED]"
    assert cleaned["items"][0]["actor_name"] == "[REDACTED]"

    ev = emit_event(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        event_type="PII_SANITIZATION_TEST",
        payload=raw_payload,
    )
    assert ev.payload["email"] == "[REDACTED]"
    assert ev.payload["full_name"] == "[REDACTED]"
    assert ev.payload["name"] == "Helmelk"


def _collect_dict_keys_recursive(node: ast.AST) -> list[tuple[int, str]]:
    """Recursively extracts literal string keys from nested ast.Dict / ast.List / ast.Tuple nodes."""
    found: list[tuple[int, str]] = []
    if isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                found.append((getattr(k, "lineno", 0), k.value))
            if v is not None:
                found.extend(_collect_dict_keys_recursive(v))
    elif isinstance(node, (ast.List, ast.Tuple)):
        for elt in node.elts:
            found.extend(_collect_dict_keys_recursive(elt))
    return found


def test_all_emit_event_calls_in_app_exclude_person_pii_keys():
    """
    Hardened static AST audit across app/ and scripts/:
    1. Forbids direct Event(...) ORM instantiation outside app/services/event_service.py.
    2. Inspects emit_event(...) calls (direct, aliased, and attribute calls) recursively
       for forbidden credential/PII keys in inline/nested payload dicts (keyword or 5th positional arg).

    Note: Static AST inspection and key-based sanitization are defense-in-depth guardrails,
    NOT comprehensive privacy protection (dynamic dicts and free-text values still require
    explicit allowlisted payload schemas).
    """
    repo_root = Path(__file__).resolve().parents[1]
    allowed_event_ctor = (repo_root / "app" / "services" / "event_service.py").resolve()
    violations: list[str] = []

    for scan_dir in (repo_root / "app", repo_root / "scripts"):
        if not scan_dir.exists():
            continue
        for py_file in sorted(scan_dir.rglob("*.py")):
            rel = py_file.relative_to(repo_root).as_posix()
            tree = ast.parse(py_file.read_text(encoding="utf-8"))

            # Track local aliases for emit_event and Event
            emit_aliases = {"emit_event"}
            event_aliases = {"Event"}
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        if alias.name == "emit_event":
                            emit_aliases.add(alias.asname or alias.name)
                        if alias.name == "Event":
                            event_aliases.add(alias.asname or alias.name)

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue

                # Rule 1: Forbid direct Event(...) construction outside event_service.py
                is_event_ctor = (
                    (isinstance(node.func, ast.Name) and node.func.id in event_aliases)
                    or (isinstance(node.func, ast.Attribute) and node.func.attr == "Event")
                )
                if is_event_ctor and py_file.resolve() != allowed_event_ctor:
                    violations.append(f"{rel}:{node.lineno} direct Event(...) construction bypasses emit_event()")

                # Rule 2: Inspect emit_event(...) payload dicts (direct, aliased, or attribute call)
                is_emit_call = (
                    (isinstance(node.func, ast.Name) and node.func.id in emit_aliases)
                    or (isinstance(node.func, ast.Attribute) and node.func.attr == "emit_event")
                )
                if is_emit_call:
                    payload_node = None
                    for kw in node.keywords:
                        if kw.arg == "payload":
                            payload_node = kw.value
                            break
                    if payload_node is None and len(node.args) >= 5:
                        payload_node = node.args[4]
                    if payload_node is not None:
                        for lineno, key_str in _collect_dict_keys_recursive(payload_node):
                            if is_redacted_payload_key(key_str):
                                violations.append(f"{rel}:{lineno or node.lineno} key='{key_str}'")

    assert violations == [], f"Privacy/audit AST violations found: {violations}"


# ==============================================================================
# 4. ADR-0001 Optional Integration Boundary (`ha_importer.py`)
# ==============================================================================

def test_ha_importer_is_isolated_to_integrations_blueprint_only():
    """ADR-0001 boundary: only app/api/integrations.py may import app.services.ha_importer."""
    app_root = Path(__file__).resolve().parents[1] / "app"
    importers: list[str] = []

    for py_file in sorted(app_root.rglob("*.py")):
        rel = py_file.relative_to(app_root).as_posix()
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and "ha_importer" in node.module:
                importers.append(rel)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if "ha_importer" in alias.name:
                        importers.append(rel)

    assert importers == ["api/integrations.py"]


def test_ha_integration_endpoints_respect_disabled_space_module(
    client, db_session, sample_space, sample_user, auth_headers
):
    set_space_module_enabled(
        session=db_session,
        space_id=sample_space.id,
        actor_id=sample_user.id,
        module_key="integrations",
        enabled=False,
    )
    db_session.commit()

    for path in (
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
        f"/api/spaces/{sample_space.id}/integrations/homeassistant/import",
    ):
        res = client.post(
            path,
            headers=auth_headers,
            json={"ha_url": "http://ha.local:8123", "ha_token": "dummy"},
        )
        assert res.status_code == 403
        body = res.get_json()
        assert body["code"] == "MODULE_DISABLED"
        assert body["module_key"] == "integrations"
