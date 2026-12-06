from __future__ import annotations

import os
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import (
    LocalFilesystemStorage,
    StorageBackend,
    StorageObjectNotFoundError,
    StoragePathError,
    get_default_uploads_root,
    get_storage_backend,
)
from app.models.food import Recipe
from app.models.inventory import Container, Item
from app.models.media import VALID_IMAGE_ORIGINS, MediaAttachment
from app.models.tasks import RewardLedger, TaskDefinition
from app.schemas.media import MediaAttachmentOut
from app.services.event_service import emit_event

MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_INPUT_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
MAX_MAIN_DIMENSION = (1600, 1600)
THUMB_DIMENSION = (160, 160)
POINTS_ACTUAL_PHOTO = 3
POINTS_REPRESENTATIVE_IMAGE = 1

# Guard against decompression bombs
Image.MAX_IMAGE_PIXELS = 25_000_000


class MediaNotFoundError(LookupError):
    """Raised when media or target entity is not found in the active space (404)."""


class MediaValidationError(ValueError):
    """Raised when uploaded file or target payload violates validation rules (400)."""


class MediaTooLargeError(ValueError):
    """Raised when uploaded file exceeds MAX_IMAGE_UPLOAD_BYTES (413)."""


def get_uploads_root() -> Path:
    return get_default_uploads_root()


def resolve_safe_storage_path(relpath: str) -> Path:
    try:
        return LocalFilesystemStorage().resolve_path(relpath)
    except StoragePathError as exc:
        raise MediaValidationError(str(exc)) from exc


def read_media_bytes(relpath: str, storage: StorageBackend | None = None) -> bytes:
    backend = storage or get_storage_backend()
    try:
        return backend.get(relpath)
    except StoragePathError as exc:
        raise MediaValidationError(str(exc)) from exc
    except StorageObjectNotFoundError as exc:
        raise MediaNotFoundError("Media file missing on storage") from exc


def media_urls(space_id: uuid.UUID, media_id: uuid.UUID) -> dict[str, str]:
    base = f"/api/spaces/{space_id}/media/{media_id}"
    return {
        "content_url": f"{base}/content",
        "thumbnail_url": f"{base}/thumbnail",
    }


def to_media_out(att: MediaAttachment, *, points_awarded: int | None = None) -> MediaAttachmentOut:
    urls = media_urls(att.space_id, att.id)
    awarded = (
        points_awarded
        if points_awarded is not None
        else int(getattr(att, "_points_awarded", 0) or 0)
    )
    return MediaAttachmentOut(
        id=att.id,
        space_id=att.space_id,
        item_id=att.item_id,
        container_id=att.container_id,
        recipe_id=att.recipe_id,
        task_definition_id=att.task_definition_id,
        media_kind=att.media_kind,
        image_origin=att.image_origin or "ACTUAL_PHOTO",
        original_filename=att.original_filename,
        mime_type=att.mime_type,
        byte_size=att.byte_size,
        width=att.width,
        height=att.height,
        is_primary=att.is_primary,
        content_url=urls["content_url"],
        thumbnail_url=urls["thumbnail_url"] if att.thumb_relpath else None,
        source_provider=att.source_provider,
        source_url=att.source_url,
        source_author=att.source_author,
        source_license=att.source_license,
        source_license_url=att.source_license_url,
        source_attribution=att.source_attribution,
        points_awarded=awarded,
        created_at=att.created_at,
    )


def _validate_target_entity(
    session: Session,
    space_id: uuid.UUID,
    item_id: uuid.UUID | None,
    container_id: uuid.UUID | None,
    recipe_id: uuid.UUID | None,
    task_definition_id: uuid.UUID | None = None,
) -> tuple[str, uuid.UUID]:
    provided = [
        (kind, val)
        for kind, val in (
            ("item", item_id),
            ("container", container_id),
            ("recipe", recipe_id),
            ("task_definition", task_definition_id),
        )
        if val is not None
    ]
    if len(provided) != 1:
        raise MediaValidationError(
            "Exactly one target (item_id, container_id, recipe_id, or task_definition_id) must be provided"
        )

    target_kind, target_id = provided[0]
    if target_kind == "item":
        exists = session.execute(
            select(Item.id).where(Item.id == target_id, Item.space_id == space_id)
        ).scalar_one_or_none()
        if not exists:
            raise MediaNotFoundError("Item not found in this space")
    elif target_kind == "container":
        exists = session.execute(
            select(Container.id).where(Container.id == target_id, Container.space_id == space_id)
        ).scalar_one_or_none()
        if not exists:
            raise MediaNotFoundError("Container not found in this space")
    elif target_kind == "recipe":
        exists = session.execute(
            select(Recipe.id).where(Recipe.id == target_id, Recipe.space_id == space_id)
        ).scalar_one_or_none()
        if not exists:
            raise MediaNotFoundError("Recipe not found in this space")
    else:
        exists = session.execute(
            select(TaskDefinition.id).where(
                TaskDefinition.id == target_id, TaskDefinition.space_id == space_id
            )
        ).scalar_one_or_none()
        if not exists:
            raise MediaNotFoundError("Task definition not found in this space")

    return target_kind, target_id


