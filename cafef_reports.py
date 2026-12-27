from calendar import monthrange
from datetime import date
from typing import Any

from normalizer import check, num

STANDARD = {
    "IS": {
        "10": "isa3",
        "11": "isa4",
        "20": "isa5",
        "23": "isa8",
        "25": "isa9",
        "26": "isa10",
        "60": "isa20",
        "61": "isa22",
    },
    "BS": {
        "110": "bsa2",
        "120": "bsa5",
        "131": "bsa9",
        "140": "bsa15",
        "270": "bsa53",
        "312": "bsa58",
        "320": "bsa56",
        "338": "bsa71",
        "400": "bsa78",
        "429": "bsa210",
    },
    "CF": {
        "HDKD_4": "cfa2",
        "HDKD_16": "cfa14",
        "HDKD_20": "cfa18",
        "HDDT_22": "cfa19",
        "HDTC_33": "cfa29",
        "HDTC_34": "cfa30",
        "HDTC_35": "cfa31",
        "HDTC_40": "opening",
        "HDTC_42": "closing",
    },
}
FIELDS = {
    "BANK": {
        "IS": {
            "3": "isb27",
            "6": "isb30",
            "24": "isb38",
            "14": "isb39",
            "16": "isb41",
            "21": "isa20",
            "26": "isa22",
        },
        "BS": {
            "130": "bsb98",
            "140": "bsb99",
            "160": "bsb103",
            "161": "bsb104",
            "170": "bsb106",
            "330": "bsb113",
            "300": "bsa53",
            "500": "bsa78",
            "700": "bsa210",
        },
        "CF": {"HDKD_27": "cfa18"},
    },
    "BROKER": {
        "IS": {
            "201": "isa22",
            "200": "isa20",
            "1": "iss115",
            "3": "iss120",
            "21": "iss124",
            "6": "iss42",
        },
        "BS": {"112": "bsa6", "114": "bss215", "400": "bsa78", "418": "bsa210", "440": "bsa53"},
        "CF": {"60": "cfa18"},
    },
    "INSURER": {
        "IS": {
            "2": "isi51",
            "8": "isi105",
            "15": "isi64",
            "16": "isi65",
            "41": "isi86",
            "42": "isi87",
            "61": "isa22",
            "60": "isa20",
        },
        "BS": STANDARD["BS"],
        "CF": {"HDKD_20": "cfa18"},
    },
}
NEGATIVE = {"isa4", "isa8", "isa9", "isa10", "isb39", "isb41", "iss124", "isi65", "isi86"}
Row = dict[str, Any]


def endpoint(s: str, book: str, k: str, t: str) -> str:
    if (book, k) in (("BROKER", "CF"), ("INSURER", "IS")):
        handler = "GetSecurityLcttDetail" if k == "CF" else "GetInsuranceKqkdDetail"
        return f"https://cafef.vn/du-lieu/Ajax/PageNew/{handler}.ashx?Symbol={s}&pageIndex=1&pageSize=8&TypeTime={t}"
    path = {
        "BS": "v2/BCTC/GetReportCDKT",
        "IS": "v1/BCTC/GetReportDetail",
        "CF": "v1/BCTC/GetReportLCTT",
    }[k]
    label = "KQKD" if k == "IS" else "ALL"
    return f"https://apiweb.cafef.vn/api/{path}?symbol={s}&pageIndex=1&pageSize=8&reportType={label}&TypeTime={t}"


def records(doc: Row, s: str, book: str, k: str) -> list[Row]:
    if (book, k) in (("BROKER", "CF"), ("INSURER", "IS")):
        check(doc["Success"] is True, "CafeF chi tiết")
        return [
            dict(
                year=r["Year"],
                quater=r["Quarter"],
                time=r["Time"],
                data=[
                    dict(code=i.get("Code", i.get("MaSo")), value=int(i["Value"]))
                    for i in r["Data"]
                    if i["Value"] not in (None, "")
                ],
            )
            for r in doc["Data"]
            if book != "INSURER" or r.get("UsesOldForm") is True
        ]
    check(doc["isSuccess"] is True, "CafeF")
    data = doc["value"]["data"]
    rows = [r for group in data for r in group["data"]] if k != "IS" else data
    check(all(r["symbol"] == s for r in rows), "CafeF sai mã")
    return list(rows)


def convert_table(
    doc: Row, s: str, book: str, k: str, t: str, day: date, observed: date
) -> list[Row]:
    fields = FIELDS.get(book, STANDARD)[k]
    periods: dict[tuple[int, int], Row] = {}
    for r in records(doc, s, book, k):
        y, q = r["year"], r["quater"]
        check(
            type(y) is int and type(q) is int and (q == 0 if t == "NAM" else 1 <= q <= 4),
            "CafeF sai kỳ",
        )
        check(r["time"] == (f"Q{q}-{y}" if q else str(y)), "CafeF nhãn kỳ")
        m = (q or 4) * 3
        if date(y, m, monthrange(y, m)[1]) > day:
            continue
        row = periods.setdefault(
            (y, q),
            dict(
                ticker=s,
                yearReport=y,
                lengthReport=q or 5,
                provider="CafeF",
                observedAt=str(observed),
                availableFor=str(day),
                reportScope=r.get("type"),
            ),
        )
        check(row["reportScope"] == r.get("type"), "CafeF khác phạm vi")
        for cell in r["data"]:
            key = fields.get(str(cell["code"]))
            if not key or cell.get("value") is None:
                continue
            check(key not in row, "CafeF trùng chỉ tiêu")
            v = num(cell["value"], key)
            row[key] = -v if key in NEGATIVE else v
    rows = []
    for (y, q), row in sorted(periods.items(), reverse=True):
        if k == "CF" and book not in FIELDS and q:
            if s == "CTD":
                continue
            if q > 1:
                previous = periods.get((y, q - 1), {})
                start = row.get("opening")
                if (
                    not start
                    or not previous.get("opening")
                    or abs(start - previous["opening"]) >= abs(start) * 0.01
                    or previous["reportScope"] != row["reportScope"]
                ):
                    continue
                for name in fields.values():
                    if name.startswith("cfa") and name in row:
                        if name not in previous:
                            del row[name]
                        else:
                            row[name] -= previous[name]
                row["fromYTD"] = True
        if k == "BS" and not row.get("bsa53"):
            continue
        rows.append(row)
    return rows


def tables(
    s: str, book: str, day: date, observed: date, docs: dict[tuple[str, str], Row]
) -> dict[str, Any]:
    check(0 <= (observed - day).days <= 7, "CafeF chỉ hỗ trợ ảnh chụp hiện tại")
    data = {}
    for k in STANDARD:
        rows = {
            g: convert_table(docs[k, t], s, book, k, t, day, observed)
            for t, g in (("NAM", "years"), ("QUY", "quarters"))
        }
        check(rows["years"], "CafeF thiếu bảng năm " + k)
        data[k] = {"data": rows}
    for group in ("years", "quarters"):
        scopes: dict[tuple[int, int], str] = {}
        for part in data.values():
            for row in part["data"][group]:
                scope = row["reportScope"]
                if scope is not None:
                    key = (row["yearReport"], row["lengthReport"])
                    check(scopes.setdefault(key, scope) == scope, "CafeF lệch phạm vi báo cáo")
    return data
