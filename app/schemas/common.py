from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from app.models.inventory import VALID_ITEM_DOMAINS, VALID_PRECISION_LEVELS


def ensure_utc_datetime(v: datetime) -> datetime:
    """Attach UTC timezone to naive datetimes loaded from database (which stores UTC)."""
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v


def clean_quantity(v: Decimal | None) -> Decimal | None:
    if v is None:
        return None
    if v < 0:
        raise ValueError("Item quantity cannot be negative")
    if not v.is_finite():
        raise ValueError("Item quantity must be a finite number")
    if v >= Decimal("100000000"):
        raise ValueError("Item quantity exceeds maximum supported limit (99,999,999.99)")
    return v.quantize(Decimal("0.01"))


def clean_unit(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip()
    if not cleaned:
        raise ValueError("Unit cannot be empty or whitespace only")
    if len(cleaned) > 20:
        raise ValueError("Unit cannot exceed 20 characters")
    return cleaned


def clean_tags(v: list[str] | None) -> list[str]:
    if v is None:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in v:
        if not isinstance(tag, str):
            raise ValueError("Tags must be strings")
        t = tag.strip().lower()
        if not t:
            continue
        if len(t) > 50:
            raise ValueError("Tag length cannot exceed 50 characters")
        if t not in seen:
            seen.add(t)
            cleaned.append(t)
    return cleaned


def clean_item_domain(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_ITEM_DOMAINS:
        raise ValueError(f"Invalid domain '{cleaned}'. Allowed: {sorted(VALID_ITEM_DOMAINS)}")
    return cleaned


def clean_precision_level(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = v.strip().upper()
    if cleaned not in VALID_PRECISION_LEVELS:
        raise ValueError(
            f"Invalid precision_level '{cleaned}'. Allowed: {sorted(VALID_PRECISION_LEVELS)}"
        )
    return cleaned


def clean_iso_date_str(v: str | None, field_name: str = "date") -> str | None:
    if v is None:
        return None
    cleaned = str(v).strip()
    if not cleaned:
        return None
    try:
        parsed = date.fromisoformat(cleaned[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} '{cleaned}'. Expected YYYY-MM-DD.") from exc
    return parsed.isoformat()


def clean_metadata(v: dict[str, Any] | None) -> dict[str, Any]:
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError("Item metadata must be a dictionary")
    cleaned_dict: dict[str, Any] = dict(v)
    for k in cleaned_dict.keys():
        if not isinstance(k, str) or not k.strip():
            raise ValueError("Metadata keys must be non-empty strings")
        if len(k) > 100:
            raise ValueError("Metadata key cannot exceed 100 characters")

    for date_key in ("expiry_date", "warranty_until", "next_service_date", "opened_at"):
        raw_date = cleaned_dict.get(date_key)
        if raw_date is not None and isinstance(raw_date, str):
            trimmed = raw_date.strip()
            if trimmed:
                clean_iso_date_str(trimmed, field_name=date_key)

    if "estimated_percent" in cleaned_dict and cleaned_dict["estimated_percent"] not in (None, ""):
        try:
            pct = float(cleaned_dict["estimated_percent"])
        except (TypeError, ValueError) as exc:
            raise ValueError("estimated_percent must be a number between 0 and 100") from exc
        if pct < 0 or pct > 100:
            raise ValueError("estimated_percent must be between 0 and 100")

    if "allergens" in cleaned_dict and cleaned_dict["allergens"] is not None:
        raw_allergens = cleaned_dict["allergens"]
        if not isinstance(raw_allergens, list):
            raise ValueError("allergens metadata must be a list of strings")
        cleaned_dict["allergens"] = clean_tags([str(a) for a in raw_allergens])

    try:
        json.dumps(cleaned_dict)
    except (TypeError, OverflowError) as e:
        raise ValueError(f"Item metadata is not JSON serializable: {e}")
    return cleaned_dict


def _clean_str_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    for item in values:
        cleaned = str(item).strip()
        if cleaned:
            result.append(cleaned)
    return result


def parse_optional_json_object(req: Any) -> dict[str, Any]:
    """
    Strictly parses an optional JSON request body (`BUG-013`):
    - Empty/whitespace-only body -> `{}` (permits default values).
    - Malformed JSON -> raises `ValueError`.
    - Non-object JSON (`false`, `true`, `null`, `[]`, `[1]`, `"str"`, `123`) -> raises `ValueError`.
    """
    raw = req.get_data(cache=True, as_text=True)
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise ValueError("Malformed JSON payload") from exc
    if not isinstance(parsed, dict):
        raise ValueError("JSON payload must be an object")
    return parsed
