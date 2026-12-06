import os
import uuid
import pytest
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine, select
from flask.testing import FlaskClient
from sqlalchemy.orm import Session

from app.database_safety import validate_safe_test_url
from app.database import bootstrap_production_database, init_engine, transfer_space_ownership
from app import create_app
from app.models import Space, Role, SpaceMembership, UserAccount, Event
from tests.helpers import create_test_member
from app.services.ha_importer import (
    validate_ha_url,
    fetch_ha_config,
    HomeAssistantImportError,
    HomeAssistantValidationError,
    validate_ha_destination_ip,
    _safe_create_connection,
)


# ==============================================================================
# 1. Secret Hygiene & Git Isolation (Correction 1)
# ==============================================================================

def test_secret_hygiene_env_removed_and_gitignored():
    """
    Ensure .env is not present in distributable artifacts, and .gitignore
    strictly ignores .env and related sensitive files.
    """
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    env_file = os.path.join(project_root, ".env")
    gitignore_file = os.path.join(project_root, ".gitignore")

    # .env must be removed from distributable repository files
    assert not os.path.exists(env_file), ".env file must not exist in distributable artifacts"

    # .gitignore must exist and specify .env
    assert os.path.exists(gitignore_file), ".gitignore must exist"
    with open(gitignore_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert ".env" in content
    assert "!.env.example" in content


# ==============================================================================
# 2. Production Database Bootstrap (Correction 2)
# ==============================================================================

def test_production_bootstrap_refuses_email_only_ownership():
    """
    Production database bootstrap MUST fail closed if INITIAL_ADMIN_SUBJECT is missing,
    even if an email address is provided. Never grant ownership based on unverified email alone.
    """
    engine = create_engine("sqlite:///:memory:")

    # 1. Missing subject entirely
    with pytest.raises(RuntimeError, match="requires a verified, provider-issued subject identifier"):
        bootstrap_production_database(engine, admin_subject=None, admin_email=None)

    # 2. Email provided but subject empty/whitespace
    with pytest.raises(RuntimeError, match="never be granted based on an unverified email address alone"):
        bootstrap_production_database(engine, admin_subject="   ", admin_email="admin@unverified.org")


def test_production_bootstrap_idempotent_with_verified_subject():
    """
    Clean PostgreSQL-style bootstrap creates Space, standard roles, and verified OWNER,
    and running it again is completely idempotent without duplicating data.
    """
    engine = create_engine("sqlite:///:memory:")
    space_id = uuid.uuid4()
    admin_sub = "verified-oidc-sub-999"
    admin_email = "lead-engineer@enterprise.org"

    # First run: initial bootstrap
    res1 = bootstrap_production_database(
        engine,
        admin_subject=admin_sub,
        admin_email=admin_email,
        space_id=space_id,
        space_name="Production Alpha Workshop",
    )
    assert res1["status"] == "bootstrapped"
    assert res1["created_new_owner"] is True
    assert res1["owner_subject_id"] == admin_sub
    assert res1["owner_email"] == admin_email

    # Second run: idempotent re-run
    res2 = bootstrap_production_database(
        engine,
        admin_subject=admin_sub,
        admin_email=admin_email,
        space_id=space_id,
        space_name="Production Alpha Workshop",
    )
    assert res2["status"] == "bootstrapped"
    assert res2["created_new_owner"] is False  # Did not duplicate user
    assert res2["owner_user_id"] == res1["owner_user_id"]


def test_production_bootstrap_refuses_conflicting_owner_subject():
    """
    CRITICAL INVARIANT (Negative test):
    Prevent repeat bootstrap from creating a new OWNER when a Space already has an owner
    with a different subject identifier.
    """
    engine = create_engine("sqlite:///:memory:")
    space_id = uuid.uuid4()

    # 1. First bootstrap establishes owner Alice
    res1 = bootstrap_production_database(
        engine,
        admin_subject="alice-provider-sub-001",
        admin_email="alice@company.org",
        space_id=space_id,
        space_name="Primary Workshop",
    )
    assert res1["status"] == "bootstrapped"

    # 2. Repeat bootstrap with different subject (Bob) on the SAME space MUST fail closed
    with pytest.raises(RuntimeError, match="already has an OWNER with subject identifier 'alice-provider-sub-001'"):
        bootstrap_production_database(
            engine,
            admin_subject="bob-attacker-sub-002",
            admin_email="bob@attacker.org",
            space_id=space_id,
            space_name="Primary Workshop",
        )

    # 3. Verify in database that Bob was NOT created as a second owner
    with Session(engine) as session:
        owners = session.execute(
            select(SpaceMembership)
            .join(Role, (Role.id == SpaceMembership.role_id) & (Role.space_id == SpaceMembership.space_id))
            .where(
                SpaceMembership.space_id == space_id,
                Role.name == "OWNER",
                SpaceMembership.status == "ACTIVE",
            )
        ).scalars().all()
        assert len(owners) == 1
        assert owners[0].subject_id == "alice-provider-sub-001"


def test_audited_administrative_ownership_transfer():
    """
    Ownership changes must require an explicit, audited administrative process.
    Atomically reassigns roles and records an immutable SPACE_OWNERSHIP_TRANSFERRED event.
    """
    engine = create_engine("sqlite:///:memory:")
    space_id = uuid.uuid4()

    # Seed space with owner Alice
    bootstrap_production_database(
        engine,
        admin_subject="alice-owner-001",
        admin_email="alice@company.org",
        space_id=space_id,
        space_name="Production Vault",
    )

    # 1. Negative test: Mismatched current owner subject fails closed
    with pytest.raises(RuntimeError, match="Provided current owner subject 'wrong-subject' does not match"):
        transfer_space_ownership(
            engine,
            space_id=space_id,
            current_owner_subject="wrong-subject",
            new_owner_subject="bob-new-owner-002",
            reason="Unauthorized transfer attempt",
        )

    # 2. Negative test: Transferring to the same subject fails
    with pytest.raises(RuntimeError, match="New owner subject must be different"):
        transfer_space_ownership(
            engine,
            space_id=space_id,
            current_owner_subject="alice-owner-001",
            new_owner_subject="alice-owner-001",
        )

    # 3. Positive test: Valid administrative transfer
    transfer_res = transfer_space_ownership(
        engine,
        space_id=space_id,
        current_owner_subject="alice-owner-001",
        new_owner_subject="bob-new-owner-002",
        new_owner_email="bob@company.org",
        admin_actor_subject="admin-root",
        reason="Scheduled executive leadership rotation",
    )
    assert transfer_res["status"] == "transferred"
    assert transfer_res["previous_owner_subject"] == "alice-owner-001"
    assert transfer_res["new_owner_subject"] == "bob-new-owner-002"

    # 4. Verify in DB: Bob is OWNER, Alice is demoted to MEMBER, and audit event exists
    with Session(engine) as session:
        bob = session.execute(
            select(SpaceMembership)
            .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
            .where(SpaceMembership.space_id == space_id, UserAccount.subject_id == "bob-new-owner-002")
        ).scalar_one()
        alice = session.execute(
            select(SpaceMembership)
            .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
            .where(SpaceMembership.space_id == space_id, UserAccount.subject_id == "alice-owner-001")
        ).scalar_one()

        owner_role = session.execute(select(Role).where(Role.space_id == space_id, Role.name == "OWNER")).scalar_one()
        member_role = session.execute(select(Role).where(Role.space_id == space_id, Role.name == "MEMBER")).scalar_one()

        assert bob.role_id == owner_role.id
        assert alice.role_id == member_role.id

        # Verify audit event in append-only log uses pseudonymous internal UUIDs only (no external subjects or free-text PII)
        events = session.execute(
            select(Event).where(Event.space_id == space_id, Event.event_type == "SPACE_OWNERSHIP_TRANSFERRED")
        ).scalars().all()
        assert len(events) == 1
        payload = events[0].payload
        assert payload["previous_owner_id"] == str(alice.id)
        assert payload["new_owner_id"] == str(bob.id)
        assert payload["has_reason"] is True
        assert "previous_owner_subject" not in payload
        assert "new_owner_subject" not in payload
        assert "admin_actor_subject" not in payload
        assert "reason" not in payload


# ==============================================================================
# 3. Stable Identity Mapping & No Silent Fallback (Correction 3)
# ==============================================================================

def test_proxy_auth_rejects_silent_email_fallback_on_unmatched_subject(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """
    CRITICAL SECURITY VULNERABILITY TEST:
    If a provider-issued subject identifier fails to match, the system MUST NOT silently
    fall back to Remote-Email (which would allow an attacker with an unverified email to hijack an account).
    """
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        # Attacker's unknown subject claim
        "Remote-Subject": "attacker-unmatched-subject-xyz",
        # Victim's email address
        "Remote-Email": sample_user.email,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    err = res.get_json()["error"]
    assert "Subject identifier not recognized" in err or "Silent fallback to email is strictly forbidden" in err


def test_proxy_auth_rejects_unmatched_remote_user_subject_with_matching_email(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """
    If Remote-User contains an unknown subject ID, and Remote-Email matches an existing user,
    silent email fallback is strictly refused.
    """
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": "unmatched-provider-subject-777",
        "Remote-Email": sample_user.email,
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
    assert res.status_code == 401
    assert "Silent fallback to email is strictly forbidden" in res.get_json()["error"]


def test_production_and_staging_strictly_prohibit_legacy_email_auth():
    """
    CRITICAL HARDENING REQUIREMENT:
    PRP_ALLOW_LEGACY_EMAIL_AUTH must be strictly prohibited in production and staging environments.
    """
    # 1. In production
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "PRP_AUTH_MODE": "proxy",
        "PRP_ALLOWED_ORIGINS": "https://prp.prod.org",
        "PRP_ALLOW_LEGACY_EMAIL_AUTH": "1",
    }):
        with pytest.raises(RuntimeError, match="PRP_ALLOW_LEGACY_EMAIL_AUTH is strictly forbidden in 'production'"):
            create_app()

    # 2. In staging
    with patch.dict(os.environ, {
        "APP_ENV": "staging",
        "PRP_AUTH_MODE": "proxy",
        "PRP_ALLOWED_ORIGINS": "https://staging.prp.org",
        "PRP_ALLOW_LEGACY_EMAIL_AUTH": "true",
    }):
        with pytest.raises(RuntimeError, match="PRP_ALLOW_LEGACY_EMAIL_AUTH is strictly forbidden in 'staging'"):
            create_app()


def test_production_proxy_auth_rejects_email_matching(
    client: FlaskClient, db_session: Session, sample_space: Space, sample_user: SpaceMembership
):
    """
    In production mode, email matching CANNOT grant unauthorized access.
    Even if Remote-User or Remote-Email contains the exact email of an existing user,
    authentication is rejected if no matching subject identifier is provided.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "PRP_AUTH_MODE": "proxy",
        "PRP_PROXY_SECRET": "prod-secret-abc",
    }):
        # Attacker supplies victim's email as Remote-User without subject
        headers = {
            "X-PRP-Proxy-Secret": "prod-secret-abc",
            "Remote-User": sample_user.email,
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
        assert res.status_code == 401
        assert "Silent fallback to email is strictly forbidden" in res.get_json()["error"]


def test_legacy_user_requires_identity_migration_in_production(
    client: FlaskClient, db_session: Session, sample_space: Space
):
    """
    A legacy user record with NULL subject_id CANNOT authenticate via email in production.
    They must be explicitly migrated using the audited identity migration utility.
    """
    from scripts.migrate_user_identities import migrate_user_subject

    # 1. Create an unmapped/revoked membership lacking a verified UserAccount
    role = Role(id=uuid.uuid4(), space_id=sample_space.id, name="MEMBER")
    db_session.add(role)
    db_session.flush()
    legacy_mem = create_test_member(
        db_session,
        space_id=sample_space.id,
        role_id=role.id,
        subject_id=None,
        email="legacy-engineer@production.org",
        status="REVOKED",
    )
    db_session.commit()

    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "PRP_AUTH_MODE": "proxy",
        "PRP_PROXY_SECRET": "prod-secret-abc",
    }):
        # 2. In production, sending Remote-User: legacy-engineer@production.org fails
        headers = {
            "X-PRP-Proxy-Secret": "prod-secret-abc",
            "Remote-User": "legacy-engineer@production.org",
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        res = client.get(f"/api/spaces/{sample_space.id}/containers", headers=headers)
        assert res.status_code == 401

        # 3. Perform explicit audited identity migration
        success = migrate_user_subject(
            session=db_session,
            email="legacy-engineer@production.org",
            target_subject="provider-sub-migrated-007",
            space_id=sample_space.id,
        )
        assert success is True

        # 4. Now authenticated request with the verified subject identifier succeeds!
        migrated_headers = {
            "X-PRP-Proxy-Secret": "prod-secret-abc",
            "Remote-Subject": "provider-sub-migrated-007",
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }
        res_ok = client.get(f"/api/spaces/{sample_space.id}/containers", headers=migrated_headers)
        assert res_ok.status_code == 200


# ==============================================================================
# 4. CSRF & Origin Validation Strengthening (Correction 4)
# ==============================================================================

def test_csrf_rejects_cross_site_sec_fetch_site(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Reject mutative requests immediately when Sec-Fetch-Site indicates cross-site navigation.
    """
    headers = {
        **auth_headers,
        "Sec-Fetch-Site": "cross-site",
    }
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Attacker Form Container", "container_type": "BOX"},
    )
    assert res.status_code == 403
    assert "cross-site request rejected" in res.get_json()["error"]


