from __future__ import annotations

from decimal import Decimal

UNIT_FAMILIES: dict[str, tuple[str, Decimal]] = {
    # Mass (base: gram)
    "mg": ("MASS", Decimal("0.001")),
    "g": ("MASS", Decimal("1")),
    "gram": ("MASS", Decimal("1")),
    "grams": ("MASS", Decimal("1")),
    "kg": ("MASS", Decimal("1000")),
    "kilogram": ("MASS", Decimal("1000")),
    "kilograms": ("MASS", Decimal("1000")),
    # Volume (base: milliliter)
    "ml": ("VOLUME", Decimal("1")),
    "ts": ("VOLUME", Decimal("5")),
    "tsk": ("VOLUME", Decimal("5")),
    "tsp": ("VOLUME", Decimal("5")),
    "cl": ("VOLUME", Decimal("10")),
    "ss": ("VOLUME", Decimal("15")),
    "spiseskje": ("VOLUME", Decimal("15")),
    "tbsp": ("VOLUME", Decimal("15")),
    "dl": ("VOLUME", Decimal("100")),
    "l": ("VOLUME", Decimal("1000")),
    "liter": ("VOLUME", Decimal("1000")),
    "litre": ("VOLUME", Decimal("1000")),
    "liters": ("VOLUME", Decimal("1000")),
    "litres": ("VOLUME", Decimal("1000")),
    # Count (base: single unit — pk/pkg intentionally excluded so pack != 1 piece)
    "pcs": ("COUNT", Decimal("1")),
    "pc": ("COUNT", Decimal("1")),
    "stk": ("COUNT", Decimal("1")),
    "ea": ("COUNT", Decimal("1")),
    "st": ("COUNT", Decimal("1")),
}


def normalize_unit_key(unit: str | None) -> str:
    """Normalizes a unit label to lowercase trimmed form for comparison."""
    return (unit or "").strip().lower()


def get_unit_family(unit: str | None) -> str | None:
    """Returns the canonical unit family ('MASS', 'VOLUME', 'COUNT') or None."""
    key = normalize_unit_key(unit)
    entry = UNIT_FAMILIES.get(key)
    return entry[0] if entry else None


def convert_quantity(
    qty: Decimal,
    from_unit: str | None,
    to_unit: str | None,
) -> Decimal | None:
    """
    Converts qty from from_unit to to_unit within the same unit family using exact Decimal math.
    Returns quantized Decimal (0.01) when compatible or case-insensitively equal,
    or None when units are incompatible/custom.
    """
    dec_qty = Decimal(str(qty))
    src = normalize_unit_key(from_unit)
    dst = normalize_unit_key(to_unit)

    if not src or not dst:
        return None

    if src == dst:
        return dec_qty.quantize(Decimal("0.01"))

    src_entry = UNIT_FAMILIES.get(src)
    dst_entry = UNIT_FAMILIES.get(dst)
    if not src_entry or not dst_entry:
        return None

    src_family, src_factor = src_entry
    dst_family, dst_factor = dst_entry
    if src_family != dst_family:
        return None

    converted = (dec_qty * src_factor) / dst_factor
    return converted.quantize(Decimal("0.01"))
