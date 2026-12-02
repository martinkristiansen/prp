import os
import uuid
from flask import Blueprint, request, jsonify, abort, make_response, g
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Space, Role, User

auth_bp = Blueprint("auth", __name__)

# Centralized role-to-capability mappings
ROLE_CAPABILITIES: dict[str, set[str]] = {
    "OWNER": {"space:read", "space:write", "space:import", "space:admin"},
    "MEMBER": {"space:read", "space:write"},
    "VIEWER": {"space:read"},
}


def get_current_actor(session: Session, space_id: uuid.UUID | None = None) -> User:
    """
    Resolves the authenticated actor across PRP.
    - In development mode: Binds to the local bootstrapped development user, or
      resolves an explicitly provided test identity if the user exists in the database.
    - In proxy mode: Strictly validates server-side proxy secret (X-PRP-Proxy-Secret)
      and extracts verified claims (Remote-User/Remote-Subject/Remote-Email).
    Fails closed on missing, invalid, or forged identity claims.
    """
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).lower()
    is_production = app_env in ("production", "staging", "prod")
    configured_mode = os.getenv("PRP_AUTH_MODE", "").lower()

    # Rule 1: Fail closed if development mode is enabled in production/staging
    if is_production and configured_mode == "development":
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: Development authentication mode is strictly forbidden in '{app_env}' environment."
        )

    # Rule 1b: Fail closed if legacy email authentication is enabled in production/staging
    if is_production and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "0").lower() in ("1", "true", "yes"):
        raise RuntimeError(
            f"FATAL SECURITY REFUSAL: PRP_ALLOW_LEGACY_EMAIL_AUTH is strictly forbidden in '{app_env}' environment. "
            "Production authentication requires stable provider-issued subject identifiers."
        )

    # Rule 2: Determine operational auth mode.
    # Development mode must be explicitly configured and is forbidden in prod/staging.
    if configured_mode == "development" and not is_production:
        auth_mode = "development"
    else:
        auth_mode = "proxy"

    # Development Mode
    if auth_mode == "development":
        # Check local connection restriction
        remote_addr = request.remote_addr
        allow_remote_dev = os.getenv("PRP_ALLOW_REMOTE_DEV", "0").lower() in ("1", "true", "yes")
        if remote_addr and remote_addr not in ("127.0.0.1", "::1", "localhost") and not allow_remote_dev:
            abort(make_response(jsonify({"error": "Forbidden: Development auth mode is restricted to local connections."}), 403))

        remote_user = request.headers.get("Remote-User")
        if remote_user:
            remote_user_str = remote_user.strip()
            # 1. Try UUID lookup
            try:
                target_uuid = uuid.UUID(remote_user_str)
                stmt = select(User).where(User.id == target_uuid)
                if space_id is not None:
                    stmt = stmt.order_by((User.space_id == space_id).desc())
                user = session.execute(stmt).scalars().first()
                if user:
                    if space_id is not None and user.space_id != space_id and user.subject_id:
                        member_in_target = session.execute(
                            select(User).where(User.space_id == space_id, User.subject_id == user.subject_id)
                        ).scalar_one_or_none()
                        if member_in_target:
                            return member_in_target
                    return user
            except ValueError:
                pass

            # 2. Try subject_id lookup
            stmt = select(User).where(User.subject_id == remote_user_str)
            if space_id is not None:
                stmt = stmt.order_by((User.space_id == space_id).desc())
            user = session.execute(stmt).scalars().first()
            if user:
                return user

            # 3. Try email lookup
            stmt = select(User).where(User.email == remote_user_str)
            if space_id is not None:
                stmt = stmt.order_by((User.space_id == space_id).desc())
            user = session.execute(stmt).scalars().first()
            if user:
                return user

            # If an explicit identity was specified in dev mode but not found in space, fail closed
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
    import hmac

    proxy_secret = os.getenv("PRP_PROXY_SECRET")
    incoming_secret = request.headers.get("X-PRP-Proxy-Secret")

    if not proxy_secret or not incoming_secret or not hmac.compare_digest(incoming_secret, proxy_secret):
        abort(make_response(jsonify({"error": "Unauthorized: Invalid or missing proxy verification secret"}), 401))

    remote_subject = request.headers.get("Remote-Subject") or request.headers.get("X-Authentik-Uid")
    remote_user = request.headers.get("Remote-User") or request.headers.get("X-Authentik-Username")

    # If neither Remote-Subject nor Remote-User is provided, fail closed
    if not remote_subject and not remote_user:
        abort(make_response(jsonify({
            "error": "Unauthorized: Missing identity claim from proxy (Missing provider subject identifier). "
                     "Stable identity mapping requires Remote-Subject, X-Authentik-Uid, or Remote-User."
        }), 401))

    user = None

    # Case A: An explicit stable subject was provided via Remote-Subject
    if remote_subject:
        subj_str = remote_subject.strip()
        stmt = select(User).where(User.subject_id == subj_str)
        if space_id is not None:
            stmt = stmt.order_by((User.space_id == space_id).desc())
        user = session.execute(stmt).scalars().first()

        if not user:
            try:
                target_uuid = uuid.UUID(subj_str)
                stmt = select(User).where(User.id == target_uuid)
                if space_id is not None:
                    stmt = stmt.order_by((User.space_id == space_id).desc())
                user = session.execute(stmt).scalars().first()
                if user and space_id is not None and user.space_id != space_id and user.subject_id:
                    member_in_target = session.execute(
                        select(User).where(User.space_id == space_id, User.subject_id == user.subject_id)
                    ).scalar_one_or_none()
                    if member_in_target:
                        user = member_in_target
            except ValueError:
                pass

        # CRITICAL INVARIANT: If a stable subject was supplied and fails to match,
        # NEVER silently fall back to email (even if Remote-Email or Remote-User matches)!
        if not user:
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden."
            }), 401))

        return user

    # Case B: Remote-User is provided (without explicit Remote-Subject)
    if remote_user:
        remote_user_str = remote_user.strip()

        # 1. Match by stable provider subject_id
        stmt = select(User).where(User.subject_id == remote_user_str)
        if space_id is not None:
            stmt = stmt.order_by((User.space_id == space_id).desc())
        user = session.execute(stmt).scalars().first()

        # 2. Match by direct user UUID
        if not user:
            try:
                target_uuid = uuid.UUID(remote_user_str)
                stmt = select(User).where(User.id == target_uuid)
                if space_id is not None:
                    stmt = stmt.order_by((User.space_id == space_id).desc())
                user = session.execute(stmt).scalars().first()
                if user and space_id is not None and user.space_id != space_id and user.subject_id:
                    member_in_target = session.execute(
                        select(User).where(User.space_id == space_id, User.subject_id == user.subject_id)
                    ).scalar_one_or_none()
                    if member_in_target:
                        user = member_in_target
            except ValueError:
                pass

        # 3. If remote_user looks like an email address (backward compatibility only in non-production):
        if not user and "@" in remote_user_str:
            allow_legacy_email = (not is_production) and os.getenv("PRP_ALLOW_LEGACY_EMAIL_AUTH", "1").lower() in ("1", "true", "yes")
            if allow_legacy_email:
                stmt = select(User).where(User.email == remote_user_str)
                if space_id is not None:
                    stmt = stmt.order_by((User.space_id == space_id).desc())
                user = session.execute(stmt).scalars().first()

        # CRITICAL INVARIANT: If a subject identifier fails to match,
        # NEVER fall back to Remote-Email!
        if not user:
            abort(make_response(jsonify({
                "error": "Unauthorized: User not recognized (Subject identifier not recognized). "
                         "Silent fallback to email is strictly forbidden."
            }), 401))

        return user