def _encode_clean_webp_variants(raw_bytes: bytes) -> tuple[bytes, bytes, int, int]:
    """
    Validates raw image bytes with Pillow, applies EXIF orientation, strips all EXIF/GPS metadata,
    and returns (main_webp_bytes, thumb_webp_bytes, width, height).
    """
    try:
        with Image.open(BytesIO(raw_bytes)) as opened:
            fmt = (opened.format or "").upper()
            if fmt not in ALLOWED_INPUT_FORMATS:
                raise MediaValidationError(
                    f"Unsupported image format '{fmt or 'UNKNOWN'}'. Allowed: JPEG, PNG, WEBP, GIF."
                )
            opened.load()
            oriented = ImageOps.exif_transpose(opened)
            has_alpha = oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            )
            target_mode = "RGBA" if has_alpha else "RGB"
            converted = oriented.convert(target_mode)
            # Copy pixel data into a clean Image so zero EXIF/GPS/comment metadata survives
            clean_img = Image.frombytes(target_mode, converted.size, converted.tobytes())
    except MediaValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise MediaValidationError(f"Invalid or corrupted image file: {exc}") from exc

    main_img = clean_img.copy()
    main_img.thumbnail(MAX_MAIN_DIMENSION, Image.Resampling.LANCZOS)
    main_buf = BytesIO()
    main_img.save(main_buf, format="WEBP", quality=82, method=4)
    main_bytes = main_buf.getvalue()
    main_w, main_h = main_img.size

    thumb_img = ImageOps.fit(clean_img, THUMB_DIMENSION, Image.Resampling.LANCZOS)
    thumb_buf = BytesIO()
    thumb_img.save(thumb_buf, format="WEBP", quality=78, method=4)
    thumb_bytes = thumb_buf.getvalue()

    return main_bytes, thumb_bytes, main_w, main_h


def _entity_filter_column(att: MediaAttachment):
    if att.item_id is not None:
        return MediaAttachment.item_id == att.item_id
    if att.container_id is not None:
        return MediaAttachment.container_id == att.container_id
    if att.recipe_id is not None:
        return MediaAttachment.recipe_id == att.recipe_id
    return MediaAttachment.task_definition_id == att.task_definition_id


def _clean_optional_str(val: str | None, max_len: int) -> str | None:
    if not val or not isinstance(val, str):
        return None
    cleaned = val.strip()
    return cleaned[:max_len] if cleaned else None


def _award_media_points(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    image_origin: str,
) -> int:
    from app.services.tasks.common import TaskValidationError, resolve_active_participation_profile

    try:
        profile = resolve_active_participation_profile(session, space_id, membership_id=actor_id)
    except TaskValidationError:
        return 0

    points = (
        POINTS_ACTUAL_PHOTO if image_origin == "ACTUAL_PHOTO" else POINTS_REPRESENTATIVE_IMAGE
    )
    reason = "Photo added" if image_origin == "ACTUAL_PHOTO" else "Representative image added"
    ledger_row = RewardLedger(
        id=uuid.uuid4(),
        space_id=space_id,
        member_profile_id=profile.id,
        instance_id=None,
        points_delta=points,
        reason_code="MEDIA_ADDED",
        reason=reason,
    )
    session.add(ledger_row)
    session.flush()
    return points


