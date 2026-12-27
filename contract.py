"""Closed vocabulary contract. Only deterministic rendering can introduce numbers."""

import math
import re
from datetime import date
from typing import Any
from urllib.parse import urlsplit

from evidence import priority
from normalizer import ROOT as ROOT
from normalizer import annual, field
from valuation import RED, route

HOSTS = {
    "HPG": "hoaphat.com.vn",
    "MWG": "mwg.vn",
    "PNJ": "pnj.com.vn",
    "VNM": "vinamilk.com.vn",
    "DGW": "digiworld.com.vn",
    "FRT": "frt.vn",
}
SECTOR = {
    "FCFF": ("ROIC", "capex_da", "FCFF_FY", "EBIT", "maintenance_estimate", "owner_earnings_proxy"),
    "FCFE": (
        "CFO_NI",
        "inventory_turns",
        "gross_margin",
        "capex_da",
        "FCFE_FY",
        "owner_earnings_proxy",
    ),
}
QUESTIONS = {
    "FCFF": [
        "Đầu tư mới hay duy trì?",
        "ROIC có bù chi phí vốn?",
        "Khấu hao hoặc biên thép theo chu kỳ có làm sai lệch dòng tiền?",
    ],
    "FCFE": [
        "Dòng tiền có theo kịp lợi nhuận?",
        "Vòng quay tồn kho và biên gộp chịu áp lực nào?",
        "Nghĩa vụ thuê hoặc bảo lãnh có thể hút tiền?",
    ],
}

EVENTS = {
    "NOTICE_FCFF": (
        "FCFF",
        "Thông báo chưa đủ căn cứ để sửa giả định sản xuất. Đọc công bố gốc.",
        ("HOLD",),
        ("HOLD",),
    ),
    "NOTICE_FCFE": (
        "FCFE",
        "Chưa có bằng chứng từ tiêu đề để thay đổi dự báo dòng tiền bán lẻ.",
        ("HOLD",),
        ("HOLD",),
    ),
    "ENERGY": (
        "FCFF",
        "Kiểm tra chi phí năng lượng khi dự án vận hành. Chưa có bằng chứng về tiết kiệm thực tế.",
        ("HOLD",),
        ("HOLD", "UP"),
    ),
    "CAPACITY": (
        "FCFF",
        "Kiểm tra tốc độ sử dụng công suất và vốn đầu tư.",
        ("HOLD", "UP"),
        ("HOLD", "DOWN"),
    ),
    "GUARANTEE": (
        "FCFE",
        "Kiểm tra nghĩa vụ bảo lãnh trước khi đánh giá dòng tiền. Chưa có căn cứ điều chỉnh biên gộp.",
        ("HOLD", "DOWN"),
        ("HOLD",),
    ),
    "INVENTORY": (
        "FCFE",
        "Kiểm tra tồn kho chậm luân chuyển và trích lập dự phòng.",
        ("HOLD", "DOWN"),
        ("HOLD", "DOWN"),
    ),
    "EXPANSION": (
        "FCFE",
        "Kiểm tra hiệu quả cửa hàng, chi phí thuê và vốn lưu động.",
        ("HOLD", "UP"),
        ("HOLD", "DOWN"),
    ),
}

BANDS = {"HOLD": [0, 0], "UP": [0, 50], "DOWN": [-50, 0]}
WARN = {
    "HEAVY_CAPEX": (
        "capex_da",
        "Chi đầu tư vượt khấu hao. Cần tách vốn mở rộng trước khi ước lượng chi duy trì.",
    ),
    "LOW_SPEND": (
        "capex_da",
        "Chi đầu tư dưới khấu hao. Cần kiểm tra tính đại diện của chi duy trì.",
    ),
    "CASH_GAP": (
        "CFO_NI",
        "Lợi nhuận chưa chuyển tương ứng thành tiền. Kiểm tra biến động vốn lưu động.",
    ),
    "NEGATIVE_FCFF": ("FCFF_FY", "FCFF lịch sử âm. Kiểm tra khả năng chuyển sang tạo tiền."),
    "STALE": ("report_end", "Báo cáo năm đã cũ so với giá. Kiểm tra kỳ mới trước khi sử dụng."),
}


def need(ok, code):
    if not ok:
        raise ValueError(code)


def obj(**items):
    return dict(type="object", properties=items, required=list(items), additionalProperties=False)


def string(options=None):
    return {"type": "string", **({"enum": list(options)} if options is not None else {})}


def schema(label, fields):
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": label, **fields}


