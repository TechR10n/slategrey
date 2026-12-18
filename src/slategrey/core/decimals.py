"""Deterministic Decimal arithmetic, strict date normalization, and canonical hashing."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

_YMD_SLASH_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
_MDY_SLASH_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def parse_decimal(value: str | float | Decimal | None) -> Decimal:
    """Parse monetary or numeric values strictly into Decimal (never binary float)."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    text = str(value).strip().replace(",", "").replace("$", "")
    if not text:
        return ZERO
    return Decimal(text)


def round_cents(value: Decimal) -> Decimal:
    """Round monetary Decimal to 2 decimal places using HALF_UP."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def round_2dp(value: Decimal) -> Decimal:
    """Round ratio/percentage/days Decimal to 2 decimal places using HALF_UP."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_usd(value: Decimal) -> str:
    """Format Decimal as USD string with commas and 2 decimals."""
    q = round_cents(value)
    if q < 0:
        return f"-${abs(q):,.2f}"
    return f"${q:,.2f}"


def normalize_date(raw: str) -> date:
    """Normalize heterogeneous source dates into a strict Python `date`.

    Supports:
    - ISO: YYYY-MM-DD
    - US slash: MM/DD/YYYY (and M/D/YYYY)
    - YMD slash: YYYY/MM/DD (and YYYY/M/D)
    - Day-Mon-Year: DD-Mon-YYYY (e.g. 28-Feb-2026)
    """
    text = raw.strip()
    if not text:
        raise ValueError("Cannot parse empty date string")

    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass

    m_ymd = _YMD_SLASH_RE.fullmatch(text)
    if m_ymd:
        return date(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)))

    m_mdy = _MDY_SLASH_RE.fullmatch(text)
    if m_mdy:
        return date(int(m_mdy.group(3)), int(m_mdy.group(1)), int(m_mdy.group(2)))

    raise ValueError(f"Unsupported date format: {raw!r}")


def normalize_iso_date(raw: str) -> str:
    """Return canonical ISO-8601 date string YYYY-MM-DD."""
    return normalize_date(raw).isoformat()


def canonical_json_sha256(payload: Any) -> str:
    """Deterministic SHA-256 digest of a JSON-serializable structure."""

    def _default(obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, date):
            return obj.isoformat()
        raise TypeError(f"Unsupported type for canonical JSON digest: {type(obj).__name__}")

    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=_default,
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
