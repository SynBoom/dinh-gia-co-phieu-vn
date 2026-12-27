import json
from calendar import monthrange
from datetime import date
from statistics import median
from typing import Any

from normalizer import check, field, raw
from recommendations import clip, cost
from risk import history, supplemental
from sources import VND
from v3_data import Reports

ERRORS = (KeyError, ValueError, IndexError, TypeError, ArithmeticError, OSError)
LIMITS = {"TECH": (3, 15), "BUILD": (-2, 8), "INFRA": (-2, 10)}


def reports_for(db: Any, annual: bool = False) -> Reports:
    return Reports(
        db.symbol,
        db.asof,
        {k: db.files[db.symbol + "_" + k + ".json"]["data"] for k in ("IS", "BS", "CF")},
        6 if db.symbol == "CTD" else 12,
        db.book,
        annual,
        getattr(db, "info", {}).get("icb", ""),
        db.fy,
    )


def historical_pb(feed: Any, db: Any) -> dict[int, float]:
    s = db.symbol
    url = VND + f"ratios?q=code:{s}~ratioCode:PRICE_TO_BOOK&sort=reportDate:desc&size=2000"
    rows = json.loads(feed.get(s + ":pb5", url, 86400))["data"]
    buckets: dict[int, dict[date, float]] = {y: {} for y in range(db.fy - 4, db.fy + 1)}
    for row in rows:
        d = date.fromisoformat(row["reportDate"])
        if d > db.asof or d.year not in buckets:
            continue
        check(
            row["code"] == s and row["ratioCode"] == "PRICE_TO_BOOK" and d not in buckets[d.year],
            "PB_ID",
        )
        if row.get("value") is not None:
            value = field(row, "value")
            if value > 0:
                buckets[d.year][d] = value
    check(
        all(len(days) >= 150 and len({d.month for d in days}) >= 10 for days in buckets.values()),
        "PB_HISTORY",
    )
    return {year: median(days.values()) for year, days in buckets.items()}


def payouts(feed: Any, db: Any) -> dict[int, float]:
    s = db.symbol
    url = (
        VND
        + f"ratios?q=code:{s}~ratioCode:DIVIDEND_YIELD,PRICE_TO_EARNINGS&sort=reportDate:desc&size=4000"
    )
    rows = (
        supplemental(s)["ratios"]
        if feed.demo
        else json.loads(feed.get(s + ":payout", url, 86400))["data"]
    )
    pairs: dict[date, dict[str, float]] = {}
    for row in rows:
        d = date.fromisoformat(row["reportDate"])
        if d > db.asof or d.month != 12 or not db.fy - 4 <= d.year <= db.fy:
            continue
        part = pairs.setdefault(d, {})
        key = row["ratioCode"]
        check(row["code"] == s and key not in part, "RATIO")
        part[key] = field(row, "value")
    values = {}
    for d, pair in sorted(pairs.items()):
        pe = pair.get("PRICE_TO_EARNINGS")
        dy = pair.get("DIVIDEND_YIELD")
        if pe is not None and dy is not None and pe > 0 and dy >= 0:
            values[d.year] = 100 * pe * dy
    check(len(values) >= 3, "PAYOUT")
    return values


def fiscal_flow(r: Reports, y: int, key: str) -> float:
    section = "CF" if key.startswith("cf") else "IS"
    if r.close == 6:
        return r.flow(section, key, date(y, 6, 30), set())
    return field(r.get(section, y), key)


def trend(r: Reports, last: int) -> list[float]:
    cash = {}
    for y in range(last - 5, last + 1):
        try:
            cfo, capex, interest = (fiscal_flow(r, y, k) for k in ("cfa18", "cfa19", "cfa14"))
            if capex <= 0 and interest <= 0:
                cash[y] = cfo + capex - 0.8 * interest
        except ERRORS:
            continue
    return [
        100 * (v / cash[y - 1] - 1) for y, v in cash.items() if v > 0 and cash.get(y - 1, 0) > 0
    ]


def margin(r: Reports, end: date, last: int) -> tuple[float, float, int]:
    keys = ("isa5", "isa9", "isa10")

    def annual(y: int) -> float:
        sales = fiscal_flow(r, y, "isa3")
        check(sales > 0, "SALES")
        return 100 * sum(fiscal_flow(r, y, k) for k in keys) / sales

    now = r.flow("IS", "isa3", end, set())
    check(now > 0, "SALES")
    valid = []
    for y in range(last - 4, last + 1):
        try:
            valid.append(annual(y))
        except ERRORS:
            continue
    check(len(valid) >= 3, "MARGIN_HISTORY")
    return 100 * sum(r.flow("IS", k, end, set()) for k in keys) / now, median(valid), len(valid)


