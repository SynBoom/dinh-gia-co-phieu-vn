import csv
import io
import re
import statistics
import unicodedata
from collections.abc import Callable
from typing import Any

from normalizer import Block, annual, check, field
from valuation import PARAMS, TAX, Case, value

FLAGS = {
    "F01": "Doanh thu giảm hai năm liên tiếp",
    "F02": "Lỗ ròng năm gần nhất",
    "F03": "CFO không dương",
    "F04": "CFO/LNST dưới 0,8",
    "F05": "Tồn kho tăng nhanh hơn doanh thu trên 15 điểm %",
    "F06": "Biên gộp giảm từ 3 điểm %",
    "F07": "Nợ vay cao hơn vốn chủ",
    "F08": "Vốn chủ không dương",
    "F09": "Chi đầu tư vượt 1,5 lần khấu hao, cần kiểm tra mở rộng",
    "F10": "Doanh thu tăng từ 15% cùng chi đầu tư lớn",
    "F11": "Lợi nhuận mẹ giảm từ 40% so với năm trước",
    "F12": "Chi đầu tư có dấu bất thường hoặc khấu hao không dương",
}


def symbols(text: str) -> list[str]:
    return list(
        dict.fromkeys(
            x for x in re.split(r"[\s;,|]+", text.strip().upper()) if re.fullmatch("[A-Z0-9]{3}", x)
        )
    )


def from_csv(b: bytes) -> list[str]:
    for encoding in ("utf-8-sig", "utf-16", "cp1258"):
        try:
            text = b.decode(encoding)
            if "\x00" not in text:
                break
        except UnicodeError:
            continue
    else:
        raise Block("Cần CSV UTF-8 hoặc UTF-16")
    first = text.splitlines()[0] if text else ""
    sep = max([",", ";", "\t", "|"], key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=sep))
    check(bool(rows), "CSV rỗng")

    def simple(v: str) -> str:
        return re.sub("[^a-z]", "", unicodedata.normalize("NFD", v.lower()))

    col = 0
    start = 0
    for i, row in enumerate(rows[:10]):
        cols = [
            j
            for j, v in enumerate(row)
            if simple(v)
            in (
                "ma",
                "mack",
                "macp",
                "machungkhoan",
                "macophieu",
                "ticker",
                "symbol",
                "code",
                "stocksymbol",
            )
        ]
        if cols:
            col, start = cols[0], i + 1
            break
    out = []
    for row in rows[start:]:
        if len(row) <= col:
            continue
        code = (
            row[col]
            .strip()
            .upper()
            .removeprefix("HOSE:")
            .removeprefix("HNX:")
            .removeprefix("UPCOM:")
            .removeprefix("HNX:")
            .removeprefix("UPCOM:")
            .removesuffix(".VN")
        )
        if re.fullmatch("[A-Z0-9]{3}", code):
            out.append(code)
    return list(dict.fromkeys(out))


def liquidity(rows: dict[str, Any], days: list[str]) -> float:
    check(len(days) == 20 and len(set(days)) == 20, "Cần đủ 20 phiên")
    vals = []
    for day in days:
        check(day in rows, "Thiếu phiên " + day)
        x = rows[day]
        n, v = field(x, "nmVolume"), field(x, "nmValue")
        check(n >= 0 and v >= 0 and ((n == 0) == (v == 0)), "Lỗi khớp lệnh")
        if n > 0:
            check(
                abs(v / n - field(x, "average") * 1000)
                < {"HOSE": 0.55, "HNX": 1.01, "UPCOM": 50.01}[x.get("floor", "HOSE")],
                "Lệch đơn vị GTKL",
            )
        vals.append(v)
    return statistics.median(vals) / 1e9


