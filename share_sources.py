import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from itertools import combinations
from time import monotonic
from typing import Any

from bs4 import BeautifulSoup

from cafef_v3 import Decision, count
from normalizer import check

NAMES = ("VNDIRECT", "Vietstock", "CafeF", "Vietcap", "Simplize")
PREFERENCE = ("Vietstock", "Vietcap", "CafeF", "VNDIRECT", "Simplize")


DISCLOSURES = {"MSN": (date.fromisoformat("2026-10-22"), 1_460_374_611, 74_576_470)}

BUILD: tuple[str, float] = ("", 0.0)


def simplified(s: str, fetch: Callable[[str], bytes]) -> bytes:
    global BUILD
    build, until = BUILD
    if build and monotonic() < until:
        try:
            body = fetch(f"https://simplize.vn/_next/data/{build}/co-phieu/{s}.json?ticker={s}")
            if json.loads(body)["pageProps"]["summary"]["ticker"] == s:
                return body
        except (OSError, ValueError, TypeError, KeyError):
            pass
    body = fetch("https://simplize.vn/co-phieu/" + s)
    match = re.search(rb'"buildId":"([a-zA-Z0-9_-]{1,100})"', body)
    if match:
        BUILD = match[1].decode(), monotonic() + 3600
    return body


def document(source: str, s: str, fetch: Callable[[str], bytes]) -> dict[str, Any]:
    if source == "Vietcap":
        doc = json.loads(
            fetch(f"https://trading.vietcap.com.vn/api/iq-insight-service/v1/company/{s}")
        )["data"]
        check(doc["ticker"] == s, "Vietcap ticker")
        return dict(doc)
    check(source == "Simplize", "source")
    body = simplified(s, fetch)
    if body.lstrip().startswith(b"{"):
        props = json.loads(body)["pageProps"]
    else:
        tag = BeautifulSoup(body, "html.parser").find("script", id="__NEXT_DATA__")
        check(tag is not None, "Simplize JSON")
        assert tag is not None
        props = json.loads(str(tag.string))["props"]["pageProps"]
    row = props["summary"]
    check(props["ticker"] == s and row["ticker"] == s, "Simplize ticker")
    return dict(row, dividendPayment=props.get("dividendPayment"))


def profile(source: str, s: str, fetch: Callable[[str], bytes]) -> int:
    return count(
        document(source, s, fetch)[
            "numberOfSharesMktCap" if source == "Vietcap" else "outstandingSharesValue"
        ]
    )


def profiles(s: str, day: date, fetch: Callable[[str], bytes]) -> dict[str, tuple[str, date, int]]:
    def one(k: str) -> int | None:
        try:
            return profile(k, s, fetch)
        except (
            OSError,
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
            IndexError,
            ArithmeticError,
        ):
            return None

    with ThreadPoolExecutor(2) as pool:
        return {
            k: (s, day, n)
            for k, n in zip(NAMES[3:], pool.map(one, NAMES[3:]), strict=True)
            if n is not None
        }


def explained(old: int, new: int, events: list[str]) -> bool:
    if new <= old:
        return False
    for text in events:
        addition = re.fullmatch(r"Phát hành riêng lẻ ([0-9.]+)", text)
        if (
            addition
            and addition[1].replace(".", "").isdigit()
            and int(addition[1].replace(".", "")) == new - old
        ):
            return True
        ratio = re.fullmatch(
            r"(?:Cổ tức bằng Cổ phiếu|Thưởng bằng Cổ phiếu|Phát hành bằng Cổ phiếu|Bán ưu đãi), tỷ lệ (\d+):(\d+)",
            text,
            re.I,
        )
        if ratio and int(ratio[1]) > 0 and (new - old) * int(ratio[1]) == old * int(ratio[2]):
            return True
    return False


def consensus(s: str, day: date, values: dict[str, int], events: list[str]) -> tuple[Decision, str]:
    check(set(values) <= set(NAMES), "SOURCES")
    valid = {k: count(values[k]) for k in PREFERENCE if k in values}
    groups = []
    for size in range(2, len(valid) + 1):
        for names in combinations(valid, size):
            nums = [valid[k] for k in names]
            if (max(nums) - min(nums)) * 1000 < min(nums):
                groups.append(names)
    if not groups:
        return Decision(s, day, None, (), "NO_CONSENSUS"), ""

    disclosure = DISCLOSURES.get(s)
    total = None
    if disclosure:
        publication, common, preferred = disclosure
        candidate = common + preferred
        if (
            day >= publication
            and candidate in valid.values()
            and not any(v > candidate and explained(candidate, v, events) for v in valid.values())
        ):
            total = candidate

    def recent(group: tuple[str, ...]) -> bool:
        return any(explained(a, valid[k], events) for k in group for a in valid.values())

    def score(group: tuple[str, ...]) -> tuple[bool, bool, int, int]:
        nums = [valid[k] for k in group]
        return total in nums, recent(group), len(group), max(nums.count(n) for n in nums)

    best = max(groups, key=score)
    n = max((valid[k] for k in best), key=lambda x: sum(valid[j] == x for j in best))
    note = "Khớp đợt phát hành trong 90 ngày. Ưu tiên nhóm số mới hơn." if recent(best) else ""
    if total and disclosure and any(valid[k] == total for k in best):
        n = total
        note = f"Tổng {n:,} CP lưu hành gồm {disclosure[1]:,} CP phổ thông và {disclosure[2]:,} CP ưu đãi theo BCTC công bố {disclosure[0]:%d/%m/%Y}. Vốn hóa quy đổi theo giá cổ phiếu phổ thông."
    elif any(set(g).isdisjoint(best) for g in groups):
        note += " Có nhiều nhóm đồng thuận. Kiểm tra lại ngày hiệu lực."
    status = "MATCH" if all(valid[k] == n for k in best) else "WITHIN_TOLERANCE_CHECK_DATE"
    return Decision(s, day, n, best, status), note


def capital_hint(db: Any) -> str:
    try:
        y, q = db.latest_quarter
        from normalizer import field, report

        number = field(report(db, db.symbol, "BS", y, q), "bsa80") / 10000
        check(number > 0, "capital")
    except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
        return "Thiếu vốn góp quý để kiểm tra chéo."
    gap = f" · lệch {number / db.resolved - 1:+.2%}" if db.resolved else ""
    return f"Vốn góp Q{q}/{y} ÷ 10.000 đ ≈ {number:,.0f} CP{gap}. Chỉ kiểm tra chéo, không tính là phiếu."
