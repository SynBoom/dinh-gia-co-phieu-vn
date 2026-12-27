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


HEALTH = {"4533", "4535", "4537", "4573", "4577", "5333"}
SERVICES = {"2791", "2793", "5555", "5751", "5752", "5753", "5755", "5759", "6535", "6575"}
GROUPS = {"2727", "8771", "8773", "8775", "8985"}
AGRO = {"3573"}


def specialized(symbol: str, icb: str) -> str | None:
    if symbol in {"VIC", "MSN", "GEX"} or icb in GROUPS:
        return "HOLDING"
    if symbol in {"VJC", "HVN", "VGI", "FOX", "VTP"} or icb in SERVICES:
        return "INFRA"
    if symbol in {"DHG", "IMP"} or icb in HEALTH:
        return "FCFE"
    if symbol in {"HVX", "PAN", "VHC", "ANV"} or icb in AGRO:
        return "FCFF"
    return None


def cycle_required(symbol: str, icb: str) -> bool:
    return (
        symbol in {"VJC", "HVN", "VGI", "FOX", "VTP", "PAN", "VHC", "ANV"} or icb in SERVICES | AGRO
    )
