"""
WP-05 Stabilization Regression Tests — Integration & Security Hardening.
Covers: RISK-002 (P0 HA credential exfiltration & CGNAT SSRF), BUG-013 (destructive payload validation),
DISC-006 (module enforcement), DISC-008 (security headers & JSON error handlers), DISC-009 (PATCH null 400s).
"""
from __future__ import annotations

import io
import os
import uuid
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
import urllib3.connectionpool
from PIL import Image
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.module_registry import set_space_module_enabled
from app.models.food import MealPlanEntry, Recipe
from app.models.identity import MemberProfile, Role, Space, SpaceMembership, UserAccount
from app.models.inventory import Container, Item
from app.models.procurement import ProcurementItem
from app.models.tasks import TaskDefinition
from app.services.ha_importer import (
    HomeAssistantImportError,
    HomeAssistantValidationError,
    _read_bounded_response_text,
    get_safe_ha_session,
    validate_ha_destination_ip,
    validate_ha_url,
)


def _headers(subject: str) -> dict[str, str]:
    return {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": subject,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


# ==============================================================================
# RISK-002 (P0) — Home Assistant credential isolation & SSRF hardening
# ==============================================================================


def test_risk002_ha_env_fallback_removed_prevents_credential_exfiltration(
    client: FlaskClient, sample_space: Space, auth_headers
):
    with patch.dict(
        os.environ,
        {
            "HA_URL": "http://ha.local:8123",
            "HA_TOKEN": "SUPER_SECRET_SERVER_HA_TOKEN",
            "HOMEASSISTANT_URL": "http://ha.local:8123",
            "HOMEASSISTANT_TOKEN": "SUPER_SECRET_SERVER_HA_TOKEN",
        },
    ):
        # Supplying attacker ha_url without ha_token MUST return 400 and NEVER use env HA_TOKEN
        r1 = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
            headers=auth_headers,
            json={"ha_url": "https://attacker.example.com"},
        )
        assert r1.status_code == 400
        assert "HA_TOKEN" not in r1.get_json()["error"]

        # Omitting both MUST return 400 (no cross-Space global HA access)
        r2 = client.post(
            f"/api/spaces/{sample_space.id}/integrations/homeassistant/preview",
            headers=auth_headers,
            json={},
        )
        assert r2.status_code == 400


def test_risk002_ssrf_blocks_cgnat_flask_env_prod_proxy_trust_global_mutation_and_oversized_response():
    import ipaddress

    # 1. CGNAT (100.64.0.0/10, e.g. Tailscale / cloud metadata 100.100.100.200) blocked even with PRP_ALLOW_PRIVATE_HA=1
    with patch.dict(os.environ, {"APP_ENV": "production", "TESTING": "false", "PRP_ALLOW_PRIVATE_HA": "1"}, clear=False):
        with pytest.raises(HomeAssistantValidationError, match="non-global"):
            validate_ha_destination_ip("100.64.0.1", ipaddress.ip_address("100.64.0.1"))
        with pytest.raises(HomeAssistantValidationError, match="non-global"):
            validate_ha_destination_ip("100.100.100.200", ipaddress.ip_address("100.100.100.200"))

    # 2. FLASK_ENV=production (without APP_ENV) enforces production private-IP block
    env_clean = {k: v for k, v in os.environ.items() if k not in ("APP_ENV", "PRP_ALLOW_PRIVATE_HA", "PRP_HA_TRUSTED_ENDPOINTS")}
    env_clean["FLASK_ENV"] = "production"
    env_clean["TESTING"] = "false"
    with patch.dict(os.environ, env_clean, clear=True):
        with pytest.raises(HomeAssistantValidationError, match="private"):
            validate_ha_destination_ip("192.168.1.50", ipaddress.ip_address("192.168.1.50"))

    # 3. Safe session disables trust_env and does NOT mutate global urllib3 pool ConnectionCls
    orig_http_cls = urllib3.connectionpool.HTTPConnectionPool.ConnectionCls
    orig_https_cls = urllib3.connectionpool.HTTPSConnectionPool.ConnectionCls
    sess = get_safe_ha_session()
    assert sess.trust_env is False
    assert urllib3.connectionpool.HTTPConnectionPool.ConnectionCls is orig_http_cls
    assert urllib3.connectionpool.HTTPSConnectionPool.ConnectionCls is orig_https_cls

    # 4. IPv6 literal normalization preserves brackets
    with patch.dict(os.environ, {"PRP_HA_TRUSTED_ENDPOINTS": "::1"}):
        assert validate_ha_url("http://[::1]:8123") == "http://[::1]:8123"

    # 5. Oversized response rejected cleanly
    big_res = MagicMock()
    big_res._content = b"x" * 2048
    with pytest.raises(HomeAssistantImportError, match="maximum allowed size"):
        _read_bounded_response_text(big_res, max_bytes=1024)


