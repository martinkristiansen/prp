from __future__ import annotations

import hmac
import os
import uuid
from flask import abort, g, jsonify, make_response, request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Role, SpaceMembership, UserAccount
from app.services.identity_service import get_configured_identity_provider


def _resolve_auth_mode() -> tuple[str, bool]:
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production = app_env in ("production", "staging", "prod")
    configured_mode = os.getenv("PRP_AUTH_MODE", "").lower()

    if is_production and configured_mode == "development":
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: Development authentication mode is strictly forbidden in '{app_env}' environment."
        )

    if is_production and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_LEGACY_EMAIL_AUTH is strictly forbidden in '{app_env}' environment. "
            "Production authentication requires stable provider-issued subject identifiers."
        )

    if is_production and os.getenv("PRP_ALLOW_LEGACY_UUID_AUTH", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_LEGACY_UUID_AUTH is strictly forbidden in '{app_env}' environment. "
            "Production authentication requires stable provider-issued subject identifiers."
        )

    if configured_mode == "development" and not is_production:
        return "development", is_production
    return "proxy", is_production


def _enforce_account_status(account: UserAccount) -> None:
    if account.status == "SUSPENDED":
        abort(make_response(jsonify({"error": "Forbidden: Account is suspended"}), 403))
    if account.status != "ACTIVE":
        abort(make_response(jsonify({"error": "Unauthorized: Account is not active"}), 401))


def _resolve_membership_for_account(
    session: Session,
    account: UserAccount,
    space_id: uuid.UUID | None = None,
) -> SpaceMembership | None:
    """
    Resolves an ACTIVE `SpaceMembership` for `account` (preferring `space_id` if provided).
    Returns None if the account has no ACTIVE memberships.
    """
    _enforce_account_status(account)

    stmt = select(SpaceMembership).where(
        SpaceMembership.user_account_id == account.id,
        SpaceMembership.status == "ACTIVE",
    )
    if space_id is not None:
        stmt = stmt.order_by(
            (SpaceMembership.space_id == space_id).desc(),
            SpaceMembership.created_at.asc(),
            SpaceMembership.id.asc(),
        )
    else:
        stmt = stmt.order_by(SpaceMembership.created_at.asc(), SpaceMembership.id.asc())
    membership = session.execute(stmt).scalars().first()
    if membership is None:
        return None

    g.current_account = account
    g.current_membership = membership
    return membership


def _resolve_by_subject(
    session: Session,
    provider: str,
    subject_str: str,
    space_id: uuid.UUID | None = None,
) -> tuple[UserAccount | None, SpaceMembership | None]:
    """
    Primary Identity Foundations lookup: `(identity_provider, subject_id)` on `user_accounts`.
    """
    account = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == provider,
            UserAccount.subject_id == subject_str,
        )
    ).scalar_one_or_none()

    if account is not None:
        _enforce_account_status(account)
        g.current_account = account
        membership = _resolve_membership_for_account(session, account, space_id=space_id)
        return account, membership

    return None, None


def _resolve_by_uuid(
    session: Session,
    target_uuid: uuid.UUID,
    space_id: uuid.UUID | None = None,
    provider: str | None = None,
) -> tuple[UserAccount | None, SpaceMembership | None]:
    """
    Non-production compatibility helper resolving a UUID sent in Remote-User against `space_memberships.id`.
    Strictly enforces `UserAccount.identity_provider == provider` when `provider` is supplied (`BUG-005`).
    """
    membership = session.execute(
        select(SpaceMembership).where(SpaceMembership.id == target_uuid)
    ).scalar_one_or_none()

    if membership is None:
        return None, None

    account = None
    if membership.user_account_id is not None:
        account = session.execute(
            select(UserAccount).where(UserAccount.id == membership.user_account_id)
        ).scalar_one_or_none()
        if account is None:
            return None, None
        if provider is not None and account.identity_provider != provider:
            return None, None
        _enforce_account_status(account)
        g.current_account = account
    elif provider is not None:
        return None, None

    # If caller asked for a different space, check if this account has an ACTIVE membership there
    if space_id is not None and membership.space_id != space_id and account is not None:
        target_mem = session.execute(
            select(SpaceMembership).where(
                SpaceMembership.space_id == space_id,
                SpaceMembership.user_account_id == account.id,
                SpaceMembership.status == "ACTIVE",
            )
        ).scalar_one_or_none()
        if target_mem is not None:
            membership = target_mem

    if membership.status != "ACTIVE":
        return account, None

    g.current_membership = membership
    return account, membership