def create_image_attachment(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    raw_bytes: bytes,
    filename: str | None = None,
    item_id: uuid.UUID | None = None,
    container_id: uuid.UUID | None = None,
    recipe_id: uuid.UUID | None = None,
    task_definition_id: uuid.UUID | None = None,
    make_primary: bool | None = None,
    image_origin: str = "ACTUAL_PHOTO",
    source_provider: str | None = None,
    source_url: str | None = None,
    source_author: str | None = None,
    source_license: str | None = None,
    source_license_url: str | None = None,
    source_attribution: str | None = None,
    storage: StorageBackend | None = None,
) -> MediaAttachment:
    if not raw_bytes:
        raise MediaValidationError("Uploaded image file is empty")
    if len(raw_bytes) > MAX_IMAGE_UPLOAD_BYTES:
        raise MediaTooLargeError("Image exceeds maximum allowed size (10 MB)")

    normalized_origin = (image_origin or "ACTUAL_PHOTO").strip().upper()
    if normalized_origin not in VALID_IMAGE_ORIGINS:
        raise MediaValidationError(
            f"Invalid image_origin '{image_origin}'. Allowed: {sorted(VALID_IMAGE_ORIGINS)}"
        )

    target_kind, target_id = _validate_target_entity(
        session,
        space_id,
        item_id=item_id,
        container_id=container_id,
        recipe_id=recipe_id,
        task_definition_id=task_definition_id,
    )

    main_bytes, thumb_bytes, width, height = _encode_clean_webp_variants(raw_bytes)

    media_id = uuid.uuid4()
    space_rel = f"{space_id}"
    main_relpath = f"{space_rel}/{media_id}.webp"
    thumb_relpath = f"{space_rel}/{media_id}_thumb.webp"

    backend = storage or get_storage_backend()

    existing_stmt = select(MediaAttachment).where(
        MediaAttachment.space_id == space_id,
        MediaAttachment.media_kind == "IMAGE",
    )
    if item_id is not None:
        existing_stmt = existing_stmt.where(MediaAttachment.item_id == item_id)
    elif container_id is not None:
        existing_stmt = existing_stmt.where(MediaAttachment.container_id == container_id)
    elif recipe_id is not None:
        existing_stmt = existing_stmt.where(MediaAttachment.recipe_id == recipe_id)
    else:
        existing_stmt = existing_stmt.where(
            MediaAttachment.task_definition_id == task_definition_id
        )

    existing_rows = list(session.execute(existing_stmt).scalars().all())
    should_be_primary = True if make_primary is True or len(existing_rows) == 0 else False

    try:
        backend.put(main_relpath, main_bytes, content_type="image/webp")
        try:
            backend.put(thumb_relpath, thumb_bytes, content_type="image/webp")
        except Exception:
            try:
                backend.delete(main_relpath)
            except Exception:
                pass
            raise
    except StoragePathError as exc:
        raise MediaValidationError(str(exc)) from exc

    if should_be_primary and existing_rows:
        for row in existing_rows:
            row.is_primary = False

    import re

    clean_filename = re.split(r"[/\\]", (filename or "").strip())[-1][:255] or None
    att = MediaAttachment(
        id=media_id,
        space_id=space_id,
        item_id=item_id,
        container_id=container_id,
        recipe_id=recipe_id,
        task_definition_id=task_definition_id,
        media_kind="IMAGE",
        image_origin=normalized_origin,
        original_filename=clean_filename,
        mime_type="image/webp",
        byte_size=len(main_bytes),
        width=width,
        height=height,
        storage_relpath=main_relpath,
        thumb_relpath=thumb_relpath,
        is_primary=should_be_primary,
        source_provider=_clean_optional_str(source_provider, 40),
        source_url=_clean_optional_str(source_url, 1000),
        source_author=_clean_optional_str(source_author, 255),
        source_license=_clean_optional_str(source_license, 120),
        source_license_url=_clean_optional_str(source_license_url, 1000),
        source_attribution=_clean_optional_str(source_attribution, 500),
        uploaded_by=actor_id,
    )
    try:
        session.add(att)
        session.flush()

        points_awarded = _award_media_points(session, space_id, actor_id, normalized_origin)
        setattr(att, "_points_awarded", points_awarded)

        emit_event(
            session=session,
            space_id=space_id,
            actor_id=actor_id,
            event_type="MEDIA_UPLOADED",
            payload={
                "media_id": str(att.id),
                "target_type": target_kind,
                "target_id": str(target_id),
                "item_id": str(item_id) if item_id else None,
                "container_id": str(container_id) if container_id else None,
                "recipe_id": str(recipe_id) if recipe_id else None,
                "task_definition_id": str(task_definition_id) if task_definition_id else None,
                "image_origin": normalized_origin,
                "source_provider": att.source_provider,
                "byte_size": att.byte_size,
                "width": width,
                "height": height,
                "points_awarded": points_awarded,
                "has_original_filename": bool(clean_filename),
            },
        )
    except Exception:
        for rel in (main_relpath, thumb_relpath):
            try:
                backend.delete(rel)
            except Exception:
                pass
        raise
    return att