def capital(r: Reports, end: date, ke: float, cap: float) -> tuple[float, str]:
    def debt(year: int) -> float:
        row = r.get("BS", year, end.month // 3)
        a, b = field(row, "bsa56"), field(row, "bsa71")
        check(min(a, b) >= 0, "DEBT")
        return a + b

    d = debt(end.year)
    kd = -100 * r.flow("IS", "isa8", end, set()) / ((d + debt(end.year - 1)) / 2) if d else 0.0
    check(kd >= 0 and cap > 0, "COST")
    rate = (cap * ke + d * max(4.48, kd) * 0.8) / (cap + d)
    return (
        clip(rate, 8, 20),
        f"E {cap / 1e9:,.0f}, D {d / 1e9:,.0f} tỷ đ · Kd = lãi vay / nợ bình quân {kd:.2f}% (sàn 4,48%) → (E × Ke {ke:.2f}% + D × Kd × 80%)/(E+D) = {rate:.2f}% · giới hạn 8–20%",
    )


def propose(feed: Any, db: Any) -> dict[str, tuple[float, str]]:
    s, branch = db.symbol, db.book
    result = {
        "ke": (12.0, "Thiếu 80 cặp tuần hợp lệ · dự phòng"),
        "t": (2.75, "Trung điểm vùng tăng trưởng dài hạn 2,5–3%"),
    }
    if branch == "HOLDING":
        db.pb_history = {}
        if not feed.demo:
            try:
                db.pb_history = historical_pb(feed, db)
            except ERRORS:
                pass
    has_beta = False
    try:
        info = history(feed, s, db.asof)
        beta = info["beta"]
        c = cost(beta)
        has_beta = True
        result["ke"] = (
            c["ke"],
            f"Beta 2 năm ({info['n']} cặp tuần) {beta:.3f} → (2β+1)/3 giới hạn 0,5–1,8 = {c['shrink']:.3f} → 4,48% + β co × 6,50% = {c['raw_ke']:.2f}% · giới hạn 9,5–22%",
        )
    except ERRORS:
        pass
    if branch in ("INSURER", "INFRA"):
        try:
            values = payouts(feed, db)
            db.payout_history = values
            mid = median(values.values())
            years = " · ".join(f"{year} {v:.1f}%" for year, v in values.items())
            result["payout"] = (
                clip(mid, 0, 100),
                f"Ước tính VNDIRECT · lợi suất cổ tức mẹ × P/E cùng ngày cuối tháng 12 · {years} → trung vị {mid:.5f}% · giới hạn 0–100%",
            )
        except ERRORS:
            result["payout"] = (
                0.0 if branch == "INFRA" else 30.0,
                "Thiếu 3 năm chi trả · giả định minh họa",
            )
    if branch not in LIMITS:
        return result
    r = reports_for(db)
    lo, hi = LIMITS[branch]
    result.update(
        w=(10.0, "Thiếu dữ liệu vốn · dự phòng"),
        tax=(20.0, "Thuế giả định dùng khi ước tính FCFF và WACC"),
        g=(5.0, "Thiếu cặp FCFF dương liền năm · dự phòng"),
    )
    if branch != "INFRA":
        result["m"] = (0.0, "Thiếu lịch sử biên 5 năm cùng niên độ · giữ biên hiện tại")
    if not db.latest_quarter:
        return result
    y, q = db.latest_quarter
    end = date(y, q * 3, monthrange(y, q * 3)[1])
    last = y - int(end.month < r.close) if r.close == 6 else min(y - int(end.month < 12), db.fy)
    try:
        growth = trend(r, last)
        if growth:
            mid = median(growth)
            result["g"] = (
                clip(mid, lo, hi),
                f"FCFF năm sau / năm trước − 1 · {len(growth)}/5 cặp dương liên tiếp đến tháng {r.close}/{last} → trung vị {mid:.2f}% · giới hạn {lo}–{hi}%",
            )
    except ERRORS:
        pass
    try:
        if db.resolved and has_beta:
            result["w"] = capital(r, end, result["ke"][0], raw(db, s, str(db.asof)) * db.resolved)
    except ERRORS:
        pass
    if branch != "INFRA":
        try:
            now, mid, count = margin(r, end, last)
            change = (mid - now) / 2
            result["m"] = (
                clip(change, -3, 3),
                f"Biên EBIT · 50% × (trung vị {count}/5 năm hợp lệ chốt tháng {r.close} {mid:.2f}% − TTM {now:.2f}%) = {change:+.2f} điểm % · giới hạn ±3",
            )
        except ERRORS:
            pass
    return result
