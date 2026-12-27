import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Any

from cafef_v3 import count
from normalizer import check, coalesce, num
from share_sources import document

ERRORS = (ValueError, TypeError, KeyError, OSError, IndexError, AttributeError, ArithmeticError)


def vietstock(s: str, page: str) -> dict[str, Any]:
    title = re.search(r"<title>" + s + r":\s*([^<|]+)", html.unescape(page))
    if not title:
        return {}
    result: dict[str, Any] = {"name": title[1].split(" - ")[0]}
    try:
        trade = json.JSONDecoder().raw_decode(page.split("_stockTrade=(", 1)[1])[0]
        d = datetime.strptime(trade["TradingDate"][:10], "%d/%m/%Y").date()
        if trade["StatusName"] == "Kết thúc phiên":
            result["session"] = d
            for field, k in (
                ("RoomConLai", "RemainRoomValue"),
                ("KhoiLuongNNMua", "F_BuyVol"),
                ("KhoiLuongNNBan", "F_SellVol"),
            ):
                try:
                    n = float(str(trade[k]).replace(",", ""))
                    if n >= 0 and (field != "RoomConLai" or n <= 100):
                        result[field] = n
                except ERRORS:
                    continue
            result["quote"] = tuple(
                int(trade[k].replace(",", "")) / 1000
                for k in ("ClosePrice", "LowestPrice", "HighestPrice")
            )
    except ERRORS:
        pass
    return result


def dividends(rows: Any, s: str, day: date) -> dict[str, Any] | None:
    if not isinstance(rows, list):
        return None
    candidates: list[dict[str, Any]] = []
    for row in rows:
        try:
            d = datetime.strptime(row["date"], "%d/%m/%Y").date()
            if (
                row["ticker"] == s
                and d <= day
                and isinstance(row["content"], str)
                and row["content"].strip()
            ):
                candidates.append(dict(day=str(d), text=[row["content"]]))
        except ERRORS:
            continue
    return max(candidates, key=lambda x: x["day"], default=None)


def collect(feed: Any, s: str, listed: dict[str, Any]) -> dict[str, Any]:
    check(re.fullmatch("[A-Z0-9]{3}", s), "Mã không hợp lệ")

    def get(k: str) -> Any:
        try:
            if k in ("Vietcap", "Simplize"):
                return document(k, s, feed.loader)
            body = feed.source(s, k)
            if s + ":" + k not in feed.stale:
                return body
        except ERRORS:
            pass
        return None

    keys = ("vs", "price", "cafe", "shares")
    with ThreadPoolExecutor(5) as pool:
        data = dict(zip(keys, pool.map(get, keys), strict=True))
        vc, sim = pool.map(get, ("Vietcap", "Simplize"))
    vc, sim = vc or {}, sim or {}
    listed = dict(listed)
    if listed.get("name") == s:
        listed.pop("name")
    if listed.get("industry") == "Chưa phân ngành":
        listed.pop("industry")
    vs = vietstock(s, data["vs"] or "")
    floor = {"VNINDEX": "HOSE", "HNXINDEX": "HNX", "UPCOMINDEX": "UPCOM"}.get(
        str(vc.get("comGroupCode"))
    )
    rows = {
        "Vietcap": {
            "name": vc.get("viOrganName"),
            "floor": floor,
            "industry": vc.get("sectorVn"),
            **{f"icb{i}": vc.get(f"icbCodeLv{i}") for i in (2, 3, 4)},
        },
        "VNDIRECT": dict(listed, icb4=listed.get("icb4") or listed.get("icb")),
        "Simplize": {
            "name": sim.get("nameVi"),
            "floor": sim.get("stockExchange"),
            "latest": dividends(sim.get("dividendPayment"), s, feed.limit),
        },
        "Vietstock": vs,
    }
    if vs.get("session") != feed.limit and (
        "session" not in vs or not 0 <= (feed.limit - vs["session"]).days <= 6
    ):
        rows["Vietstock"] = {"name": vs.get("name")}
    try:
        stamp = datetime.strptime(sim["priceTimeStamp"], "%d/%m/%Y %H:%M:%S")
        if 0 <= (feed.limit - stamp.date()).days <= 6 and (stamp.hour, stamp.minute) >= (15, 0):
            rows["Simplize"]["sim_quote"] = (
                stamp.date(),
                tuple(num(sim[k], k) / 1000 for k in ("priceClose", "priceLow", "priceHigh")),
            )
    except ERRORS:
        pass
    info, origins = coalesce(rows)
    check(listed or (vc.get("listing") is True and floor), "Chưa xác nhận cổ phiếu đang giao dịch")
    check("floor" in info, "Thiếu sàn giao dịch")
    info.setdefault("name", s)
    info.setdefault("industry", "Chưa phân ngành")
    info["icb"] = str(info.get("icb4", ""))
    data["votes"] = {}
    for k, n in (
        ("Vietcap", vc.get("numberOfSharesMktCap")),
        ("Simplize", sim.get("outstandingSharesValue")),
    ):
        try:
            data["votes"][k] = count(n)
        except ERRORS:
            continue
    data.update(info=info, origins=origins)
    return data


def quotes(
    data: dict[str, Any], s: str, limit: date
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    info = data["info"]
    a, b = [], []
    try:
        for r in data["price"]["data"]:
            try:
                if (
                    r["code"] == s
                    and r["floor"] == info["floor"]
                    and r["type"] == "STOCK"
                    and date.fromisoformat(r["date"]) <= limit
                    and (r.get("nmVolume") is None or num(r["nmVolume"], "volume") >= 0)
                ):
                    a.append(r)
            except ERRORS:
                continue
    except ERRORS:
        pass
    try:
        for r in data["cafe"]["Data"]["Data"]:
            try:
                if (
                    r["Symbol"] == s
                    and datetime.strptime(r["Ngay"], "%d/%m/%Y").date() <= limit
                    and r.get("KhoiLuongKhopLenh", 1) > 0
                ):
                    b.append(r)
            except ERRORS:
                continue
    except ERRORS:
        pass
    days = sorted((r["date"] for r in a if r.get("nmVolume", 1) != 0), reverse=True)
    other = sorted((str(datetime.strptime(r["Ngay"], "%d/%m/%Y").date()) for r in b), reverse=True)
    check(not days or not other or days[0] == other[0], "Lệch phiên giữa CafeF và VNDIRECT")
    check(len(days) == len(set(days)) and len(other) == len(set(other)), "Trùng phiên")
    if (
        not days
        and not other
        and info.get("sim_quote")
        and info.get("session") == info["sim_quote"][0]
    ):
        days = [str(info["session"])]
    return {"data": a}, {"Data": {"Data": b}}, days or other