def import_remote_image_attachment(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    selection_token: str,
    *,
    item_id: uuid.UUID | None = None,
    container_id: uuid.UUID | None = None,
    recipe_id: uuid.UUID | None = None,
    task_definition_id: uuid.UUID | None = None,
    make_primary: bool | None = None,
    storage: StorageBackend | None = None,
) -> MediaAttachment:
    """
    Validates target entity, verifies signed candidate token for `space_id`, downloads
    the remote image safely via `outbound_http`, and persists it as a REPRESENTATIVE
    WebP attachment through `create_image_attachment`.
    """
    from app.core.outbound_http import RemotePayloadTooLargeError
    from app.services.image_search_service import (
        ImageSearchValidationError,
        fetch_candidate_image_payload,
    )

    # Validate target entity in this space BEFORE any outbound network request
    _validate_target_entity(
        session,
        space_id,
        item_id=item_id,
        container_id=container_id,
        recipe_id=recipe_id,
        task_definition_id=task_definition_id,
    )

    try:
        raw_bytes, provenance = fetch_candidate_image_payload(space_id, selection_token)
    except RemotePayloadTooLargeError as exc:
        raise MediaTooLargeError(str(exc)) from None
    except ImageSearchValidationError as exc:
        raise MediaValidationError(str(exc)) from None

    title_hint = provenance.get("title") or "representative"
    safe_name = f"{str(title_hint)[:80]}.img"

    return create_image_attachment(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        raw_bytes=raw_bytes,
        filename=safe_name,
        item_id=item_id,
        container_id=container_id,
        recipe_id=recipe_id,
        task_definition_id=task_definition_id,
        make_primary=make_primary,
        image_origin="REPRESENTATIVE",
        source_provider=provenance.get("source_provider"),
        source_url=provenance.get("source_url"),
        source_author=provenance.get("source_author"),
        source_license=provenance.get("source_license"),
        source_license_url=provenance.get("source_license_url"),
        source_attribution=provenance.get("source_attribution"),
        storage=storage,
    )


def list_entity_media(
    session: Session,
    space_id: uuid.UUID,
    item_id: uuid.UUID | None = None,
    container_id: uuid.UUID | None = None,
    recipe_id: uuid.UUID | None = None,
    task_definition_id: uuid.UUID | None = None,
) -> list[MediaAttachment]:
    stmt = select(MediaAttachment).where(MediaAttachment.space_id == space_id)
    if item_id is not None:
        stmt = stmt.where(MediaAttachment.item_id == item_id)
    if container_id is not None:
        stmt = stmt.where(MediaAttachment.container_id == container_id)
    if recipe_id is not None:
        stmt = stmt.where(MediaAttachment.recipe_id == recipe_id)
    if task_definition_id is not None:
        stmt = stmt.where(MediaAttachment.task_definition_id == task_definition_id)
    stmt = stmt.order_by(MediaAttachment.is_primary.desc(), MediaAttachment.created_at.desc())
    return list(session.execute(stmt).scalars().all())


def get_media_or_404(
    session: Session,
    space_id: uuid.UUID,
    media_id: uuid.UUID,
) -> MediaAttachment:
    att = session.execute(
        select(MediaAttachment).where(
            MediaAttachment.id == media_id,
            MediaAttachment.space_id == space_id,
        )
    ).scalar_one_or_none()
    if not att:
        raise MediaNotFoundError("Media attachment not found in this space")
    return att


def set_primary_media(
    session: Session,
    space_id: uuid.UUID,
    media_id: uuid.UUID,
) -> MediaAttachment:
    att = get_media_or_404(session, space_id, media_id)
    siblings = session.execute(
        select(MediaAttachment).where(
            MediaAttachment.space_id == space_id,
            _entity_filter_column(att),
        )
    ).scalars().all()
    for row in siblings:
        row.is_primary = row.id == att.id
    session.flush()
    return att


