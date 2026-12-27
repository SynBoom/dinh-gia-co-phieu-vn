import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
from typing import Any

from normalizer import Block, check, num

BASE = "https://cafef.vn/du-lieu/Ajax/PageNew/"
ENDPOINTS = ("ChiSoTaiChinh", "RealtimePrice", "LichSuKien", "PriceRealTimeHeader")
VN = timezone(timedelta(hours=7))


@dataclass(frozen=True)
class Overview:
    symbol: str
    observed: date
    shares: int | None
    reference: dict[str, Any]
    errors: tuple[str, ...]


def timestamp(value: str) -> datetime:
    match = re.fullmatch(r"/Date\((\d+)\)/", value)
    if not match:
        raise Block("TIME")
    return datetime.fromtimestamp(int(match[1]) / 1000, VN)


def count(value: object) -> int:
    n = num(value, "SHARES")
    check(n > 0 and int(n) == n, "SHARES")
    return int(n)


def read(symbol: str, observed: date, fetch: Callable[[str], bytes]) -> Overview:
    check(re.fullmatch("[A-Z0-9]{3}", symbol), "SYMBOL")
    shares = None
    info: dict[str, Any] = {}
    errors = []
    for k in ENDPOINTS:
        try:
            obj = json.loads(fetch(f"{BASE}{k}.ashx?Symbol={symbol.lower()}"))
            check(obj["Success"] is True, "STATUS")
            data = obj["Data"]
            if k == "ChiSoTaiChinh":
                (item,) = [
                    x
                    for x in data
                    if x["Code"] == "KlcpLuuHanh" and x["Text"].strip() == "KLCP lưu hành"
                ]
                raw = str(item["Value"])
                if raw.strip().lower() == "n/a":
                    errors.append("ChiSoTaiChinh:KlcpLuuHanh=n/a")
                    continue
                check(re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", raw), "FORMAT")
                shares = count(int(raw.replace(",", "")))
            elif k == "RealtimePrice":
                for field in (
                    "RoomConLai",
                    "KhoiLuongNNMua",
                    "KhoiLuongNNBan",
                    "GiaTriNNMua",
                    "GiaTriNNBan",
                ):
                    try:
                        v = num(data.get(field), field)
                        check(v >= 0 and (field != "RoomConLai" or v <= 100), field)
                        info[field] = v
                    except Block:
                        errors.append(field)
            elif k == "PriceRealTimeHeader":
                info["header_time"] = timestamp(data["ThoiGian"]).isoformat()
            else:
                events = []
                for e in data:
                    if (
                        isinstance(e["Text"], list)
                        and e["Text"]
                        and all(isinstance(x, str) for x in e["Text"])
                    ):
                        events.append(
                            dict(
                                day=timestamp(e["Time"]).date().isoformat(),
                                kind=e["type"],
                                text=e["Text"],
                            )
                        )
                info["issues90"] = [
                    text
                    for item in events
                    if 0 <= (observed - date.fromisoformat(item["day"])).days <= 90
                    for text in item["text"]
                ]
                info["latest"] = max(
                    (x for x in events if x["day"] <= observed.isoformat()),
                    key=lambda x: x["day"],
                    default=None,
                )
        except Exception as exc:
            errors.append(k + ":" + type(exc).__name__)
    return Overview(symbol, observed, shares, info, tuple(errors))


@dataclass(frozen=True)
class Decision:
    symbol: str
    day: date
    shares: int | None
    sources: tuple[str, ...]
    status: str


@dataclass(frozen=True)
class IssuerProof:
    symbol: str
    observed: date
    shares: int
    source: str


def decide(
    symbol: str,
    day: date,
    quotes: Mapping[str, tuple[str, date, int]],
    overview: Overview,
    proof: IssuerProof | None = None,
) -> Decision:
    check(overview.symbol == symbol and overview.observed == day, "WRONG_SNAPSHOT")
    values = {}
    for k, (ticker, stamp, n) in quotes.items():
        check(k in ("VNDIRECT", "Vietstock") and ticker == symbol, "SOURCE")
        if stamp <= day and (k != "Vietstock" or stamp == day):
            values[k] = count(n)
    if overview.shares is not None:
        values["CafeF"] = count(overview.shares)
    pairs = [
        (a, b)
        for a, b in combinations(values, 2)
        if abs(values[a] - values[b]) * 1000 < min(values[a], values[b])
    ]
    if len(pairs) not in (1, 3):
        return Decision(symbol, day, None, (), "NO_CONSENSUS")
    voters = tuple(sorted({k for p in pairs for k in p}))
    amounts = [values[x] for x in voters]
    if proof is not None:
        check(
            proof.symbol == symbol and proof.observed == day and proof.source.strip(),
            "ISSUER_PROOF",
        )
        if count(proof.shares) not in amounts:
            return Decision(symbol, day, None, voters, "ISSUER_CONFLICT")
        return Decision(symbol, day, proof.shares, voters, "ISSUER_CONFIRMED")
    if len(set(amounts)) > 1:
        chosen = next(values[k] for k in ("Vietstock", "CafeF", "VNDIRECT") if k in voters)
        return Decision(symbol, day, chosen, voters, "WITHIN_TOLERANCE_CHECK_DATE")
    return Decision(symbol, day, amounts[0], voters, "MATCH")