# ==============================================================================
# BUG-013 — Strict destructive payload validation
# ==============================================================================


@pytest.mark.parametrize(
    "raw_body",
    [
        '{"erase_linked_profiles": "false"}',
        '{"erase_linked_profiles": "true"}',
        '{"erase_linked_profiles": null}',
        '{"erase_linked_profiles": 0}',
        '{"erase_linked_profile": false}',
        "[]",
        "[1]",
        "false",
        "true",
        "null",
        '{"erase_linked_profiles": false',  # malformed JSON
    ],
)
def test_bug013_account_delete_rejects_unsafe_payloads_without_deleting(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers, raw_body: str
):
    # Create a non-owner member whose account would be deleted if validation failed open
    mem_role = db_session.execute(select(Role).where(Role.space_id == sample_space.id, Role.name == "MEMBER")).scalar_one_or_none()
    if mem_role is None:
        mem_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
        db_session.add(mem_role)
        db_session.commit()

    sub = f"sub-bug013-{uuid.uuid4().hex[:8]}"
    created = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": sub, "role_name": "MEMBER", "display_name": "Fuzz Member"},
    ).get_json()

    res = client.delete(
        "/api/auth/account",
        headers=_headers(sub),
        data=raw_body,
        content_type="application/json",
    )
    assert res.status_code == 400, f"Expected 400 for body={raw_body!r}, got {res.status_code}: {res.get_json()}"

    # Account and profile MUST remain untouched
    db_session.expire_all()
    acct = db_session.get(UserAccount, uuid.UUID(created["user_account_id"]))
    prof = db_session.get(MemberProfile, uuid.UUID(created["linked_profile_id"]))
    assert acct.status == "ACTIVE"
    assert prof.status == "ACTIVE"


def test_bug013_membership_revoke_rejects_malformed_json_and_non_object(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    mem_role = db_session.execute(select(Role).where(Role.space_id == sample_space.id, Role.name == "MEMBER")).scalar_one_or_none()
    if mem_role is None:
        mem_role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
        db_session.add(mem_role)
        db_session.commit()

    created = client.post(
        f"/api/spaces/{sample_space.id}/memberships",
        headers=auth_headers,
        json={"subject_id": "sub-bug013-rev", "role_name": "MEMBER", "display_name": "Rev Target"},
    ).get_json()

    for bad_body in ('{"profile_outcome": "KEEP_PASSIVE"', "[]", "false", "null"):
        r = client.post(
            f"/api/spaces/{sample_space.id}/memberships/{created['id']}/revoke",
            headers=auth_headers,
            data=bad_body,
            content_type="application/json",
        )
        assert r.status_code == 400

    db_session.expire_all()
    assert db_session.get(SpaceMembership, uuid.UUID(created["id"])).status == "ACTIVE"


# ==============================================================================
# DISC-006 — Module enforcement on procurement/receive & media
# ==============================================================================


def test_disc006_module_enforcement_on_procurement_receive_and_media(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Shelf", container_type="CONTAINER")
    recipe = Recipe(id=uuid.uuid4(), space_id=sample_space.id, title="Bread", base_servings=2, created_by=sample_user.id)
    p_item = ProcurementItem(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        title="Bolts",
        domain="ASSET",
        quantity=Decimal("5.00"),
        unit="pcs",
        status="PURCHASED",
        preferred_container_id=c.id,
        created_by=sample_user.id,
    )
    db_session.add_all([c, recipe, p_item])
    db_session.commit()

    # Disable inventory -> receiving ASSET procurement item returns 403 MODULE_DISABLED
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "inventory", False)
    db_session.commit()
    r_rec = client.post(
        f"/api/spaces/{sample_space.id}/procurement/{p_item.id}/receive",
        headers=auth_headers,
        json={"container_id": str(c.id)},
    )
    assert r_rec.status_code == 403
    assert r_rec.get_json()["code"] == "MODULE_DISABLED"

    # Disable food -> uploading media for recipe_id returns 403 MODULE_DISABLED
    set_space_module_enabled(db_session, sample_space.id, sample_user.id, "food", False)
    db_session.commit()
    img_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color="green").save(img_buf, format="PNG")
    img_buf.seek(0)
    up_headers = {k: v for k, v in auth_headers.items() if k.lower() != "content-type"}
    r_med = client.post(
        f"/api/spaces/{sample_space.id}/media",
        headers=up_headers,
        data={"recipe_id": str(recipe.id), "file": (img_buf, "bread.png")},
        content_type="multipart/form-data",
    )
    assert r_med.status_code == 403
    assert r_med.get_json()["code"] == "MODULE_DISABLED"


