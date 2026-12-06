from __future__ import annotations

import hmac
import os
import uuid
from flask import abort, g, jsonify, make_response, request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Role, SpaceMembership, User, UserAccount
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

    if configured_mode == "development" and not is_production:
        return "development", is_production
    return "proxy", is_production


def _enforce_account_status(account: UserAccount) -> None:
    if account.status == "SUSPENDED":
        abort(make_response(jsonify({"error": "Forbidden: Account is suspended"}), 403))
    if account.status != "ACTIVE":
        abort(make_response(jsonify({"error": "Unauthorized: Account is not active"}), 401))


def _resolve_user_for_account(
    session: Session,
    account: UserAccount,
    space_id: uuid.UUID | None = None,
) -> User | None:
    """
    Resolves an ACTIVE `SpaceMembership` for `account` (preferring `space_id` if provided)
    and returns the corresponding `User` row (sharing `id == membership.id` until 013/014).
    Returns None if the account has no ACTIVE memberships.
    """
    _enforce_account_status(account)

    stmt = select(SpaceMembership).where(
        SpaceMembership.user_account_id == account.id,
        SpaceMembership.status == "ACTIVE",
    )
    if space_id is not None:
        stmt = stmt.order_by((SpaceMembership.space_id == space_id).desc())
    membership = session.execute(stmt).scalars().first()
    if membership is None:
        return None

    user = session.execute(select(User).where(User.id == membership.id)).scalar_one_or_none()
    if user is not None:
        g.current_account = account
        g.current_membership = membership
        return user
    return None