def authorize_space_access(
    session: Session,
    space_id: uuid.UUID,
    required_capability: str = "space:read",
) -> tuple[User, Role]:
    """
    Enforces Space existence, active Space membership, and capability permissions.
    - Returns (User, Role) on success.
    - Returns 404 Not Found if Space does not exist OR if user is not a member of Space
      (strictly prevents leaking Space existence to unauthorized actors).
    - Returns 403 Forbidden if user lacks required capability.
    """
    # 1. Validate Space existence
    space = session.execute(
        select(Space).where(Space.id == space_id)
    ).scalar_one_or_none()
    if not space:
        abort(make_response(jsonify({"error": "Space not found"}), 404))

    # 2. Authenticate actor
    user = get_current_actor(session, space_id)

    # 3. Enforce strict Space membership without leaking other spaces
    if user.space_id != space_id:
        abort(make_response(jsonify({"error": "Space not found"}), 404))

    # 4. Enforce role capability permissions
    role = user.role or session.execute(
        select(Role).where(Role.id == user.role_id)
    ).scalar_one_or_none()

    if not role:
        abort(make_response(jsonify({"error": "Forbidden: User has no assigned role"}), 403))

    capabilities = ROLE_CAPABILITIES.get(role.name, set())
    if required_capability not in capabilities:
        abort(make_response(jsonify({"error": f"Forbidden: Role '{role.name}' does not have capability '{required_capability}'"}), 403))

    # Cache in request context
    g.current_user = user
    g.current_role = role

    return user, role


def get_actor_id(session: Session | None = None, space_id: uuid.UUID | None = None) -> uuid.UUID:
    """
    Retrieves the verified actor ID for the current request context.
    Guaranteed to correspond to a valid authenticated User row in the database.
    """
    if hasattr(g, "current_user") and g.current_user is not None:
        return g.current_user.id

    if session is None:
        from app.database import get_db_session
        session = get_db_session()

    user = get_current_actor(session, space_id)
    return user.id


@auth_bp.route("/api/auth/me", methods=["GET"])
def get_current_user_info():
    """
    Returns current authenticated actor identity and verified role.
    """
    from app.database import get_db_session
    session = get_db_session()

    space_id_str = request.args.get("space_id") or os.getenv("DEFAULT_SPACE_ID", "11111111-1111-1111-1111-111111111111")
    try:
        space_id = uuid.UUID(space_id_str)
    except ValueError:
        return jsonify({"error": "Invalid space_id format"}), 400

    user, role = authorize_space_access(session, space_id, required_capability="space:read")
    return jsonify({
        "actor_id": str(user.id),
        "email": user.email,
        "subject_id": user.subject_id,
        "role": role.name,
        "space_id": str(user.space_id),
        "capabilities": list(ROLE_CAPABILITIES.get(role.name, set())),
    }), 200