def _resolve_unique_account_by_email(
    session: Session,
    provider: str,
    email_str: str,
) -> UserAccount | None:
    """
    Non-production legacy email lookup strictly scoped to `identity_provider` (`BUG-005`).
    Refuses ambiguous matches when more than one account shares the same email.
    """
    matches = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == provider,
            UserAccount.email == email_str,
        )
    ).scalars().all()
    if len(matches) != 1:
        return None
    acct = matches[0]
    _enforce_account_status(acct)
    g.current_account = acct
    return acct


def get_current_account(session: Session) -> UserAccount | None:
    """
    Resolves the authenticated `UserAccount` (if any) without requiring a Space membership (`PPL-025`).
    Used by `GET /api/spaces` so a valid ACTIVE `UserAccount` with 0 memberships receives `{"spaces": []}`.
    """
    auth_mode, _ = _resolve_auth_mode()
    provider = get_configured_identity_provider(auth_mode)

    if auth_mode == "development":
        remote_addr = request.remote_addr
        allow_remote_dev = os.getenv("PRP_ALLOW_REMOTE_DEV", "0").lower() in ("1", "true", "yes")
        if remote_addr and remote_addr not in ("127.0.0.1", "::1", "localhost") and not allow_remote_dev:
            abort(make_response(jsonify({"error": "Forbidden: Development auth mode is restricted to local connections."}), 403))

        remote_user = (request.headers.get("Remote-User") or "").strip()
        if remote_user:
            acct = session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == provider,
                    UserAccount.subject_id == remote_user,
                )
            ).scalar_one_or_none()
            if acct is not None:
                _enforce_account_status(acct)
                g.current_account = acct
                return acct
        return None

    proxy_secret = os.getenv("PRP_PROXY_SECRET")
    incoming_secret = request.headers.get("X-PRP-Proxy-Secret")
    if not proxy_secret or not incoming_secret or not hmac.compare_digest(incoming_secret, proxy_secret):
        abort(make_response(jsonify({"error": "Unauthorized: Invalid or missing proxy verification secret"}), 401))

    remote_subject = (request.headers.get("Remote-Subject") or request.headers.get("X-Authentik-Uid") or "").strip()
    remote_user = (request.headers.get("Remote-User") or request.headers.get("X-Authentik-Username") or "").strip()
    subj = remote_subject or remote_user
    if not subj:
        return None

    acct = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == provider,
            UserAccount.subject_id == subj,
        )
    ).scalar_one_or_none()
    if acct is not None:
        _enforce_account_status(acct)
        g.current_account = acct
    return acct


def require_current_account(session: Session) -> UserAccount:
    """
    Authenticates the caller as an `ACTIVE` `UserAccount` without requiring any Space membership (`BUG-012`).
    - In production: resolves strictly via `(identity_provider, subject_id)`.
    - In non-production: supports dev fallback and provider-scoped legacy `Remote-User` UUID/unique-email compat.
    """
    auth_mode, is_production = _resolve_auth_mode()
    provider = get_configured_identity_provider(auth_mode)

    acct = get_current_account(session)
    if acct is not None:
        return acct

    if not is_production:
        if auth_mode == "development":
            remote_user = (request.headers.get("Remote-User") or "").strip()
            if remote_user:
                try:
                    target_uuid = uuid.UUID(remote_user)
                    acct_u, _ = _resolve_by_uuid(session, target_uuid, provider=provider)
                    if acct_u is not None:
                        return acct_u
                except ValueError:
                    pass
                if "@" in remote_user:
                    acct_e = _resolve_unique_account_by_email(session, provider, remote_user)
                    if acct_e is not None:
                        return acct_e
                abort(make_response(jsonify({"error": f"Unauthorized: User '{remote_user}' not found"}), 401))

            dev_mem = _find_dev_fallback_membership(session)
            if dev_mem is not None and dev_mem.user_account is not None:
                _enforce_account_status(dev_mem.user_account)
                g.current_account = dev_mem.user_account
                return dev_mem.user_account
        else:
            # Non-production proxy mode (proxy secret already verified by get_current_account)
            remote_subject = (request.headers.get("Remote-Subject") or request.headers.get("X-Authentik-Uid") or "").strip()
            remote_user = (request.headers.get("Remote-User") or request.headers.get("X-Authentik-Username") or "").strip()
            if not remote_subject and remote_user:
                allow_legacy_uuid = os.getenv("PRP_ALLOW_LEGACY_UUID_AUTH", "1").lower() in ("1", "true", "yes")
                if allow_legacy_uuid:
                    try:
                        target_uuid = uuid.UUID(remote_user)
                        acct_u, _ = _resolve_by_uuid(session, target_uuid, provider=provider)
                        if acct_u is not None:
                            return acct_u
                    except ValueError:
                        pass
                allow_legacy_email = os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "1").lower() in ("1", "true", "yes")
                if allow_legacy_email and "@" in remote_user:
                    acct_e = _resolve_unique_account_by_email(session, provider, remote_user)
                    if acct_e is not None:
                        return acct_e

    abort(make_response(jsonify({"error": "Unauthorized: Account not recognized"}), 401))


