import os
import uuid
import pytest
import app.database
from app import create_app
from app.database import bootstrap_production_database


def test_authentik_uid_header_resolves_proxy_actor(db_session, monkeypatch):
    """
    Verify that proxy authentication mode natively resolves X-Authentik-Uid
    when Remote-Subject is not explicitly renamed by the reverse proxy.
    """
    space_id = uuid.uuid4()
    authentik_uid = "ak-user-uid-8f92a1c4"
    proxy_secret = "super-secret-proxy-token-64chars"

    bootstrap_production_database(
        app.database.engine,
        admin_subject=authentik_uid,
        admin_email="owner@homelab.local",
        space_id=space_id,
        space_name="Proxmox Homelab",
    )

    monkeypatch.setenv("PRP_AUTH_MODE", "proxy")
    monkeypatch.setenv("PRP_PROXY_SECRET", proxy_secret)
    monkeypatch.setenv("PRP_ALLOWED_ORIGINS", "https://prp.yourdomain.tld")

    flask_app = create_app({"TESTING": True})
    client = flask_app.test_client()

    # 1. Authenticate using X-Authentik-Uid header + X-PRP-Proxy-Secret
    resp = client.get(
        f"/api/auth/me?space_id={space_id}",
        headers={
            "X-PRP-Proxy-Secret": proxy_secret,
            "X-Authentik-Uid": authentik_uid,
            "X-Authentik-Email": "owner@homelab.local",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["subject_id"] == authentik_uid
    assert data["role"] == "OWNER"

    # 2. Verify unknown X-Authentik-Uid fails closed with 401
    resp_unrecognized = client.get(
        f"/api/auth/me?space_id={space_id}",
        headers={
            "X-PRP-Proxy-Secret": proxy_secret,
            "X-Authentik-Uid": "unknown-authentik-uid",
            "X-Authentik-Email": "owner@homelab.local",
        },
    )
    assert resp_unrecognized.status_code == 401


def test_spa_static_serving_and_api_boundary(tmp_path, monkeypatch):
    """
    Verify that when compiled frontend/dist assets exist, Flask serves index.html,
    static assets, and SPA client routes while keeping /api/* strictly isolated.
    """
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)

    index_html = dist_dir / "index.html"
    index_html.write_text("<!doctype html><html><body>PRP Production SPA</body></html>", encoding="utf-8")

    js_bundle = assets_dir / "index-abc123.js"
    js_bundle.write_text("console.log('prp-bundle');", encoding="utf-8")

    monkeypatch.setenv("PRP_FRONTEND_DIST", str(dist_dir))

    app = create_app({"TESTING": True})
    client = app.test_client()

    # 1. Root serves index.html
    res_root = client.get("/")
    assert res_root.status_code == 200
    assert b"PRP Production SPA" in res_root.data

    # 2. Static asset serves exact file
    res_asset = client.get("/assets/index-abc123.js")
    assert res_asset.status_code == 200
    assert b"console.log('prp-bundle');" in res_asset.data

    # 3. Unknown non-API path falls back to index.html for SPA client routing
    res_spa_route = client.get("/containers/workbench-alpha")
    assert res_spa_route.status_code == 200
    assert b"PRP Production SPA" in res_spa_route.data

    # 4. Unknown /api/* path returns 404 (never falls back to index.html)
    res_api_404 = client.get("/api/nonexistent-endpoint")
    assert res_api_404.status_code == 404
    assert b"PRP Production SPA" not in res_api_404.data


def test_production_deployment_files_present():
    """
    Verify that all required production container and reverse proxy templates exist.
    """
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    required_files = [
        "Dockerfile",
        "docker-compose.prod.yml",
        ".env.production.example",
        "deploy/Caddyfile.example",
        "scripts/entrypoint.prod.sh",
        "scripts/backup_db.sh",
        ".github/workflows/ci.yml",
        "docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md",
    ]
    for rel_path in required_files:
        full_path = os.path.join(project_root, rel_path)
        assert os.path.isfile(full_path), f"Missing required production deployment file: {rel_path}"
