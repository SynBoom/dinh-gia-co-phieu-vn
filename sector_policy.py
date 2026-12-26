"""Boundary for the two unapproved sector families. No valuation here."""

from typing import Any

from normalizer import check


def reserved(symbol: str, icb: str = "") -> str | None:
    if symbol in {"VCB", "MBB"} or icb.startswith("83"):
        return "BANK"
    if symbol in {"KDH", "NLG"} or icb.startswith("86"):
        return "REAL_ESTATE"
    return None


def guard_v1(db: Any, symbol: str) -> None:
    info = getattr(db, "info", {}) or {}
    code = str(info.get("icb") or getattr(db, "icb", ""))
    check(
        not reserved(symbol, code)
        and info.get("book") != "V2"
        and getattr(db, "book", None) != "V2",
        "SKIP | V2",
    )


def eligible_revision(publication: str | None, price_day: str) -> bool:
    """P0. With no timestamp, wait until the day after disclosure."""
    from datetime import date

    if not publication:
        return False
    try:
        return date.fromisoformat(publication) < date.fromisoformat(price_day)
    except ValueError:
        return False
