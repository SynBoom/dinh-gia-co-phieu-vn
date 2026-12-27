import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any
from zipfile import ZipFile

from cafef_v3 import BASE, ENDPOINTS, Overview, read
from normalizer import check
from sector_policy import specialized
from sources import VND, Feed, now, sector
from v3_data import ROUTES, SAMPLE_DAY, replay

FLOORS = ("HOSE", "HNX", "UPCOM")
NEW = set("SSI BVH GMD REE CTD FPT PVS SHS IDC ACV VEA".split())
BRANCHES = {
    "BROKER": "8777",
    "INSURER": "8532 8536 8538 8575",
    "INFRA": "0573 2771 2773 2775 2777 2779 2799 5751 6535 6575 7535 7537 7573 7575 7577",
    "TECH": "9533 9537 9572 9574 9578",
    "BUILD": "2357 3728",
    "FCFF": "0533 0537 1771 1775 1779 5557",
    "FCFE": "2797 5377 5757",
}


def classify(s: str, icb: str) -> str:
    if branch := specialized(s, icb):
        return branch
    if s in ROUTES:
        return ROUTES[s]
    for branch, codes in BRANCHES.items():
        if icb in codes.split():
            return branch
    return str(sector(s, icb))


@lru_cache(maxsize=1)
def extra_data() -> dict[str, bytes]:
    file = Path(__file__).parent / "fixtures/v3/market.zip"
    check(
        hashlib.sha256(file.read_bytes()).hexdigest()
        == "909301911fe8e2a093d889b788e2aa2de127fd4f93b0f85f962fca521379bd8e",
        "MARKET_FIXTURE",
    )
    with ZipFile(file) as archive:
        data = {k: archive.read(k) for k in archive.namelist()}
    for name, body in replay().items():
        if "/" not in name and name.split("_")[1].split(".")[0] in ("IS", "BS", "CF", "vnd", "vs"):
            data[name.split(".")[0].replace("_vnd", "_shares")] = body
    return data


def overview_data(feed: Feed, s: str) -> Overview:
    def get(url: str) -> bytes:
        part = url.split("/")[-1].split(".")[0]
        if feed.demo:
            return extra_data()[s + "_" + part]
        key = "cafef3|" + url
        with LOCKS[hash(key) % len(LOCKS)]:
            cached = feed.store.get(key)
            if (
                part != "ChiSoTaiChinh"
                and cached
                and not feed.force
                and time.time() - cached[1] < 300
            ):
                return cached[0]
            body = feed.loader(url)
            check(json.loads(body).get("Success") is True, "CafeF")
            return feed.store.put(key, url, body)[0]

    if not feed.demo:
        with ThreadPoolExecutor(2) as pool:
            futures = {
                url: pool.submit(get, url)
                for k in ENDPOINTS
                if (url := f"{BASE}{k}.ashx?Symbol={s.lower()}")
            }
            return read(s, now().date(), lambda link: futures[link].result())
    return read(s, SAMPLE_DAY, get)


LOCKS = [Lock() for _ in range(64)]


class MarketFeed(Feed):
    floor = "HOSE"
    route = staticmethod(classify)

    def get(self, key: str, url: str, ttl: int, sample: Any = None, archive: Any = None) -> bytes:
        with LOCKS[hash(key) % len(LOCKS)]:
            return bytes(super().get(key, url, ttl, sample, archive))

    def catalog(self) -> dict[str, Any]:
        def rows(name: str, url: str) -> list[dict[str, Any]]:
            key = "v3_" + name
            payload = json.loads(self.get(key, url, 86400, lambda: extra_data()[name]))
            return [] if key in self.stale else list(payload["data"])

        try:
            industry = rows("icb", VND + "industry_classification?size=1000")
        except (ValueError, TypeError, KeyError, OSError):
            industry = []
        industry = [
            i
            for i in industry
            if isinstance(i, dict)
            and isinstance(i.get("codeList"), str)
            and re.fullmatch(r"[0-9]{4}", str(i.get("industryCode", "")))
            and "industryLevel" in i
        ]
        levels = {
            (s.strip(), str(i["industryLevel"])): str(i["industryCode"])
            for i in industry
            for s in i["codeList"].split(",")
        }
        codes = {
            s.strip(): (str(i["industryCode"]), i.get("vietnameseName") or "Chưa phân ngành")
            for i in industry
            if str(i["industryLevel"]) == "4"
            for s in (i.get("codeList") or "").split(",")
        }
        result = {}
        for floor in FLOORS:
            try:
                listed = rows(
                    floor, VND + f"stocks?q=floor:{floor}~type:STOCK~status:listed&size=1500"
                )
            except (OSError, ValueError, TypeError, KeyError):
                self.stale.append(floor)
                continue
            for row in listed:
                if not isinstance(row, dict) or not isinstance(row.get("code"), str):
                    continue
                s = row["code"]
                if (
                    row.get("floor") != floor
                    or row.get("type") != "STOCK"
                    or row.get("status") != "listed"
                    or not re.fullmatch("[A-Z0-9]{3}", s)
                ):
                    continue
                icb, title = codes.get(s, ("", "Chưa phân ngành"))
                check(s not in result, "Trùng mã giữa các sàn, cần cập nhật danh mục")
                result[s] = dict(
                    name=row.get("companyName") or s,
                    icb2=levels.get((s, "2")),
                    icb3=levels.get((s, "3")),
                    icb4=icb,
                    icb=icb,
                    industry=title,
                    book=classify(s, icb),
                    floor=floor,
                )
        return result

    def source(self, s: str, k: str) -> Any:
        if self.demo and s in NEW:
            b = extra_data()[s + "_" + k]
            self.meta[s + ":" + k] = {
                "sha256": hashlib.sha256(b).hexdigest(),
                "url": "fixture:" + s + "_" + k,
            }
            return b.decode("utf-8-sig") if k == "vs" else json.loads(b)
        return super().source(s, k)

    def tape(self) -> tuple[list[str], dict[str, dict[str, Any]]]:
        if self.demo and self.floor == "HOSE":
            return super().tape()
        check(self.floor in FLOORS, "Sàn")
        if self.demo:
            rows = [
                r for s in NEW for r in self.source(s, "price")["data"] if r["floor"] == self.floor
            ]
        else:
            days, old = self.store.tape(str(self.limit))
            existing = [r for r in old if r.get("floor") == self.floor]
            start = self.limit - timedelta(days=42)
            if len({r["date"] for r in existing}) == 20 and not self.force and len(days) == 20:
                start = max(start, date.fromisoformat(days[1]))
            rows = []
            while start <= self.limit:
                end = min(self.limit, start + timedelta(days=17))
                url = (
                    VND
                    + f"stock_prices?q=floor:{self.floor}~date:gte:{start}~date:lte:{end}~type:STOCK&sort=date:desc&size=20000"
                )
                body = self.get(f"{self.floor}:{start}:{end}:tape", url, 600)
                rows.extend(
                    x
                    for x in json.loads(body)["data"]
                    if x["floor"] == self.floor
                    and x["type"] == "STOCK"
                    and x["date"] <= str(self.limit)
                )
                start = end + timedelta(days=1)
            self.store.save_tape(rows)
            rows = existing + rows
        dates = sorted({x["date"] for x in rows}, reverse=True)[:20]
        check(
            len(dates) == 20 and (self.limit - datetime.fromisoformat(dates[0]).date()).days <= 6,
            "Thiếu lịch 20 phiên mới",
        )
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            if r["date"] in dates:
                out.setdefault(r["code"], {})[r["date"]] = r
        return dates, out
