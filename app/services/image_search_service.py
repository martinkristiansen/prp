"""
Optional server-side representative image search provider layer (PRP-CAP-040).

Design principles:
- Narrow, provider-agnostic protocol (`ImageSearchProvider`) — NOT a general integration framework (ADR-0001).
- Disabled by default unless `PRP_IMAGE_SEARCH_PROVIDER` is explicitly configured server-side.
- API credentials stay strictly server-side and are never returned to clients.
- Each search result receives a short-lived HMAC-signed `selection_token` bound to `space_id`,
  preventing arbitrary client URL injection (SSRF) and license/provenance spoofing on import.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

from app.core.outbound_http import (
    OutboundHttpError,
    RemotePayloadTooLargeError,
    UnsafeRemoteUrlError,
    fetch_public_bytes,
    fetch_public_json,
)
from app.schemas.media import (
    ImageSearchCandidateOut,
    ImageSearchConfigOut,
    ImageSearchResponseOut,
)

MAX_PREVIEW_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MB (aligned with media_service)
SELECTION_TOKEN_TTL_SECONDS = 15 * 60  # 15 minutes
ALLOWED_RASTER_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}

_PROCESS_FALLBACK_SECRET = secrets.token_bytes(32)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class ImageSearchError(RuntimeError):
    """Base error for image search operations."""


class ImageSearchDisabledError(ImageSearchError):
    """Raised when external image search is not configured or missing credentials (503)."""


class ImageSearchValidationError(ImageSearchError, ValueError):
    """Raised when search query or selection token is invalid (400)."""


class ImageSearchUpstreamError(ImageSearchError):
    """Raised when the external image search provider fails (502)."""


@dataclass(frozen=True)
class ImageSearchCandidate:
    provider: str
    title: str | None
    thumbnail_url: str
    image_url: str
    width: int | None = None
    height: int | None = None
    source_url: str | None = None
    author: str | None = None
    license: str | None = None
    license_url: str | None = None
    attribution: str | None = None


class ImageSearchProvider(Protocol):
    provider_id: str

    def is_configured(self) -> bool: ...

    def search(self, query: str, *, limit: int = 12, page: int = 1) -> list[ImageSearchCandidate]: ...


def _strip_html(raw: str | None, max_len: int = 255) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = html.unescape(_HTML_TAG_RE.sub("", raw))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    return cleaned[:max_len]


def _default_user_agent() -> str:
    return (
        os.getenv("PRP_IMAGE_SEARCH_USER_AGENT", "").strip()
        or "PersonalResourcePlanner/0.1 (self-hosted; representative image picker)"
    )


class WikimediaCommonsProvider:
    provider_id = "wikimedia"
    API_URL = "https://commons.wikimedia.org/w/api.php"

    def is_configured(self) -> bool:
        return True

    def search(self, query: str, *, limit: int = 12, page: int = 1) -> list[ImageSearchCandidate]:
        clamped_limit = max(1, min(int(limit), 20))
        offset = max(0, (max(1, int(page)) - 1) * clamped_limit)
        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{query} filetype:bitmap",
            "gsrlimit": str(clamped_limit),
            "gsroffset": str(offset),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "400",
            "format": "json",
        }
        headers = {
            "Accept": "application/json",
            "User-Agent": _default_user_agent(),
        }
        try:
            data = fetch_public_json(self.API_URL, params=params, headers=headers)
        except OutboundHttpError as exc:
            raise ImageSearchUpstreamError(f"Wikimedia Commons search failed: {exc}") from None

        pages = (data or {}).get("query", {}).get("pages", {})
        if not isinstance(pages, dict):
            return []

        ordered = sorted(pages.values(), key=lambda p: p.get("index", 999999))
        results: list[ImageSearchCandidate] = []
        for page_obj in ordered:
            infos = page_obj.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = (info.get("mime") or "").lower()
            if mime not in ALLOWED_RASTER_MIMES:
                continue
            image_url = info.get("url")
            thumb_url = info.get("thumburl") or image_url
            if not image_url or not str(image_url).startswith("https://"):
                continue
            if not thumb_url or not str(thumb_url).startswith("https://"):
                thumb_url = image_url

            ext = info.get("extmetadata") or {}
            author = _strip_html((ext.get("Artist") or {}).get("value"), 255)
            license_name = _strip_html((ext.get("LicenseShortName") or {}).get("value"), 120)
            license_url_raw = _strip_html((ext.get("LicenseUrl") or {}).get("value"), 1000)
            license_url = (
                license_url_raw
                if license_url_raw and license_url_raw.startswith("https://")
                else None
            )
            attribution = _strip_html((ext.get("Attribution") or {}).get("value"), 500)
            if not attribution:
                parts = [p for p in (author, license_name, "Wikimedia Commons") if p]
                attribution = " · ".join(parts)[:500] if parts else "Wikimedia Commons"

            raw_title = (page_obj.get("title") or "").strip()
            if raw_title.lower().startswith("file:"):
                raw_title = raw_title[5:]
            title = _strip_html(raw_title.rsplit(".", 1)[0].replace("_", " "), 200)

            source_url = info.get("descriptionurl")
            if source_url and not str(source_url).startswith("https://"):
                source_url = None

            results.append(
                ImageSearchCandidate(
                    provider=self.provider_id,
                    title=title,
                    thumbnail_url=str(thumb_url),
                    image_url=str(image_url),
                    width=info.get("width") if isinstance(info.get("width"), int) else None,
                    height=info.get("height") if isinstance(info.get("height"), int) else None,
                    source_url=str(source_url) if source_url else None,
                    author=author,
                    license=license_name,
                    license_url=license_url,
                    attribution=attribution,
                )
            )
        return results


class BraveImageSearchProvider:
    provider_id = "brave"
    API_URL = "https://api.search.brave.com/res/v1/images/search"

    def _api_key(self) -> str:
        return os.getenv("PRP_BRAVE_SEARCH_API_KEY", "").strip()

    def is_configured(self) -> bool:
        return bool(self._api_key())

    def search(self, query: str, *, limit: int = 12, page: int = 1) -> list[ImageSearchCandidate]:
        api_key = self._api_key()
        if not api_key:
            raise ImageSearchDisabledError("Brave image search API key is not configured.")

        clamped_limit = max(1, min(int(limit), 20))
        params = {
            "q": query,
            "count": str(clamped_limit),
            "safesearch": "strict",
        }
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": api_key,
            "User-Agent": _default_user_agent(),
        }
        try:
            data = fetch_public_json(self.API_URL, params=params, headers=headers)
        except OutboundHttpError as exc:
            # Never echo credentials in error messages
            safe_msg = str(exc).replace(api_key, "[REDACTED]")
            raise ImageSearchUpstreamError(f"Brave image search failed: {safe_msg}") from None

        raw_results = (data or {}).get("results") or []
        if not isinstance(raw_results, list):
            return []

        results: list[ImageSearchCandidate] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            props = item.get("properties") or {}
            thumb_obj = item.get("thumbnail") or {}

            image_url = props.get("url") or item.get("url")
            thumb_url = thumb_obj.get("src") or image_url
            if not image_url or not str(image_url).startswith("https://"):
                continue
            if not thumb_url or not str(thumb_url).startswith("https://"):
                thumb_url = image_url

            source_url = item.get("url")
            if source_url and not str(source_url).startswith("https://"):
                source_url = None

            source_domain = _strip_html(item.get("source"), 255)
            title = _strip_html(item.get("title"), 200)
            attribution = (
                f"{source_domain} (via Brave Search)"[:500]
                if source_domain
                else "Brave Search"
            )

            results.append(
                ImageSearchCandidate(
                    provider=self.provider_id,
                    title=title,
                    thumbnail_url=str(thumb_url),
                    image_url=str(image_url),
                    width=props.get("width") if isinstance(props.get("width"), int) else None,
                    height=props.get("height") if isinstance(props.get("height"), int) else None,
                    source_url=str(source_url) if source_url else None,
                    author=source_domain,
                    license=None,
                    license_url=None,
                    attribution=attribution,
                )
            )
        return results


_PROVIDERS: dict[str, ImageSearchProvider] = {
    "wikimedia": WikimediaCommonsProvider(),
    "brave": BraveImageSearchProvider(),
}


def get_image_search_config() -> ImageSearchConfigOut:
    provider_name = os.getenv("PRP_IMAGE_SEARCH_PROVIDER", "").strip().lower()
    if not provider_name:
        return ImageSearchConfigOut(enabled=False, provider=None, missing_credentials=False)
    provider = _PROVIDERS.get(provider_name)
    if provider is None:
        return ImageSearchConfigOut(enabled=False, provider=None, missing_credentials=False)
    if not provider.is_configured():
        return ImageSearchConfigOut(enabled=False, provider=provider.provider_id, missing_credentials=True)
    return ImageSearchConfigOut(enabled=True, provider=provider.provider_id, missing_credentials=False)


def get_active_provider() -> ImageSearchProvider:
    cfg = get_image_search_config()
    if not cfg.enabled or not cfg.provider:
        if cfg.missing_credentials and cfg.provider:
            raise ImageSearchDisabledError(
                f"External image search provider '{cfg.provider}' is selected, "
                "but server-side API credentials are missing."
            )
        raise ImageSearchDisabledError("External image search is disabled on this server.")
    return _PROVIDERS[cfg.provider]


def _signing_secret() -> bytes:
    env_secret = (
        os.getenv("PRP_IMAGE_SEARCH_SIGNING_SECRET", "").strip()
        or os.getenv("PRP_PROXY_SECRET", "").strip()
    )
    if env_secret:
        return hashlib.sha256(f"prp-image-search:{env_secret}".encode("utf-8")).digest()
    return _PROCESS_FALLBACK_SECRET


def issue_selection_token(space_id: uuid.UUID, candidate: ImageSearchCandidate) -> str:
    payload = {
        "sid": str(space_id),
        "p": candidate.provider,
        "img": candidate.image_url,
        "th": candidate.thumbnail_url,
        "t": candidate.title,
        "su": candidate.source_url,
        "au": candidate.author,
        "lic": candidate.license,
        "lu": candidate.license_url,
        "at": candidate.attribution,
        "exp": int(time.time()) + SELECTION_TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_secret(), b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64}.{sig_b64}"


def verify_selection_token(token: str, expected_space_id: uuid.UUID) -> dict[str, Any]:
    if not token or not isinstance(token, str) or "." not in token:
        raise ImageSearchValidationError("Invalid image selection token.")
    parts = token.split(".", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ImageSearchValidationError("Malformed image selection token.")

    b64, sig_b64 = parts
    expected_sig = hmac.new(_signing_secret(), b64.encode("ascii"), hashlib.sha256).digest()
    expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
    if not hmac.compare_digest(sig_b64, expected_sig_b64):
        raise ImageSearchValidationError("Image selection token signature verification failed.")

    padded = b64 + ("=" * (-len(b64) % 4))
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        raise ImageSearchValidationError("Could not decode image selection token.") from None

    if not isinstance(payload, dict):
        raise ImageSearchValidationError("Invalid image selection token payload.")

    if payload.get("sid") != str(expected_space_id):
        raise ImageSearchValidationError("Image selection token does not belong to this space.")

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise ImageSearchValidationError("Image selection token has expired. Please search again.")

    if not payload.get("img") or not str(payload["img"]).startswith("https://"):
        raise ImageSearchValidationError("Invalid image URL in selection token.")

    return payload


def search_images(
    space_id: uuid.UUID,
    query: str,
    *,
    limit: int = 12,
    page: int = 1,
) -> ImageSearchResponseOut:
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ImageSearchValidationError("Search query cannot be empty.")
    if len(cleaned_query) > 200:
        raise ImageSearchValidationError("Search query must be 200 characters or fewer.")

    provider = get_active_provider()
    candidates = provider.search(cleaned_query, limit=limit, page=page)

    out_items: list[ImageSearchCandidateOut] = []
    for cand in candidates:
        token = issue_selection_token(space_id, cand)
        preview_url = f"/api/spaces/{space_id}/media/image-search/preview?token={quote(token, safe='')}"
        out_items.append(
            ImageSearchCandidateOut(
                selection_token=token,
                provider=cand.provider,
                title=cand.title,
                preview_url=preview_url,
                width=cand.width,
                height=cand.height,
                source_url=cand.source_url,
                author=cand.author,
                license=cand.license,
                license_url=cand.license_url,
                attribution=cand.attribution,
            )
        )

    return ImageSearchResponseOut(
        provider=provider.provider_id,
        query=cleaned_query,
        page=max(1, int(page)),
        results=out_items,
    )


def fetch_candidate_preview_bytes(space_id: uuid.UUID, token: str) -> tuple[bytes, str]:
    payload = verify_selection_token(token, space_id)
    target_url = str(payload.get("th") or payload["img"])
    headers = {"User-Agent": _default_user_agent()}
    try:
        return fetch_public_bytes(
            target_url,
            max_bytes=MAX_PREVIEW_BYTES,
            headers=headers,
            require_image_content_type=True,
        )
    except (UnsafeRemoteUrlError, RemotePayloadTooLargeError) as exc:
        raise ImageSearchValidationError(str(exc)) from None
    except OutboundHttpError as exc:
        raise ImageSearchUpstreamError(str(exc)) from None


def fetch_candidate_image_payload(space_id: uuid.UUID, token: str) -> tuple[bytes, dict[str, Any]]:
    payload = verify_selection_token(token, space_id)
    target_url = str(payload["img"])
    headers = {"User-Agent": _default_user_agent()}
    try:
        raw_bytes, _ = fetch_public_bytes(
            target_url,
            max_bytes=MAX_IMPORT_BYTES,
            headers=headers,
            require_image_content_type=True,
        )
    except RemotePayloadTooLargeError:
        raise
    except UnsafeRemoteUrlError as exc:
        raise ImageSearchValidationError(str(exc)) from None
    except OutboundHttpError as exc:
        raise ImageSearchUpstreamError(str(exc)) from None

    provenance = {
        "title": payload.get("t"),
        "source_provider": payload.get("p"),
        "source_url": payload.get("su"),
        "source_author": payload.get("au"),
        "source_license": payload.get("lic"),
        "source_license_url": payload.get("lu"),
        "source_attribution": payload.get("at"),
    }
    return raw_bytes, provenance