def _find_dev_fallback_membership(
    session: Session,
    space_id: uuid.UUID | None = None,
) -> SpaceMembership | None:
    def _in_space(sid: uuid.UUID) -> SpaceMembership | None:
        dev_mem = session.execute(
            select(SpaceMembership)
            .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
            .where(
                SpaceMembership.space_id == sid,
                SpaceMembership.status == "ACTIVE",
                UserAccount.subject_id == "dev-owner",
            )
        ).scalars().first()
        if dev_mem is not None:
            return dev_mem
        return session.execute(
            select(SpaceMembership)
            .join(Role, (Role.id == SpaceMembership.role_id) & (Role.space_id == SpaceMembership.space_id))
            .where(
                SpaceMembership.space_id == sid,
                SpaceMembership.status == "ACTIVE",
                Role.name == "OWNER",
            )
        ).scalars().first()

    if space_id is not None:
        return _in_space(space_id)

    default_sid_str = os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111")
    try:
        default_sid = uuid.UUID(default_sid_str)
    except ValueError:
        default_sid = None

    if default_sid is not None:
        found = _in_space(default_sid)
        if found is not None:
            return found

    return session.execute(
        select(SpaceMembership)
        .join(UserAccount, SpaceMembership.user_account_id == UserAccount.id)
        .where(
            SpaceMembership.status == "ACTIVE",
            UserAccount.subject_id == "dev-owner",
        )
    ).scalars().first()