def _resolve_by_subject(
    session: Session,
    provider: str,
    subject_str: str,
    space_id: uuid.UUID | None = None,
) -> tuple[UserAccount | None, User | None]:
    """
    Primary Identity Foundations lookup: `(identity_provider, subject_id)` on `user_accounts`.
    Falls back to legacy `users.subject_id` ONLY when no `UserAccount` exists for that subject
    (and never overrides a REVOKED `SpaceMembership`).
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
        user = _resolve_user_for_account(session, account, space_id=space_id)
        return account, user

    # Transitional fallback for legacy test fixtures that only inserted `users` rows
    stmt = select(User).where(User.subject_id == subject_str)
    if space_id is not None:
        stmt = stmt.order_by((User.space_id == space_id).desc())
    user = session.execute(stmt).scalars().first()
    if user is not None:
        # Guard: if a SpaceMembership row exists for this user.id and is REVOKED, do not authenticate it
        existing_mem = session.execute(
            select(SpaceMembership).where(SpaceMembership.id == user.id)
        ).scalar_one_or_none()
        if existing_mem is not None:
            if existing_mem.user_account_id is not None:
                acct = session.execute(
                    select(UserAccount).where(UserAccount.id == existing_mem.user_account_id)
                ).scalar_one_or_none()
                if acct is not None:
                    _enforce_account_status(acct)
                    g.current_account = acct
            if existing_mem.status != "ACTIVE":
                return getattr(g, "current_account", None), None
            g.current_membership = existing_mem
        return getattr(g, "current_account", None), user

    return None, None


def _resolve_by_uuid(
    session: Session,
    target_uuid: uuid.UUID,
    space_id: uuid.UUID | None = None,
) -> tuple[UserAccount | None, User | None]:
    """
    Resolves a UUID sent in Remote-User/Remote-Subject against `space_memberships.id` / `users.id`.
    """
    membership = session.execute(
        select(SpaceMembership).where(SpaceMembership.id == target_uuid)
    ).scalar_one_or_none()

    if membership is not None:
        account = None
        if membership.user_account_id is not None:
            account = session.execute(
                select(UserAccount).where(UserAccount.id == membership.user_account_id)
            ).scalar_one_or_none()
            if account is not None:
                _enforce_account_status(account)
                g.current_account = account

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

        user = session.execute(select(User).where(User.id == membership.id)).scalar_one_or_none()
        if user is not None:
            g.current_membership = membership
            return account, user
        return account, None

    # Transitional fallback for legacy test fixtures without SpaceMembership
    stmt = select(User).where(User.id == target_uuid)
    if space_id is not None:
        stmt = stmt.order_by((User.space_id == space_id).desc())
    user = session.execute(stmt).scalars().first()
    if user is not None:
        if space_id is not None and user.space_id != space_id and user.subject_id:
            member_in_target = session.execute(
                select(User).where(User.space_id == space_id, User.subject_id == user.subject_id)
            ).scalar_one_or_none()
            if member_in_target:
                return None, member_in_target
        return None, user

    return None, None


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


def get_current_actor(session: Session, space_id: uuid.UUID | None = None) -> User:
    """
    Resolves the authenticated actor across PRP using the Increment 1 trusted identity provider contract (`D1`, `OD-14`).
    - Rejects SUSPENDED UserAccounts with 403 across all Spaces.
    - Rejects REVOKED SpaceMemberships without falling back to legacy `users`.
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
            # 1. Try UUID lookup (SpaceMembership / User)
            try:
                target_uuid = uuid.UUID(remote_user_str)
                _acct, user = _resolve_by_uuid(session, target_uuid, space_id=space_id)
                if user is not None:
                    return user
            except ValueError:
                pass

            # 2. Try (identity_provider, subject_id) lookup
            _acct, user = _resolve_by_subject(session, provider, remote_user_str, space_id=space_id)
            if user is not None:
                return user

            # 3. Try email lookup (dev mode only)
            stmt = select(User).where(User.email == remote_user_str)
            if space_id is not None:
                stmt = stmt.order_by((User.space_id == space_id).desc())
            user = session.execute(stmt).scalars().first()
            if user:
                return user

            abort(make_response(jsonify({"error": f"Unauthorized: User '{remote_user_str}' not found"}), 401))

        # Default fallback in dev mode when browser client sends no identity header
        if space_id is not None:
            dev_user = session.execute(
                select(User).where(User.space_id == space_id, User.subject_id == "dev-owner")
            ).scalar_one_or_none()
            if not dev_user:
                dev_user = session.execute(
                    select(User).where(User.space_id == space_id, User.email == "dev@prp.local")
                ).scalar_one_or_none()
            if not dev_user:
                dev_user = session.execute(
                    select(User).join(Role).where(User.space_id == space_id, Role.name == "OWNER")
                ).scalars().first()
            if dev_user:
                return dev_user
        else:
            default_sid_str = os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111")
            try:
                default_sid = uuid.UUID(default_sid_str)
            except ValueError:
                default_sid = None
            dev_user = None
            if default_sid is not None:
                dev_user = (
                    session.execute(
                        select(User).where(User.space_id == default_sid, User.subject_id == "dev-owner")
                    ).scalar_one_or_none()
                    or session.execute(
                        select(User).where(User.space_id == default_sid, User.email == "dev@prp.local")
                    ).scalar_one_or_none()
                    or session.execute(
                        select(User).join(Role).where(User.space_id == default_sid, Role.name == "OWNER")
                    ).scalars().first()
                )
            if not dev_user:
                dev_user = session.execute(
                    select(User).where(User.subject_id == "dev-owner")
                ).scalars().first()
            if dev_user:
                return dev_user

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

    # Case A: An explicit stable subject was provided via Remote-Subject
    if remote_subject:
        subj_str = remote_subject.strip()
        acct, user = _resolve_by_subject(session, provider, subj_str, space_id=space_id)

        if user is None and acct is None:
            try:
                target_uuid = uuid.UUID(subj_str)
                acct, user = _resolve_by_uuid(session, target_uuid, space_id=space_id)
            except ValueError:
                pass

        if user is None:
            if acct is not None and space_id is not None:
                # Valid ACTIVE account, but no ACTIVE membership in this (or any) Space -> 404 (no Space leak)
                abort(make_response(jsonify({"error": "Space not found"}), 404))
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden."
            }), 401))

        return user

    # Case B: Remote-User is provided (without explicit Remote-Subject)
    if remote_user:
        remote_user_str = remote_user.strip()

        acct, user = _resolve_by_subject(session, provider, remote_user_str, space_id=space_id)

        if user is None and acct is None:
            try:
                target_uuid = uuid.UUID(remote_user_str)
                acct, user = _resolve_by_uuid(session, target_uuid, space_id=space_id)
            except ValueError:
                pass

        # Backward-compatible email lookup (strictly non-production only)
        if user is None and acct is None and "@" in remote_user_str:
            allow_legacy_email = (not is_production) and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "1").lower() in ("1", "true", "yes")
            if allow_legacy_email:
                stmt = select(User).where(User.email == remote_user_str)
                if space_id is not None:
                    stmt = stmt.order_by((User.space_id == space_id).desc())
                user = session.execute(stmt).scalars().first()

        if user is None:
            if acct is not None and space_id is not None:
                abort(make_response(jsonify({"error": "Space not found"}), 404))
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden."
            }), 401))

        return user

    abort(make_response(jsonify({"error": "Unauthorized: Missing identity claim from proxy"}), 401))


def get_actor_id(session: Session | None = None, space_id: uuid.UUID | None = None) -> uuid.UUID:
    """
    Retrieves the verified actor ID for the current request context.
    Guaranteed to correspond to a valid authenticated User / SpaceMembership row in the database.
    """
    if hasattr(g, "current_user") and g.current_user is not None:
        return g.current_user.id

    if session is None:
        from app.database import get_db_session
        session = get_db_session()

    user = get_current_actor(session, space_id)
    return user.id