def test_csrf_rejects_untrusted_origin(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Reject state-changing requests from untrusted origins.
    """
    headers = {
        **auth_headers,
        "Origin": "http://evil-attacker.com",
    }
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "Attacker Container", "container_type": "BOX"},
    )
    assert res.status_code == 403
    assert "untrusted origin" in res.get_json()["error"]


def test_csrf_rejects_permissive_referer_prefix_attacks(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Do NOT rely on permissive Referer prefix matching:
    'http://localhost:5000.evil.com' or 'http://localhost:5000@evil.com'
    must be strictly blocked.
    """
    # 1. Subdomain prefix attack
    res1 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers={**auth_headers, "Referer": "http://localhost:5000.evil.com/csrf-attack"},
        json={"name": "Prefix Attack 1", "container_type": "BOX"},
    )
    assert res1.status_code == 403
    assert "untrusted referer" in res1.get_json()["error"]

    # 2. Embedded credentials prefix attack
    res2 = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers={**auth_headers, "Referer": "http://localhost:5000@evil.com/csrf-attack"},
        json={"name": "Prefix Attack 2", "container_type": "BOX"},
    )
    assert res2.status_code == 403
    assert "untrusted referer" in res2.get_json()["error"]


def test_csrf_rejects_missing_origin_and_referer_without_custom_header(client: FlaskClient, sample_space: Space):
    """
    Do NOT assume missing headers prove a request is safe.
    If Origin, Referer, and X-Requested-With are all missing on a mutative request,
    reject with 403 Forbidden.
    """
    headers = {
        "X-PRP-Proxy-Secret": os.getenv("PRP_PROXY_SECRET", "test-proxy-secret-xyz"),
        "Remote-User": "sub-testuser",
        "Content-Type": "application/json",
        # NOTE: Origin, Referer, and X-Requested-With are all intentionally omitted
    }
    res = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers=headers,
        json={"name": "No Header Box", "container_type": "BOX"},
    )
    assert res.status_code == 403
    assert "missing origin, referer, or custom request header" in res.get_json()["error"]