def get_current_actor(session: Session, space_id: uuid.UUID | None = None) -> SpaceMembership:
    """
    Resolves the authenticated `SpaceMembership` actor using the trusted identity provider contract (`D1`, `OD-14`).
    - Rejects SUSPENDED UserAccounts with 403 across all Spaces.
    - Rejects REVOKED SpaceMemberships without fallback.
    - Fails closed on missing, invalid, or forged identity claims.
    """
    auth_mode, is_production = _resolve_auth_mode()
    provider = get_configured_identity_provider(auth_mode)

    # Development Mode
    if auth_mode == "development":
        remote_addr = request.remote_addr
        allow_remote_dev = os.getenv("PRP_ALLOW_REMOTE_DEV", "0").lower() in ("1", "true", "yes")
        if remote_addr and remote_addr not in ("127.0.0.1", "::1", "localhost") and not allow_remote_dev:
            abort(make_response(jsonify({"error": "Forbidden: Development auth mode is restricted to local connections."}), 403))

        remote_user = request.headers.get("Remote-User")
        if remote_user:
            remote_user_str = remote_user.strip()
            # 1. Try UUID lookup (SpaceMembership.id, scoped to provider)
            try:
                target_uuid = uuid.UUID(remote_user_str)
                _acct, mem = _resolve_by_uuid(session, target_uuid, space_id=space_id, provider=provider)
                if mem is not None:
                    return mem
            except ValueError:
                pass

            # 2. Try (identity_provider, subject_id) lookup
            _acct, mem = _resolve_by_subject(session, provider, remote_user_str, space_id=space_id)
            if mem is not None:
                return mem

            # 3. Try email lookup (dev mode only, provider-scoped and unambiguous)
            acct_by_email = _resolve_unique_account_by_email(session, provider, remote_user_str)
            if acct_by_email is not None:
                mem = _resolve_membership_for_account(session, acct_by_email, space_id=space_id)
                if mem is not None:
                    return mem

            abort(make_response(jsonify({"error": f"Unauthorized: User '{remote_user_str}' not found"}), 401))

        # Default fallback in dev mode when browser client sends no identity header
        dev_mem = _find_dev_fallback_membership(session, space_id=space_id)
        if dev_mem is not None:
            if dev_mem.user_account is not None:
                _enforce_account_status(dev_mem.user_account)
                g.current_account = dev_mem.user_account
            g.current_membership = dev_mem
            return dev_mem

        abort(make_response(jsonify({"error": "Unauthorized: No development user found for space"}), 401))

    # Proxy Mode (Production-ready reverse proxy authentication)
    proxy_secret = os.getenv("PRP_PROXY_SECRET")
    incoming_secret = request.headers.get("X-PRP-Proxy-Secret")

    if not proxy_secret or not incoming_secret or not hmac.compare_digest(incoming_secret, proxy_secret):
        abort(make_response(jsonify({"error": "Unauthorized: Invalid or missing proxy verification secret"}), 401))

    remote_subject = request.headers.get("Remote-Subject") or request.headers.get("X-Authentik-Uid")
    remote_user = request.headers.get("Remote-User") or request.headers.get("X-Authentik-Username")

    if not remote_subject and not remote_user:
        abort(make_response(jsonify({
            "error": "Unauthorized: Missing identity claim from proxy (Missing provider subject identifier). "
                     "Stable identity mapping requires Remote-Subject, X-Authentik-Uid, or Remote-User."
        }), 401))

    # Case A: An explicit stable subject was provided via Remote-Subject (NEVER falls back to UUID or email — BUG-005)
    if remote_subject:
        subj_str = remote_subject.strip()
        acct, mem = _resolve_by_subject(session, provider, subj_str, space_id=space_id)

        if mem is None:
            if acct is not None and space_id is not None:
                abort(make_response(jsonify({"error": "Space not found"}), 404))
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden; internal UUID fallback is disabled."
            }), 401))

        return mem

    # Case B: Remote-User is provided (without explicit Remote-Subject)
    if remote_user:
        remote_user_str = remote_user.strip()

        acct, mem = _resolve_by_subject(session, provider, remote_user_str, space_id=space_id)

        # Non-production compatibility fallbacks ONLY (strictly forbidden in production — BUG-005, DEC-006)
        if mem is None and acct is None and not is_production:
            allow_legacy_uuid = os.getenv("PRP_ALLOW_LEGACY_UUID_AUTH", "1").lower() in ("1", "true", "yes")
            if allow_legacy_uuid:
                try:
                    target_uuid = uuid.UUID(remote_user_str)
                    acct, mem = _resolve_by_uuid(session, target_uuid, space_id=space_id, provider=provider)
                except ValueError:
                    pass

        if mem is None and acct is None and "@" in remote_user_str:
            allow_legacy_email = (not is_production) and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "1").lower() in ("1", "true", "yes")
            if allow_legacy_email:
                acct_by_email = _resolve_unique_account_by_email(session, provider, remote_user_str)
                if acct_by_email is not None:
                    acct = acct_by_email
                    mem = _resolve_membership_for_account(session, acct_by_email, space_id=space_id)

        if mem is None:
            if acct is not None and space_id is not None:
                abort(make_response(jsonify({"error": "Space not found"}), 404))
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden; internal UUID fallback is disabled."
            }), 401))

        return mem

    abort(make_response(jsonify({"error": "Unauthorized: Missing identity claim from proxy"}), 401))


def get_actor_id(session: Session | None = None, space_id: uuid.UUID | None = None) -> uuid.UUID:
    """
    Retrieves the verified actor `SpaceMembership.id` for the current request context.
    """
    if (
        hasattr(g, "current_user")
        and g.current_user is not None
        and (space_id is None or g.current_user.space_id == space_id)
    ):
        return g.current_user.id

    if session is None:
        from app.database import get_db_session
        session = get_db_session()

    membership = get_current_actor(session, space_id)
    return membership.id