def matches(x, s):
    """Validate the exact subset used below, including closed objects."""
    t = s["type"]
    if t == "object":
        need(
            type(x) is dict and set(x) == set(s["required"]) == set(s["properties"]), "SCHEMA_KEYS"
        )
        for k, v in x.items():
            matches(v, s["properties"][k])
    elif t == "array":
        need(type(x) is list and len(x) >= s["minItems"], "SCHEMA_ARRAY")
        for v in x:
            matches(v, s["items"])
    elif t == "number":
        need(type(x) in (float, int) and math.isfinite(x), "SCHEMA_NUMBER")
    elif t == "string":
        need(type(x) is str and x.strip() and ("enum" not in s or x in s["enum"]), "SCHEMA_STRING")
    else:
        raise ValueError("UNSUPPORTED_SCHEMA")


def array(item, n=1):
    return dict(type="array", items=item, minItems=n)


EVENT = obj(
    id=string(),
    symbol=string(),
    kind=string(EVENTS),
    url=string(),
    published=string(),
    summary=string(),
)


def input_schema(book):
    fields = obj(
        symbol=string(),
        as_of=string(),
        book=string([book]),
        report_end=string(),
        metrics=obj(**{k: {"type": "number"} for k in SECTOR[book]}),
        flags=array(string(), 0),
        event=EVENT,
        questions=array(string()),
        allowed_warnings=array(string(WARN)),
        growth_options=array(string(BANDS)),
        margin_options=array(string(BANDS)),
    )
    return schema("HOSE " + book + " input", fields)


def output_schema():
    adj = obj(ref=string(), metric=string(["ROIC", "CFO_NI", "gross_margin"]), band=string(BANDS))
    return schema(
        "HOSE review",
        obj(
            symbol=string(),
            event=obj(ref=string(), impact=string(EVENTS)),
            warning=obj(code=string(WARN), metric=string(sorted({v[0] for v in WARN.values()}))),
            growth=adj,
            margin=adj,
        ),
    )


OUTPUT = output_schema()


ISSUES = {
    "CAPEX_SIGN": ("cfa19", "Chi đầu tư năm có dấu bất thường. Đối chiếu báo cáo gốc."),
    "DA_SIGN": ("cfa2", "Khấu hao không dương. Đối chiếu báo cáo gốc."),
}
DIAG_OUTPUT = schema(
    "HOSE blocked accounting review",
    obj(
        symbol=string(),
        event=obj(ref=string(), impact=string(EVENTS)),
        warning=obj(code=string(ISSUES), metric=string(["cfa19", "cfa2"])),
    ),
)
DIAG_INPUT = schema(
    "HOSE blocked accounting input",
    obj(
        symbol=string(),
        book=string(SECTOR),
        as_of=string(),
        report_end=string(),
        event=EVENT,
        diagnostic=string(["ACCOUNTING"]),
        metrics=obj(cfa19={"type": "number"}, cfa2={"type": "number"}),
        allowed_warnings=array(string(ISSUES)),
    ),
)


def diagnostic(db: Any) -> dict[str, Any]:
    """No valuation object or model assumptions when a hard stop is active."""
    cf = annual(db, db.symbol, "CF", db.fy)
    amounts = {k: field(cf, k) for k in ("cfa19", "cfa2")}
    need(amounts["cfa19"] >= 0 or amounts["cfa2"] <= 0, "NO_ANOMALY")
    return dict(
        symbol=db.symbol,
        method=db.book,
        as_of=str(db.asof),
        report_end=f"{db.fy}-12-31",
        metrics=amounts,
        diagnostic="ACCOUNTING",
    )


