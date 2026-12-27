import json
from calendar import monthrange
from datetime import date
from typing import Any

from normalizer import check, num

MODELS = {
    "BANK": 101,
    "BROKER": 89,
    "INSURER": 411,
    "HOLDING": 1,
    "FCFF": 1,
    "FCFE": 1,
    "REAL_ESTATE": 1,
    "BUILD": 1,
    "TECH": 1,
    "INFRA": 1,
}
EQUITY = {14000: "bsa78", 14240: "bsa210", 12700: "bsa53", 11100: "bsa2"}
PROFIT = {23000: "isa22", 23003: "isa20"}
GENERAL = {
    1: {
        **EQUITY,
        11200: "bsa5",
        11400: "bsa15",
        13110: "bsa56",
        13130: "bsa58",
        13340: "bsa71",
        11310: "bsa9",
        11210: "bsa6",
        13330: "bsa70",
    },
    2: {
        **PROFIT,
        21001: "isa3",
        22100: "isa4",
        23100: "isa5",
        22510: "isa8",
        22110: "isa9",
        22200: "isa10",
    },
    3: {
        31170: "cfa14",
        32000: "cfa18",
        32100: "cfa19",
        22230: "cfa2",
        33300: "cfa29",
        33400: "cfa30",
        33500: "cfa31",
    },
    101: {
        **EQUITY,
        412000: "bsb103",
        412100: "bsb104",
        412300: "bsb106",
        413300: "bsb113",
        411400: "bsb98",
        411500: "bsb99",
    },
    102: {
        **PROFIT,
        421900: "isb27",
        423200: "isb30",
        421701: "isb38",
        22200: "isb39",
        422900: "isb41",
    },
    103: {32000: "cfa18", 32100: "cfa19"},
    89: {**EQUITY, 11210: "bsa6", 700001: "bss215"},
    90: {**PROFIT, 700039: "iss115", 700044: "iss120", 700046: "iss124", 621110: "iss42"},
    91: {32000: "cfa18", 31170: "cfa14"},
    411: {**EQUITY, 11210: "bsa6"},
    412: {
        **PROFIT,
        21440: "isi105",
        21410: "isi51",
        21001: "isi64",
        22140: "isi65",
        22160: "isi86",
        23100: "isi87",
    },
    413: {32000: "cfa18", 31170: "cfa14"},
}
EXPENSES = {"isa4", "isa8", "isa9", "isa10", "isb39", "isb41", "iss124", "isi65", "isi86"}
SECTIONS = ("BS", "IS", "CF")


def convert(symbol: str, book: str, day: date, pages: dict[str, bytes]) -> dict[str, Any]:
    result: dict[str, Any] = {k: {"data": {"years": [], "quarters": []}} for k in SECTIONS}
    family = MODELS.get(book)
    for kind, group in (("ANNUAL", "years"), ("QUARTER", "quarters")):
        page = json.loads(pages[kind])
        rows = page["data"]
        check(rows and page.get("currentPage", 1) == 1, "VNDIRECT thiếu trang đầu")
        last = min(x["fiscalDate"] for x in rows) if page.get("totalPages", 1) > 1 else None
        parts: dict[tuple[str, str], dict[str, Any]] = {}
        for x in rows:
            check(x["code"] == symbol and x["reportType"] == kind, "VNDIRECT sai mã hoặc kỳ")
            ds = x["fiscalDate"]
            end = date.fromisoformat(ds)
            if end.year < day.year - 10 or end > day or ds == last:
                continue
            check(
                end.month % 3 == 0
                and end.day == monthrange(end.year, end.month)[1]
                and (kind != "ANNUAL" or end.month == 12),
                "VNDIRECT sai niên độ",
            )
            m = num(x["modelType"], "modelType")
            check(m in GENERAL, "VNDIRECT chưa xác minh mẫu báo cáo")
            if family is None:
                family = next(a for a in set(MODELS.values()) if a <= m <= a + 2)
            check(family <= m <= family + 2, "VNDIRECT sai mẫu ngành")
            code = num(x["itemCode"], "itemCode")
            key = GENERAL[int(m)].get(int(code))
            if key is None:
                continue
            check(code == int(code), "itemCode")
            section = SECTIONS[int(m) - family]
            row = parts.setdefault(
                (ds, section),
                dict(
                    ticker=symbol,
                    yearReport=end.year,
                    lengthReport=5 if kind == "ANNUAL" else end.month // 3,
                    publicDate=ds,
                    updateDate=ds,
                    provider="VNDIRECT",
                ),
            )
            check(key not in row, "VNDIRECT trùng chỉ tiêu")
            created = date.fromisoformat(x["createdDate"][:10])
            modified = date.fromisoformat((x.get("modifiedDate") or x["createdDate"])[:10])
            check(max(created, modified) >= end, "VNDIRECT ngày không hợp lệ")
            stamp = max(created, modified).isoformat()
            row["publicDate"] = row["updateDate"] = max(row["publicDate"], stamp)
            val = num(x["numericValue"], key)
            row[key] = -val if key in EXPENSES else val
        for (_ds, section), row in sorted(parts.items(), reverse=True):
            if row["updateDate"] <= day.isoformat():
                result[section]["data"][group].append(row)
        for section in SECTIONS:
            check(result[section]["data"][group], f"VNDIRECT thiếu {section} {kind}")
    return result