def scan(
    feed: Any, selected: list[str] | None, minimum: float, price: int
) -> tuple[str, list[dict[str, Any]]]:
    cat = feed.catalog()
    days, tape = feed.tape()
    if hasattr(feed, "floor"):
        cat = {s: x for s, x in cat.items() if x.get("floor", "HOSE") == feed.floor}
    output: list[dict[str, Any]] = []
    for s in selected if selected is not None else cat:
        info = cat.get(s, {})
        status = "Đạt"
        med = close = None
        try:
            check(info, "Ngoài sàn đã chọn")
            r = tape.get(s, {})
            med = liquidity(r, days)
            x = r[days[0]]
            c = field(x, "close")
            check(0 < field(x, "low") <= c <= field(x, "high"), "Giá lỗi")
            close = round(c * 1000)
            if med < minimum or close < price:
                status = "Dưới chuẩn"
            elif info["book"] == "SKIP":
                status = "Ngoài phạm vi"
        except Block as e:
            status = str(e)
        output.append(
            {
                "Mã": s,
                "Ngành": info.get("industry", "—"),
                "Phương pháp": info.get("book", "—"),
                "GTKL 20 (tỷ)": med,
                "Đóng cửa": close,
                "Trạng thái": status,
            }
        )
    return days[0], sorted(
        output, key=lambda x: (x["Trạng thái"] != "Đạt", -(x["GTKL 20 (tỷ)"] or 0))
    )


def series(db: Any, years: int) -> list[tuple[int, dict[str, Any], dict[str, Any], dict[str, Any]]]:
    s = db.symbol
    return [
        (y, annual(db, s, "IS", y), annual(db, s, "BS", y), annual(db, s, "CF", y))
        for y in range(db.fy - years + 1, db.fy + 1)
    ]


def evaluate(db: Any) -> dict[str, Any]:
    try:
        hist = series(db, 5)
    except Block:
        hist = series(db, 3)
    rev = [field(i, "isa3") for _, i, b, c in hist]
    ni = [field(i, "isa22") for _, i, b, c in hist]
    check(min(rev) > 0, "Doanh thu không hợp lệ")
    _, i, b, c = hist[-1]
    _, ip, bp, _ = hist[-2]
    cfo = field(c, "cfa18")
    income = field(i, "isa20")
    eq = field(b, "bsa78")
    debt = field(b, "bsa56") + field(b, "bsa71")
    da = field(c, "cfa2")
    cap = field(c, "cfa19")
    growth = rev[-1] / rev[-2] - 1
    large = da > 0 and -cap > 1.5 * da
    tests = {
        "F01": rev[-1] < rev[-2] < rev[-3],
        "F02": income < 0,
        "F03": cfo <= 0,
        "F04": income > 0 and cfo / income < 0.8,
        "F05": field(b, "bsa15") > field(bp, "bsa15") * (1 + growth + 0.15),
        "F06": field(ip, "isa5") / rev[-2] - field(i, "isa5") / rev[-1] >= 0.03,
        "F07": debt > eq,
        "F08": eq <= 0,
        "F10": large and growth >= 0.15,
        "F11": ni[-2] > 0 and ni[-1] <= ni[-2] * 0.6,
    }
    flags = [k for k, triggered in tests.items() if triggered]
    severe = eq <= 0 or (ni[-1] < 0 and ni[-2] < 0) or (rev[-1] <= 0.6 * rev[-3] and cfo <= 0)
    return dict(
        years=len(hist),
        flags=flags,
        severe=severe,
        growth=growth,
        risks=sum(k != "F10" for k in flags),
    )