def test_csrf_permits_exact_trusted_origin_and_referer(client: FlaskClient, sample_space: Space, auth_headers: dict):
    """
    Requests with exact trusted Origin or exact trusted Referer succeed.
    """
    # 1. Exact trusted Origin
    res_orig = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers={**auth_headers, "Origin": "http://localhost:5000"},
        json={"name": "Valid Origin Container", "container_type": "BOX"},
    )
    assert res_orig.status_code == 201

    # 2. Exact trusted Referer (parsed origin matches)
    res_ref = client.post(
        f"/api/spaces/{sample_space.id}/containers",
        headers={**auth_headers, "Referer": "http://localhost:5000/app/spaces/view"},
        json={"name": "Valid Referer Container", "container_type": "BOX"},
    )
    assert res_ref.status_code == 201


# ==============================================================================
# 5. Production Environment & PostgreSQL Enforcement (Correction 5)
# ==============================================================================

def test_production_fails_fast_with_sqlite_database_url():
    """
    In production/staging, SQLite is strictly forbidden; PostgreSQL is mandatory.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "DATABASE_URL": "sqlite:///production_attempt.db",
        "TESTING": ""
    }):
        with pytest.raises(RuntimeError, match="strictly requires a PostgreSQL database"):
            init_engine()


def test_production_refuses_flask_debug_enabled():
    """
    In production, enabling FLASK_DEBUG must raise a fatal security refusal.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "FLASK_DEBUG": "True",
        "PRP_AUTH_MODE": "proxy",
        "PRP_ALLOWED_ORIGINS": "https://prp.prod.org",
    }):
        with pytest.raises(RuntimeError, match="FLASK_DEBUG is strictly forbidden in 'production'"):
            create_app()