# ==============================================================================
# DISC-008 & DISC-009 — Security headers, JSON 404, & PATCH null 400s
# ==============================================================================


def test_disc008_and_disc009_security_headers_json_errors_and_patch_null_guards(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership, auth_headers
):
    # DISC-008: Security headers & JSON 404 on unknown /api/* route
    r_404 = client.get("/api/does-not-exist", headers=auth_headers)
    assert r_404.status_code == 404
    assert r_404.is_json
    assert r_404.headers.get("X-Content-Type-Options") == "nosniff"
    assert r_404.headers.get("X-Frame-Options") == "DENY"
    assert r_404.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (r_404.headers.get("Permissions-Policy") or "")

    # DISC-009: Explicit null on PATCH returns 400/422 (never 500)
    c = Container(id=uuid.uuid4(), space_id=sample_space.id, name="Box", container_type="BOX")
    db_session.add(c)
    db_session.flush()
    item = Item(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        container_id=c.id,
        name="Hammer",
        domain="ASSET",
        quantity=Decimal("1.00"),
        unit="pcs",
        status="AVAILABLE",
    )
    recipe = Recipe(id=uuid.uuid4(), space_id=sample_space.id, title="Soup", base_servings=2, created_by=sample_user.id)
    td = TaskDefinition(id=uuid.uuid4(), space_id=sample_space.id, title="Sweep", base_points=10)
    db_session.add_all([item, recipe, td])
    db_session.flush()
    mp = MealPlanEntry(
        id=uuid.uuid4(),
        space_id=sample_space.id,
        recipe_id=recipe.id,
        planned_date=date.today(),
        meal_slot="DINNER",
        servings=2,
        status="PLANNED",
        created_by=sample_user.id,
    )
    db_session.add(mp)
    db_session.commit()

    assert client.patch(f"/api/spaces/{sample_space.id}/containers/{c.id}", headers=auth_headers, json={"name": None}).status_code in (400, 422)
    assert client.patch(f"/api/spaces/{sample_space.id}/items/{item.id}", headers=auth_headers, json={"quantity": None}).status_code in (400, 422)
    assert client.patch(f"/api/spaces/{sample_space.id}/recipes/{recipe.id}", headers=auth_headers, json={"title": None}).status_code in (400, 422)
    assert client.patch(f"/api/spaces/{sample_space.id}/tasks/definitions/{td.id}", headers=auth_headers, json={"title": None}).status_code in (400, 422)
    assert client.patch(f"/api/spaces/{sample_space.id}/meal-plan/{mp.id}", headers=auth_headers, json={"servings": None}).status_code in (400, 422)