def delete_media_attachment(
    session: Session,
    space_id: uuid.UUID,
    actor_id: uuid.UUID,
    media_id: uuid.UUID,
    storage: StorageBackend | None = None,
) -> None:
    att = get_media_or_404(session, space_id, media_id)
    was_primary = att.is_primary
    main_rel = att.storage_relpath
    thumb_rel = att.thumb_relpath
    item_id = att.item_id
    container_id = att.container_id
    recipe_id = att.recipe_id
    task_definition_id = att.task_definition_id
    filter_col = _entity_filter_column(att)

    session.delete(att)
    session.flush()

    if was_primary:
        replacement = session.execute(
            select(MediaAttachment)
            .where(MediaAttachment.space_id == space_id, filter_col)
            .order_by(MediaAttachment.created_at.desc())
        ).scalars().first()
        if replacement:
            replacement.is_primary = True
            session.flush()

    emit_event(
        session=session,
        space_id=space_id,
        actor_id=actor_id,
        event_type="MEDIA_DELETED",
        payload={
            "media_id": str(media_id),
            "item_id": str(item_id) if item_id else None,
            "container_id": str(container_id) if container_id else None,
            "recipe_id": str(recipe_id) if recipe_id else None,
            "task_definition_id": str(task_definition_id) if task_definition_id else None,
        },
    )

    backend = storage or get_storage_backend()
    schedule_post_commit_storage_delete(session, backend, [main_rel, thumb_rel])


def schedule_post_commit_storage_delete(
    session: Session,
    backend: StorageBackend,
    relpaths: Iterable[str | None],
) -> None:
    """
    Defers physical storage file deletion until AFTER `session.commit()` succeeds (`DISC-012`),
    preventing dangling DB rows if a transaction rolls back.
    """
    from sqlalchemy import event as sa_event

    paths = [p for p in relpaths if p]
    if not paths:
        return

    pending: list[tuple[StorageBackend, str]] = session.info.setdefault("pending_storage_deletes", [])
    for p in paths:
        pending.append((backend, p))

    if not session.info.get("_storage_delete_hooks_installed"):
        session.info["_storage_delete_hooks_installed"] = True

        def _on_after_commit(sess: Session) -> None:
            items = sess.info.pop("pending_storage_deletes", [])
            for b, rel in items:
                try:
                    b.delete(rel)
                except (OSError, StoragePathError):
                    pass

        def _on_after_rollback(sess: Session) -> None:
            sess.info.pop("pending_storage_deletes", None)

        sa_event.listen(session, "after_commit", _on_after_commit)
        sa_event.listen(session, "after_rollback", _on_after_rollback)


def build_primary_media_maps(
    session: Session,
    space_id: uuid.UUID,
    item_ids: Iterable[uuid.UUID] = (),
    container_ids: Iterable[uuid.UUID] = (),
    recipe_ids: Iterable[uuid.UUID] = (),
    task_definition_ids: Iterable[uuid.UUID] = (),
) -> dict[str, dict[uuid.UUID, dict[str, Any]]]:
    item_id_set = {x for x in item_ids if x is not None}
    container_id_set = {x for x in container_ids if x is not None}
    recipe_id_set = {x for x in recipe_ids if x is not None}
    task_def_id_set = {x for x in task_definition_ids if x is not None}

    result: dict[str, dict[uuid.UUID, dict[str, Any]]] = {
        "items": {},
        "containers": {},
        "recipes": {},
        "task_definitions": {},
    }
    if not (item_id_set or container_id_set or recipe_id_set or task_def_id_set):
        return result

    from sqlalchemy import or_

    conditions = []
    if item_id_set:
        conditions.append(MediaAttachment.item_id.in_(item_id_set))
    if container_id_set:
        conditions.append(MediaAttachment.container_id.in_(container_id_set))
    if recipe_id_set:
        conditions.append(MediaAttachment.recipe_id.in_(recipe_id_set))
    if task_def_id_set:
        conditions.append(MediaAttachment.task_definition_id.in_(task_def_id_set))

    rows = (
        session.execute(
            select(MediaAttachment)
            .where(
                MediaAttachment.space_id == space_id,
                MediaAttachment.media_kind == "IMAGE",
                or_(*conditions),
            )
            .order_by(MediaAttachment.is_primary.desc(), MediaAttachment.created_at.desc())
        )
        .scalars()
        .all()
    )

    for att in rows:
        urls = media_urls(space_id, att.id)
        info = {
            "primary_media_id": att.id,
            "thumbnail_url": urls["thumbnail_url"] if att.thumb_relpath else urls["content_url"],
            "image_url": urls["content_url"],
            "primary_media_origin": att.image_origin or "ACTUAL_PHOTO",
        }
        if att.item_id and att.item_id not in result["items"]:
            result["items"][att.item_id] = info
        if att.container_id and att.container_id not in result["containers"]:
            result["containers"][att.container_id] = info
        if att.recipe_id and att.recipe_id not in result["recipes"]:
            result["recipes"][att.recipe_id] = info
        if att.task_definition_id and att.task_definition_id not in result["task_definitions"]:
            result["task_definitions"][att.task_definition_id] = info

    return result