def test_production_refuses_wildcard_allowed_origins():
    """
    In production, wildcard '*' in PRP_ALLOWED_ORIGINS is forbidden.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "PRP_AUTH_MODE": "proxy",
        "PRP_ALLOWED_ORIGINS": "*",
    }):
        with pytest.raises(RuntimeError, match="Wildcard origin '\\*' is strictly forbidden"):
            create_app()


def test_production_refuses_unsafe_remote_dev_setting():
    """
    In production, PRP_ALLOW_REMOTE_DEV is strictly forbidden.
    """
    with patch.dict(os.environ, {
        "APP_ENV": "production",
        "PRP_AUTH_MODE": "proxy",
        "PRP_ALLOWED_ORIGINS": "https://prp.prod.org",
        "PRP_ALLOW_REMOTE_DEV": "1",
    }):
        with pytest.raises(RuntimeError, match="PRP_ALLOW_REMOTE_DEV is strictly forbidden"):
            create_app()


# ==============================================================================
# 6. Test-Database Isolation Strengthening (Correction 6)
# ==============================================================================

@pytest.mark.parametrize("unsafe_db_name", [
    "latest_db",
    "attestation_db",
    "contest_prp",
    "fastest_db",
    "protest",
])
def test_safety_rejects_false_positive_test_substrings(unsafe_db_name: str):
    """
    A database name containing 'test' as a mere substring of another word (like 'latest')
    is NOT sufficient protection and must be rejected.
    """
    url = f"postgresql+psycopg2://postgres:postgres@localhost:5432/{unsafe_db_name}"
    with pytest.raises(RuntimeError, match="must explicitly contain 'test' token"):
        validate_safe_test_url(url)


def test_safety_rejects_tests_in_production_environment():
    """
    validate_safe_test_url must fail closed if APP_ENV indicates production,
    even if the test database name contains 'test'.
    """
    with patch.dict(os.environ, {"APP_ENV": "production"}):
        with pytest.raises(RuntimeError, match="Running tests in 'production' environment is strictly forbidden"):
            validate_safe_test_url("postgresql+psycopg2://postgres:postgres@localhost:5432/prp_test")


# ==============================================================================
# 7. Home Assistant SSRF Protection Strengthening (Correction 7)
# ==============================================================================

def test_ha_ssrf_rejects_loopback_addresses_by_default():
    """
    Home Assistant importer must reject loopback addresses (127.0.0.1, localhost)
    by default unless explicitly listed in trusted endpoints.
    """
    # 1. 127.0.0.1
    with pytest.raises(HomeAssistantValidationError, match="Access to loopback address '127.0.0.1' is forbidden"):
        validate_ha_url("http://127.0.0.1:8123")

    # 2. localhost
    with pytest.raises(HomeAssistantValidationError, match="Access to loopback host 'localhost' is forbidden"):
        validate_ha_url("http://localhost:8123")


def test_ha_ssrf_permits_loopback_when_explicitly_trusted():
    """
    When 127.0.0.1 or localhost is explicitly configured in PRP_HA_TRUSTED_ENDPOINTS,
    the legitimate co-located Home Assistant installation is preserved.
    """
    with patch.dict(os.environ, {"PRP_HA_TRUSTED_ENDPOINTS": "127.0.0.1,localhost"}):
        url1 = validate_ha_url("http://127.0.0.1:8123")
        assert url1 == "http://127.0.0.1:8123"

        url2 = validate_ha_url("http://localhost:8123")
        assert url2 == "http://localhost:8123"


def test_ha_ssrf_blocks_http_redirects():
    """
    Home Assistant API calls must not follow HTTP redirects (e.g. 302 to metadata or internal LAN).
    """
    mock_redirect = MagicMock()
    mock_redirect.is_redirect = True
    mock_redirect.status_code = 302

    with patch("requests.get", return_value=mock_redirect):
        with pytest.raises(HomeAssistantImportError, match="HTTP redirect \\(302\\) from Home Assistant is forbidden"):
            fetch_ha_config("http://ha.local:8123", "fake_token")


def test_ha_dns_rebinding_rejected_at_socket_connection_time():
    """
    CRITICAL SECURITY INVARIANT:
    Ensures destination restrictions remain enforced during actual network connection.
    If an attacker uses DNS rebinding (TTL=0) so the host resolves to a public IP
    during validate_ha_url, but resolves to loopback (127.0.0.1) or metadata (169.254.169.254)
    at socket connection time, _safe_create_connection MUST intercept and reject the connection.
    """
    import socket

    # 1. Simulated DNS Rebinding to loopback (127.0.0.1)
    mock_rebinding_addrinfo = [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 8123))
    ]
    with patch("socket.getaddrinfo", return_value=mock_rebinding_addrinfo):
        with pytest.raises(HomeAssistantValidationError, match="Access to loopback address 'attacker-rebind.org'"):
            _safe_create_connection(("attacker-rebind.org", 8123))

    # 2. Simulated DNS Rebinding to cloud metadata (169.254.169.254)
    mock_metadata_addrinfo = [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("169.254.169.254", 80))
    ]
    with patch("socket.getaddrinfo", return_value=mock_metadata_addrinfo):
        with pytest.raises(HomeAssistantValidationError, match="Access to link-local/metadata address '169.254.169.254' is forbidden"):
            _safe_create_connection(("attacker-rebind.org", 80))

    # 3. Simulated DNS Rebinding to private network (192.168.1.10) in production environment
    mock_private_addrinfo = [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("192.168.1.10", 8123))
    ]
    with patch.dict(os.environ, {"APP_ENV": "production", "TESTING": "false"}), \
         patch("socket.getaddrinfo", return_value=mock_private_addrinfo):
        with pytest.raises(HomeAssistantValidationError, match="Access to private network address 'attacker-rebind.org'"):
            _safe_create_connection(("attacker-rebind.org", 8123))


def test_ha_dns_rebinding_preserves_explicitly_trusted_endpoints():
    """
    Explicitly trusted private or co-located Home Assistant instances remain permitted
    during connection-time destination validation.
    """
    import ipaddress
    # Configured trusted endpoint
    with patch.dict(os.environ, {"PRP_HA_TRUSTED_ENDPOINTS": "192.168.1.50,ha.homelab.local"}):
        # Trusted IP:
        validate_ha_destination_ip("ha.homelab.local", ipaddress.ip_address("192.168.1.50"))
        # Private allowed via flag:
        with patch.dict(os.environ, {"PRP_ALLOW_PRIVATE_HA": "1"}):
            validate_ha_destination_ip("any-private.local", ipaddress.ip_address("10.0.0.5"))


def test_module_imports_do_not_initialize_databases(tmp_path):
    """
    OPERATIONAL RUNBOOK INTEGRITY:
    Ensure bootstrap and migration scripts do not initialize unintended databases during module import.
    """
    import subprocess
    import sys

    # Run isolated Python subprocess to import modules with an uninitialized dummy file path
    dummy_db = tmp_path / "must_not_be_created.db"
    assert not dummy_db.exists()

    code = (
        "import os\n"
        f"os.environ['DATABASE_URL'] = 'sqlite:///{str(dummy_db).replace(chr(92), '/')}'\n"
        "import scripts.bootstrap_prod\n"
        "import scripts.migrate_user_identities\n"
        "import scripts.transfer_ownership\n"
        "import app.database\n"
    )

    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Import failed with stderr: {proc.stderr}"
    # The dummy database file must NOT have been created by module imports
    assert not dummy_db.exists(), "Module import must not initialize or create database files!"


def test_bootstrap_works_against_clean_migrated_database():
    """
    OPERATIONAL RUNBOOK VERIFICATION:
    Verify that the bootstrap procedure works against a clean, migrated database.
    """
    engine = create_engine("sqlite:///:memory:")
    space_id = uuid.uuid4()
    admin_sub = "verified-oidc-sub-100"
    admin_email = "admin@company.org"

    # 1. Simulate prior Alembic migration creating schema:
    from app.models import Base
    Base.metadata.create_all(engine)

    # 2. Run bootstrap on this clean migrated schema:
    res = bootstrap_production_database(
        engine,
        admin_subject=admin_sub,
        admin_email=admin_email,
        space_id=space_id,
        space_name="Clean Migrated Workshop",
    )
    assert res["status"] == "bootstrapped"
    assert res["created_new_owner"] is True
    assert res["owner_subject_id"] == admin_sub

    # 3. Verify audit event in database uses pseudonymous UUIDs only (no external subject or cleartext email):
    with Session(engine) as session:
        event = session.execute(
            select(Event).where(Event.space_id == space_id, Event.event_type == "SPACE_OWNERSHIP_INITIALIZED")
        ).scalar_one()
        assert event.payload["owner_user_id"] == res["owner_user_id"]
        assert event.payload["space_name"] == "Clean Migrated Workshop"
        assert "owner_subject_id" not in event.payload
        assert "owner_email" not in event.payload