def packet(q, news):
    if q.get("method") in ("BANK", "REAL_ESTATE"):
        import v2_critic

        return v2_critic.packet(q, news)
    s = q["symbol"]
    book = q["method"]
    need(bool(re.fullmatch("[A-Z0-9]{3}", s)) and book in SECTOR, "QUANT_SCOPE")
    if s in HOSTS:
        need(book == route(s), "SECTOR_MISMATCH")
    cutoff = date.fromisoformat(q["as_of"])
    need(date.fromisoformat(q["report_end"]) <= cutoff, "QUANT_SCOPE")
    valid = []
    for ev in news:
        if ev.get("symbol") != s:
            continue
        matches(ev, EVENT)
        host = urlsplit(ev["url"])
        allowed_hosts = {"cafef.vn", "staticfile.hsx.vn", "www.hsx.vn"}
        if s in HOSTS:
            allowed_hosts.update([HOSTS[s], "www." + HOSTS[s]])
        if host.scheme != "https" or host.netloc not in allowed_hosts:
            continue
        if (
            ev["published"] <= q["report_end"]
            or not 0 <= (cutoff - date.fromisoformat(ev["published"])).days <= 90
        ):
            continue
        if not re.fullmatch("[A-Z_]{3,64}", ev["id"]) or len(ev["summary"]) > 500:
            continue
        if EVENTS[ev["kind"]][0] == book:
            valid.append(ev)
    need(valid, "NO_RECENT_NEWS")
    need(len({v["id"] for v in valid}) == len(valid), "DUPLICATE_NEWS")
    e = max(valid, key=priority)
    if q.get("diagnostic") == "ACCOUNTING":
        amounts = q["metrics"]
        allowed = []
        if amounts["cfa19"] >= 0:
            allowed.append("CAPEX_SIGN")
        if amounts["cfa2"] <= 0:
            allowed.append("DA_SIGN")
        data = dict(
            symbol=s,
            book=book,
            as_of=q["as_of"],
            report_end=q["report_end"],
            event=e,
            diagnostic="ACCOUNTING",
            metrics=amounts,
            allowed_warnings=allowed,
        )
        matches(data, DIAG_INPUT)
        return data

    ttm = q.get("basis") == "TTM"
    m = {k: q["metrics"][k.replace("_FY", "_TTM") if ttm else k] for k in SECTOR[book]}
    warnings = []
    if m["capex_da"] > 1:
        warnings.append("HEAVY_CAPEX")
    if m["capex_da"] < 1:
        warnings.append("LOW_SPEND")
    if book == "FCFE" and m["CFO_NI"] < 0.5:
        warnings.append("CASH_GAP")
    if book == "FCFF" and m["FCFF_FY"] < 0:
        warnings.append("NEGATIVE_FCFF")
    if RED in q["flags"]:
        warnings.append("STALE")
    need(warnings, "NO_VERIFIABLE_WARNING")
    _, _, g, b = EVENTS[e["kind"]]
    data = dict(
        symbol=s,
        as_of=q["as_of"],
        book=book,
        report_end=q["report_end"],
        metrics=m,
        flags=q["flags"]
        + (
            ["TTM · Trường _FY trong hợp đồng AI dùng 4 quý kết thúc ngày " + q["report_end"]]
            if ttm
            else []
        ),
        event=e,
        questions=QUESTIONS[book],
        allowed_warnings=warnings,
        growth_options=list(g),
        margin_options=list(b),
    )
    matches(data, input_schema(book))
    return data


def validate(x, p):
    if p.get("book") in ("BANK", "REAL_ESTATE"):
        import v2_critic

        return v2_critic.validate(x, p)
    blocked = p.get("diagnostic") == "ACCOUNTING"
    matches(x, DIAG_OUTPUT if blocked else OUTPUT)
    ev = p["event"]
    need(
        x["symbol"] == p["symbol"] and x["event"] == dict(ref=ev["id"], impact=ev["kind"]),
        "EVENT_REF",
    )
    w = x["warning"]
    code = w["code"]
    metric, note = (ISSUES if blocked else WARN)[code]
    need(code in p["allowed_warnings"] and w["metric"] == metric, "WARNING_REF")

    ttm = any(flag.startswith("TTM · ") for flag in p.get("flags", []))
    if ttm and code == "STALE":
        note = "Báo cáo TTM đã cũ so với giá. Kiểm tra kỳ mới trước khi sử dụng."

    def cite(k):
        v = p["report_end"] if k == "report_end" else p["metrics"][k]
        if ttm:
            return dict(
                ref=f"{p['symbol']}/TTM-{p['report_end']}/{k.replace('_FY', '_TTM')}", observed=v
            )
        return dict(ref=f"{p['symbol']}/FY{p['report_end'][:4]}/{k}", observed=v)

    if blocked:
        return dict(
            event=ev, warning=dict(code=code, text=note, evidence=cite(metric)), blocked=True
        )
    out = dict(
        event=dict(**ev, impact=EVENTS[ev["kind"]][1]),
        warning=dict(code=code, text=note, evidence=cite(metric)),
        flags=list(p["flags"]),
    )
    for name in ["growth", "margin"]:
        item = x[name]
        key = "ROIC" if p["book"] == "FCFF" else ("CFO_NI" if name == "growth" else "gross_margin")
        need(
            item["ref"] == ev["id"]
            and item["metric"] == key
            and item["band"] in p[name + "_options"],
            "BAND_REF",
        )
        out[name] = dict(
            variable=(
                p["book"] + " growth"
                if name == "growth"
                else ("operating margin" if p["book"] == "FCFF" else "gross margin")
            ),
            sensitivity_bp=list(BANDS[item["band"]]),
            event_ref=ev["id"],
            source=ev["url"],
            evidence=cite(key),
            applied=False,
            basis="Khoảng thử do cấu hình quy định, không phải số liệu do doanh nghiệp công bố.",
        )
    return out