def screen(
    feed: Any,
    rows: list[dict[str, Any]],
    day: str,
    limit: int,
    progress: Callable[[int, int, str], None] = lambda *args: None,
) -> list[dict[str, Any]]:
    from datetime import date

    out = []
    for i, row in enumerate(rows):
        s = row["Mã"]
        progress(i, len(rows), s)
        item = dict(row)
        try:
            check(
                s != "CTD", "CTD chốt năm 30/06. Xem trực tiếp TTM, chưa có chuỗi FY đúng niên độ."
            )
            db = feed.reports(s, row["Phương pháp"], date.fromisoformat(day))
            if db.book in ("BANK", "REAL_ESTATE"):
                from v2_data import screen_sector

                t = screen_sector(db)
            elif db.book in ("HOLDING", "BROKER", "INSURER", "BUILD"):
                profits = [
                    field(annual(db, s, "IS", y), "isa22") for y in range(db.fy - 2, db.fy + 1)
                ]
                alerts = []
                b = annual(db, s, "BS", db.fy)
                if db.book == "BUILD":
                    if field(b, "bsa9") >= 0.3 * field(b, "bsa53"):
                        alerts.append("Phải thu cao")
                    if field(annual(db, s, "CF", db.fy), "cfa18") < 0.8 * field(
                        annual(db, s, "IS", db.fy), "isa20"
                    ):
                        alerts.append("CFO yếu")
                if profits[-1] < profits[-2]:
                    alerts.append("LNST giảm")
                t = dict(
                    years=3,
                    flags=alerts,
                    risks=len(alerts),
                    severe=max(profits[-2:]) <= 0 or field(b, "bsa78") <= field(b, "bsa210"),
                )
            else:
                t = evaluate(db)
            item.update(
                {
                    "Kỳ": db.fy,
                    "Số năm": t["years"],
                    "Cờ": ", ".join(t["flags"]) or "—",
                    "Rủi ro": t["risks"],
                    "Kết quả": "Suy giảm nặng" if t["severe"] else "Qua lọc",
                }
            )
            if any(k.startswith(s + ":") for k in feed.stale):
                item["Kết quả"] = "Cache cũ · kiểm tra lại"
        except (ValueError, TypeError, KeyError, OSError, IndexError) as e:
            item["Kết quả"] = "Thiếu dữ liệu · " + str(e)[:85]
        out.append(item)
        if "HTTP 429" in item["Kết quả"] or "HTTP 403" in item["Kết quả"]:
            break
    out.sort(key=lambda x: (x["Kết quả"] != "Qua lọc", x.get("Rủi ro", 100), -x["GTKL 20 (tỷ)"]))
    for item in out[:limit]:
        if item["Kết quả"] == "Qua lọc":
            item["Kết quả"] = "Ứng viên"
    return out


def history_growth(db: Any) -> dict[int, float]:

    years = []
    firm = db.book == "FCFF"
    for y in range(db.fy - 5, db.fy + 1):
        i = annual(db, db.symbol, "IS", y)
        base = (
            sum(field(i, k) for k in ("isa5", "isa9", "isa10")) * (1 - TAX)
            if firm
            else field(i, "isa22")
        )
        years.append((y, base * (1 - PARAMS[db.book].reinvest)))
    valid = {
        y: v / years[j - 1][1] - 1
        for j, (y, v) in enumerate(years)
        if j and min(v, years[j - 1][1]) > 0
    }
    check(len(valid) >= 3, "Thiếu 3 cặp dòng tiền dương liền năm để tính trung vị.")
    return valid


def settings(
    db: Any, g: float, wacc: float, ke: float, margin: float, terminal: float
) -> dict[str, float]:
    return {"g": g, "WACC": wacc, "Ke": ke, "Δ biên": margin, "g dài hạn": terminal}


def calculate(db: Any, p: dict[str, float]) -> dict[str, Any]:
    g, w, k, m, t = (p[x] / 100 for x in ("g", "WACC", "Ke", "Δ biên", "g dài hạn"))
    cases = [
        Case("Thận trọng", g - 0.04, w + 0.015, k + 0.015, t - 0.01),
        Case("Cơ sở", g, w, k, t),
        Case("Tích cực", g + 0.04, w - 0.015, k - 0.015, t + 0.005),
    ]
    result = value(db, db.symbol, cases, margin_delta=m)
    if db.book == "FCFE" and "payout" in p:
        from engines.retail_fcfe import dividend_value

        result["ddm"] = dividend_value(
            result["metrics"]["parent_NI"], result["shares"], p["payout"] / 100, k, t
        )
    return result
