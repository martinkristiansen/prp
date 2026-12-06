from __future__ import annotations

from io import BytesIO
import uuid

from flask import Blueprint, jsonify, make_response, request, send_file
from sqlalchemy import select

from app.core.authorization import authorize_space_access
from app.core.module_registry import module_for_item_domain, require_any_module_enabled, require_module_enabled
from app.database import get_db_session
from app.models.inventory import Item
from app.services.media_service import (
    MediaNotFoundError,
    MediaTooLargeError,
    MediaValidationError,
    create_image_attachment,
    delete_media_attachment,
    get_media_or_404,
    list_entity_media,
    read_media_bytes,
    set_primary_media,
    to_media_out,
)

media_bp = Blueprint("media", __name__)


def _parse_optional_uuid(raw: str | None, field_name: str) -> uuid.UUID | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError as exc:
        raise MediaValidationError(f"Invalid UUID for {field_name}") from exc


def _send_webp_response(relpath: str):
    try:
        data = read_media_bytes(relpath)
    except MediaNotFoundError:
        return jsonify({"error": "Media file missing on storage"}), 404
    except MediaValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    resp = make_response(send_file(BytesIO(data), mimetype="image/webp"))
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Security-Policy"] = "default-src 'none'"
    resp.headers["Cache-Control"] = "private, max-age=86400"
    return resp


def _enforce_media_target_module(
    session,
    space_id: uuid.UUID,
    *,
    item_id: uuid.UUID | None = None,
    container_id: uuid.UUID | None = None,
    recipe_id: uuid.UUID | None = None,
) -> None:
    """Enforces target domain module activation for media endpoints (DISC-006)."""
    if recipe_id is not None:
        require_module_enabled(space_id, "food", session=session)
    if item_id is not None:
        item_domain = session.execute(
            select(Item.domain).where(Item.id == item_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if item_domain is not None:
            require_module_enabled(space_id, module_for_item_domain(item_domain), session=session)
    if container_id is not None:
        require_any_module_enabled(space_id, ("inventory", "food"), primary_module="inventory", session=session)


@media_bp.route("/api/spaces/<uuid:space_id>/media", methods=["POST"])
def upload_media(space_id: uuid.UUID):
    """
    Upload and process an image attachment (JPEG/PNG/WEBP/GIF -> EXIF-stripped WebP + thumbnail)
    attached to an item, container, or recipe within the space.
    Requires 'space:write' capability.
    """
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")

    uploaded = request.files.get("file")
    if uploaded is None:
        return jsonify({"error": "Missing multipart 'file' field"}), 400

    try:
        item_id = _parse_optional_uuid(request.form.get("item_id"), "item_id")
        container_id = _parse_optional_uuid(request.form.get("container_id"), "container_id")
        recipe_id = _parse_optional_uuid(request.form.get("recipe_id"), "recipe_id")
        _enforce_media_target_module(
            session, space_id, item_id=item_id, container_id=container_id, recipe_id=recipe_id
        )
        make_primary_raw = (request.form.get("make_primary") or "").strip().lower()
        make_primary = True if make_primary_raw in ("1", "true", "yes") else None

        raw_bytes = uploaded.read()
        att = create_image_attachment(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            raw_bytes=raw_bytes,
            filename=uploaded.filename,
            item_id=item_id,
            container_id=container_id,
            recipe_id=recipe_id,
            make_primary=make_primary,
        )
        out = to_media_out(att).model_dump(mode="json")
        session.commit()
        return jsonify(out), 201
    except MediaTooLargeError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 413
    except MediaNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except MediaValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@media_bp.route("/api/spaces/<uuid:space_id>/media", methods=["GET"])
def list_media(space_id: uuid.UUID):
    """
    List media attachments for an item, container, or recipe within the active space.
    Requires 'space:read' capability.
    """
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")

    try:
        item_id = _parse_optional_uuid(request.args.get("item_id"), "item_id")
        container_id = _parse_optional_uuid(request.args.get("container_id"), "container_id")
        recipe_id = _parse_optional_uuid(request.args.get("recipe_id"), "recipe_id")
    except MediaValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    _enforce_media_target_module(
        session, space_id, item_id=item_id, container_id=container_id, recipe_id=recipe_id
    )

    rows = list_entity_media(
        session=session,
        space_id=space_id,
        item_id=item_id,
        container_id=container_id,
        recipe_id=recipe_id,
    )
    return jsonify([to_media_out(r).model_dump(mode="json") for r in rows]), 200


@media_bp.route("/api/spaces/<uuid:space_id>/media/<uuid:media_id>/content", methods=["GET"])
def get_media_content(space_id: uuid.UUID, media_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    try:
        att = get_media_or_404(session, space_id, media_id)
        return _send_webp_response(att.storage_relpath)
    except MediaNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404


@media_bp.route("/api/spaces/<uuid:space_id>/media/<uuid:media_id>/thumbnail", methods=["GET"])
def get_media_thumbnail(space_id: uuid.UUID, media_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read")
    try:
        att = get_media_or_404(session, space_id, media_id)
        return _send_webp_response(att.thumb_relpath or att.storage_relpath)
    except MediaNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404


@media_bp.route("/api/spaces/<uuid:space_id>/media/<uuid:media_id>/primary", methods=["PATCH"])
def mark_primary_media(space_id: uuid.UUID, media_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:write")
    try:
        existing = get_media_or_404(session, space_id, media_id)
        _enforce_media_target_module(
            session,
            space_id,
            item_id=existing.item_id,
            container_id=existing.container_id,
            recipe_id=existing.recipe_id,
        )
        att = set_primary_media(session, space_id, media_id)
        out = to_media_out(att).model_dump(mode="json")
        session.commit()
        return jsonify(out), 200
    except MediaNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except Exception:
        session.rollback()
        raise


@media_bp.route("/api/spaces/<uuid:space_id>/media/<uuid:media_id>", methods=["DELETE"])
def remove_media(space_id: uuid.UUID, media_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write")
    try:
        existing = get_media_or_404(session, space_id, media_id)
        _enforce_media_target_module(
            session,
            space_id,
            item_id=existing.item_id,
            container_id=existing.container_id,
            recipe_id=existing.recipe_id,
        )
        delete_media_attachment(session, space_id, user.id, media_id)
        session.commit()
        return jsonify({"deleted": True, "id": str(media_id)}), 200
    except MediaNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except Exception:
        session.rollback()
        raise
