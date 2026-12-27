"""Public GET endpoints. Cache raw bytes before parsing into application records."""

import gzip
import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from types import SimpleNamespace
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import yaml

from cafef_reports import endpoint, tables
from company_profile import collect, quotes
from engines.registry import ENGINES, SUPPORTED
from normalizer import ROOT, Block, D, Frozen, check, digest, report
from sector_policy import reserved
from store import Store, pack
from vnd_reports import convert

VN = timezone(timedelta(hours=7))
VND = "https://api-finfo.vndirect.com.vn/v4/"
CAFE = "https://cafef.vn/du-lieu/Ajax/"
VC = "https://trading.vietcap.com.vn/api/iq-insight-service/v1/company/"
PLAY = yaml.safe_load((ROOT / "sector_playbooks.yaml").read_text("utf8"))
CONFIG = yaml.safe_load((ROOT / "config.yaml").read_text("utf8"))
FROZEN = f"Windows · {D:%d/%m/%Y}"
ONLINE = "Trực tuyến"
SECTIONS = {"IS": "INCOME_STATEMENT", "BS": "BALANCE_SHEET", "CF": "CASH_FLOW"}


def now() -> datetime:
    return datetime.now(VN)


def cutoff(t):
    return t.date() if (t.hour, t.minute) >= (15, 15) else t.date() - timedelta(days=1)


@lru_cache(maxsize=1)
def frozen():
    return Frozen()


def fetch(url: str) -> bytes:
    host = urlsplit(url).hostname or ""
    if host.endswith(".vndirect.com.vn"):
        origin = "https://dstock.vndirect.com.vn"
    elif host.endswith(".cafef.vn"):
        origin = "https://cafef.vn"
    else:
        origin = "https://" + host
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*"
        if ".ashx" in url or host.startswith(("api", "dchart", "trading"))
        else "text/html,application/xhtml+xml,*/*;q=0.8",
        "Origin": origin,
        "Referer": origin + "/",
    }
    for i in range(2):
        try:
            with urlopen(Request(url, headers=headers), timeout=17) as r:
                data = bytes(r.read(24_000_001))
                check(0 < len(data) <= 24_000_000, "Phản hồi vượt giới hạn")
                return data
        except HTTPError as exc:
            if exc.code in (403, 429, 503):
                raise Block("Nguồn giới hạn truy cập HTTP " + str(exc.code)) from None
            if exc.code not in (502, 503, 504) or i:
                raise
        except OSError:
            if i:
                raise
        time.sleep(1.5)
    raise Block("Không nhận được dữ liệu")


def sector(s: str, code: str) -> str:
    from sector_policy import specialized

    if special := specialized(s, code):
        return special
    group = reserved(s, code)
    if group:
        return group if PLAY[group]["enabled"] else "SKIP"
    if s in PLAY["override"]:
        return str(PLAY["override"][s])
    for book in reversed(ENGINES):
        if code in PLAY[book]["icb"].split():
            return book
    return "SKIP"


def validate_raw(key, b):
    part = key.split(":")[-1]
    if part == "vs":
        check(
            ("<title>" + key.split(":")[0] + ":") in b.decode("utf-8-sig"), "Vietstock trả sai mã"
        )
    elif part.startswith("news"):
        check(b"divEvents" in b, "Không nhận diện được trang tin CafeF")
    else:
        obj = json.loads(b)
        if ":cfstat:" in key:
            check(
                (obj.get("isSuccess") is True and obj.get("value", {}).get("data"))
                or (obj.get("Success") is True and obj.get("Data")),
                "CafeF thiếu bảng",
            )
        elif part in SECTIONS:
            check(
                obj["data"]["years"]
                and all(x["ticker"] == key.split(":")[0] for x in obj["data"]["years"]),
                "BCTC rỗng hoặc sai mã",
            )
        elif part == "cafe":
            check(obj["Data"]["Data"], "CafeF thiếu giá")
        else:
            check(obj.get("data") or part == "tape", "Nguồn trả rỗng")
            check(
                obj.get("totalPages", 1) <= 1
                or part in ("payout", "shares", "price", "ANNUAL", "QUARTER"),
                "Thiếu trang dữ liệu",
            )
    return b


class Feed:
    def __init__(
        self, store: Store, mode: str, force: bool = False, loader: Callable[[str], bytes] = fetch
    ) -> None:
        self.store, self.mode, self.force, self.loader = store, mode, force, loader
        self.demo = mode == FROZEN
        self.limit = D if self.demo else cutoff(now())
        self.memo: dict[str, bytes] = {}
        self.meta: dict[str, Any] = {}
        self.stale: list[str] = []
        self.calls = 0
        self.backup: dict[str, dict[str, Any]] = {}
        self.books: dict[str, str] = {}
        self.restricted: dict[str, int] = {}
        self.report_days: dict[str, date] = {}

    def get(self, key: str, url: str, ttl: int, sample: Any = None, archive: Any = None) -> bytes:
        if key in self.memo:
            return self.memo[key]
        tag = self.mode + "|" + key
        row = self.store.get(tag)
        if not row or (
            not self.demo
            and (self.force or key.endswith((":shares", ":vs")) or time.time() - row[1] > ttl)
        ):
            try:
                if self.demo:
                    check(sample is not None, "Mã ngoài bộ Windows")
                    b = sample()
                else:
                    self.calls += 1
                    b = self.loader(url)
                validate_raw(key, b)
                row = self.store.put(tag, "fixture:" + key if self.demo else url, b, archive)
            except (ValueError, OSError, KeyError, IndexError, TypeError) as e:
                status = (
                    e.code
                    if isinstance(e, HTTPError)
                    else next((v for v in (403, 429, 503) if f"HTTP {v}" in str(e)), None)
                )
                if url.startswith(VC) and (
                    status in (403, 429, 503) or not row or isinstance(e, (TimeoutError, HTTPError))
                ):
                    self.restricted[key.split(":")[0]] = status or 0
                    raise Block(f"Vietcap HTTP {status}") from None
                if not row or ":vnd:" in key or key.endswith((":shares", ":vs")):
                    raise Block(f"{key} · {str(e)[:140]}") from None
                self.stale.append(key)
        self.meta[key] = {
            "sha256": row[2],
            "time": datetime.fromtimestamp(row[1], VN).isoformat(),
            "url": ("fixture:" + key if self.demo else url),
            "stale": key in self.stale,
        }
        self.memo[key] = row[0]
        return row[0]

    def extra(self, name):
        b = (ROOT / "sample" / (name + ".gz")).read_bytes()
        sig = json.loads((ROOT / "sample/manifest.json").read_bytes())["files"][name + ".gz"]
        check(digest(b) == sig, "Sai checksum dữ liệu bổ sung")
        return gzip.decompress(b)

    def catalog(self):
        a = json.loads(
            self.get(
                "stocks",
                VND + "stocks?q=floor:HOSE~type:STOCK~status:listed&size=1500",
                86400,
                lambda: self.extra("stocks"),
            )
        )["data"]
        b = json.loads(
            self.get(
                "icb", VND + "industry_classification?size=1000", 86400, lambda: self.extra("icb")
            )
        )["data"]
        codes = {
            s.strip(): (i["industryCode"], i["vietnameseName"])
            for i in b
            if str(i["industryLevel"]) == "4"
            for s in (i.get("codeList") or "").split(",")
        }
        result = {}
        for r in a:
            s = r["code"]
            if (
                r["floor"] == "HOSE"
                and r["type"] == "STOCK"
                and r["status"] == "listed"
                and re.fullmatch("[A-Z0-9]{3}", s)
            ):
                code, label = codes.get(s, ("", "Chưa phân ngành"))
                result[s] = dict(
                    name=r["companyName"], icb=code, industry=label, book=sector(s, code)
                )
        return result

    def tape(self) -> tuple[list[str], dict[str, dict[str, Any]]]:

        if self.demo:
            rows = json.loads(self.get("tape", "", 0, lambda: self.extra("hose")))["data"]
        else:
            days, _previous = self.store.tape(str(self.limit))
            start = (
                days[1]
                if len(days) == 20 and not self.force
                else str(self.limit - timedelta(days=44))
            )
            start = max(start, str(self.limit - timedelta(days=44)))
            url = (
                VND
                + f"stock_prices?q=floor:HOSE~date:gte:{start}~type:STOCK&sort=date:desc&size=20000"
            )
            try:
                b = self.get(
                    str(self.limit) + ":tape",
                    url,
                    1800 if days and days[0] == str(self.limit) else 300,
                )
                fresh = [
                    x
                    for x in json.loads(b)["data"]
                    if x["floor"] == "HOSE"
                    and x["type"] == "STOCK"
                    and x["date"] <= str(self.limit)
                ]
                check(fresh, "Không có phiên mới hợp lệ")
                self.store.save_tape(fresh)
            except Block:
                if len(days) < 20:
                    raise
                self.stale.append("tape")
            _, rows = self.store.tape(str(self.limit))
        dates = sorted({x["date"] for x in rows if x["date"] <= str(self.limit)}, reverse=True)[:20]
        check(len(dates) == 20, "Chưa đủ lịch 20 phiên")
        check(
            (self.limit - datetime.fromisoformat(dates[0]).date()).days <= 6,
            "Lịch giao dịch quá cũ",
        )
        result: dict[str, dict[str, object]] = {}
        for r in rows:
            if r["date"] in dates and r["floor"] == "HOSE" and r["type"] == "STOCK":
                result.setdefault(r["code"], {})[r["date"]] = r
        return dates, result

    def news_page(self, s: str, page: int) -> str:
        check(not self.demo and 2 <= page <= 10 and re.fullmatch("[A-Z0-9]{3}", s), "PAGE")
        url = (
            CAFE
            + f"Events_RelatedNews_New.aspx?symbol={s}&floorID=0&configID=0&PageIndex={page}&PageSize=50&Type=0"
        )
        key = f"{s}:news{page}"
        raw = self.get(key, url, 1800)
        check(key not in self.stale, "STALE_NEWS")
        return str(raw.decode("utf-8-sig"))

    def vnd_data(self, s: str, book: str, day: date) -> dict[str, Any]:
        pages = {}
        for kind in ("ANNUAL", "QUARTER"):
            size = (
                10000
                if book in ("BANK", "INSURER")
                else 5000
                if book == "BROKER"
                else 3000
                if kind == "ANNUAL"
                else 2000
            )
            url = (
                VND
                + f"financial_statements?q=code:{s}~reportType:{kind}&sort=fiscalDate:desc&size={size}"
            )
            pages[kind] = self.get(s + ":vnd:" + kind, url, 21600)
        return convert(s, book, day, pages)

    def cafe_data(self, s: str, book: str, day: date) -> dict[str, Any]:
        def get(item: tuple[str, str]) -> tuple[tuple[str, str], dict[str, Any]]:
            section, t = item
            key = f"{s}:cfstat:{book}:{section}:{t}"
            return item, json.loads(self.get(key, endpoint(s, book, section, t), 21600))

        with ThreadPoolExecutor(max_workers=3) as pool:
            docs = dict(
                pool.map(get, [(section, t) for section in SECTIONS for t in ("NAM", "QUY")])
            )
        return tables(s, book, day, now().date(), docs)

    def alternative(self, s: str, k: str) -> Any:
        if s not in self.backup:
            book = self.books.get(s, "")
            day = self.report_days.get(s, self.limit)
            provider = "VNDIRECT"
            reason = ""
            failures = (
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                OSError,
                AttributeError,
                ArithmeticError,
            )
            try:
                data = self.vnd_data(s, book, day)
                if book:
                    self.assemble(
                        s,
                        book,
                        day,
                        tuple(SECTIONS),
                        {s + "_" + k + ".json": data[k] for k in SECTIONS},
                    )
            except failures as err:
                reason = str(err)[:140]
                provider = "CafeF"
                try:
                    data = self.cafe_data(s, book, day)
                except failures as exc:
                    status = self.restricted[s]
                    label = f"HTTP {status}" if status else "gián đoạn"
                    raise Block(
                        f"Vietcap {label} · VNDIRECT {reason[:61]} · CafeF {str(exc)[:71]}"
                    ) from None
                self.stale = [x for x in self.stale if not x.startswith(s + ":vnd:")]
            for part, doc in data.items():
                tag = s + ":" + part
                self.meta.pop(tag, None)
                self.stale = [x for x in self.stale if x != tag]
                self.store.put(
                    self.mode + "|" + provider + "|" + tag, provider, pack(doc).encode(), (s, part)
                )
            self.backup[s] = data
            self.meta[s + ":provider"] = {
                "name": provider,
                "vietcap_status": self.restricted[s],
                "vnd_error": reason,
            }
        return self.backup[s][k]

    def source(self, s: str, k: str) -> Any:
        check(bool(re.fullmatch("[A-Z0-9]{3}", s)), "Mã không hợp lệ")
        if k in SECTIONS:
            if s in self.restricted:
                return self.alternative(s, k)
            url = VC + s + "/financial-statement?section=" + SECTIONS[k]
            ttl = 6 * 3600
        else:
            url, ttl = {
                "price": (VND + f"stock_prices?q=code:{s}&sort=date:desc&size=25", 300),
                "shares": (
                    VND
                    + f"ratios?q=code:{s}~ratioCode:OUTSTANDING_SHARES&sort=reportDate:desc&size=12",
                    3600,
                ),
                "vs": (f"https://finance.vietstock.vn/{s}-ctcp.htm", 3600),
                "cafe": (
                    CAFE
                    + f"PageNew/DataHistory/PriceHistory.ashx?Symbol={s}&StartDate=&EndDate=&PageIndex=1&PageSize=25",
                    300,
                ),
                "news": (
                    CAFE
                    + f"Events_RelatedNews_New.aspx?symbol={s}&floorID=0&configID=0&PageIndex=1&PageSize=50&Type=0",
                    1800,
                ),
            }[k]

        def sample():
            if s == "NKG":
                from risk import frozen_file

                return frozen_file(s if k == "price" else k)
            if s in ("TCB", "ACB", "GVR"):
                index = (ROOT / "fixtures/V21.json").read_bytes()
                check(
                    digest(index)
                    == "8414307327919b99623bc78296d67a0f9d54270348703477b0e4e3ba49e76259",
                    "V21_INDEX",
                )
                file = s + k + (".html" if k in ("news", "vs") else ".json")
                b = (ROOT / "fixtures/v21" / file).read_bytes()
                check(digest(b) == json.loads(index)["files"][file]["sha256"], "V21_CHECKSUM")
                return b
            if s in ("VCB", "MBB", "KDH", "NLG"):
                from v2_replay import ROOT as raw_dir
                from v2_replay import verify

                verify()
                if k == "news":
                    return self.extra(s)
                return (raw_dir / (s + k + (".html" if k == "vs" else ".json"))).read_bytes()
            if k == "news":
                return self.extra(s)
            name = s + "_" + k + (".html" if k == "vs" else ".json")
            check(name in frozen().files, "Không có mã này trong ZIP Windows")
            import zipfile

            from normalizer import ZIP

            with zipfile.ZipFile(ZIP) as z:
                return z.read(name)

        try:
            b = self.get(
                s + ":" + ("fresh:news" if k == "news" and not self.demo else k),
                url,
                ttl,
                sample,
                (s, k) if k in SECTIONS else None,
            )
        except Block:
            if k in SECTIONS and s in self.restricted:
                return self.alternative(s, k)
            if self.demo or k != "price":
                raise
            dates, tape = self.tape()
            check("tape" not in self.stale and s in tape, "Không có bảng giá mới đúng sàn")
            return {"data": [tape[s][d] for d in dates if d in tape[s]]}
        return b.decode("utf-8-sig") if k in ("vs", "news") else json.loads(b)

    def reports(self, s: str, book: str, day: date) -> SimpleNamespace:
        check(
            book in SUPPORTED,
            "SKIP · Ngoài phạm vi",
        )
        self.books[s] = book
        self.report_days[s] = day
        sections = (
            ("IS", "BS")
            if book == "BANK" and (self.demo or not hasattr(self, "route"))
            else tuple(SECTIONS)
        )
        try:
            files = {s + "_" + k + ".json": self.source(s, k) for k in sections}
            if s not in self.backup:
                return self.assemble(s, book, day, sections, files)
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            if self.demo or s in self.restricted:
                raise
            self.restricted[s] = 0
            self.alternative(s, "IS")
        if s in self.backup:
            files = {s + "_" + k + ".json": self.backup[s][k] for k in sections}
        return self.assemble(s, book, day, sections, files)

    def assemble(
        self, s: str, book: str, day: date, sections: tuple[str, ...], files: dict[str, Any]
    ) -> SimpleNamespace:
        db = SimpleNamespace(symbol=s, asof=day, book=book, files=files)
        db.provider = self.meta.get(s + ":provider", {}).get("name", "Vietcap")
        common = None
        for k in sections:
            years = {
                x["yearReport"]
                for x in files[s + "_" + k + ".json"]["data"]["years"]
                if x.get("lengthReport") == 5
                and x.get("ticker") == s
                and (not x.get("updateDate") or x["updateDate"][:10] <= str(day))
                and (x.get("publicDate") or x.get("availableFor"))
                and (x.get("publicDate") or x["availableFor"])[:10] <= str(day)
                and x["yearReport"] < day.year
            }
            common = years if common is None else common & years
        check(bool(common), "Không có đủ BCTC năm")
        db.fy = max(common or set())
        for k in sections:
            report(db, s, k, db.fy, 5)

        db.latest_quarter = None
        try:
            candidates: set[tuple[int, int]] | None = None
            for section in sections:
                available = set()
                rows = files[s + "_" + section + ".json"]["data"].get("quarters") or []
                for r in rows:
                    y, q = r["yearReport"], r["lengthReport"]
                    if (
                        r["ticker"] != s
                        or type(y) is not int
                        or type(q) is not int
                        or not 1 <= q <= 4
                    ):
                        raise ValueError("QUARTER")
                    stamp = r.get("publicDate") or r.get("availableFor")
                    end = date(y, q * 3, 30 if q in (2, 3) else 31)
                    if (
                        stamp
                        and end <= date.fromisoformat(stamp[:10]) <= day
                        and (not r.get("updateDate") or r["updateDate"][:10] <= str(day))
                    ):
                        available.add((y, q))
                candidates = available if candidates is None else candidates & available
            db.latest_quarter = max(candidates or set(), default=None)
        except (KeyError, TypeError, ValueError, AttributeError):
            db.latest_quarter = None
        return db

    def detail(self, s: str) -> SimpleNamespace:
        catalog = self.catalog()
        combined = None
        if not self.demo and hasattr(self, "route"):
            self.floor = catalog.get(s, {}).get("floor", "HOSE")
            combined = collect(self, s, catalog.get(s, {}))
            info = combined["info"]
            info["book"] = self.route(s, info["icb"])
            price, cafe, days = quotes(combined, s, self.limit)
        else:
            check(s in catalog, "Không tìm thấy cổ phiếu đang giao dịch trên HOSE, HNX hoặc UPCOM")
            info = catalog[s]
            self.floor = info.get("floor", "HOSE")
            price = self.source(s, "price")
            cafe = self.source(s, "cafe")
            days = sorted(
                [
                    r["date"]
                    for r in price["data"]
                    if r["date"] <= str(self.limit)
                    and r["floor"] == self.floor
                    and r["nmVolume"] > 0
                    and r["code"] == s
                    and r["type"] == "STOCK"
                ],
                reverse=True,
            )
        exchange = info.get("floor", "HOSE")
        self.floor = exchange
        check(info["book"] != "SKIP", "SKIP · " + info["industry"] + " ngoài phạm vi")
        check(days and len(set(days)) == len(days), "Thiếu phiên hoặc trùng giá")
        day = datetime.fromisoformat(days[0]).date()
        check((self.limit - day).days <= 6, "Giá đã cũ, ngừng định giá")
        other = [
            datetime.strptime(r["Ngay"], "%d/%m/%Y").date()
            for r in cafe["Data"]["Data"]
            if r["Symbol"] == s and r.get("KhoiLuongKhopLenh", 1) > 0
        ]
        check(
            combined is not None or max((d for d in other if d <= self.limit), default=None) == day,
            "Lệch phiên giữa CafeF và VNDIRECT",
        )
        db = self.reports(s, info["book"], day)
        db.zero_sessions = [
            r["date"]
            for r in price["data"]
            if str(day) < r["date"] <= str(self.limit) and r["floor"] == exchange and r["code"] == s
        ]
        if combined is not None:
            db.profile_votes = combined["votes"]
            db.field_sources = combined["origins"]
            self.meta[s + ":fields"] = db.field_sources
        for part, ext in (("shares", "json"), ("vs", "html")):
            try:
                db.files[f"{s}_{part}.{ext}"] = (
                    (combined[part] or ({"data": []} if part == "shares" else ""))
                    if combined is not None
                    else self.source(s, part)
                )
            except (KeyError, OSError, ValueError, TypeError):
                db.files[f"{s}_{part}.{ext}"] = {"data": []} if part == "shares" else ""
        db.info = info
        db.price_dates = days
        db.files.update(
            {
                s + "_price.json": price,
                s + "_cafe.json": cafe,
            }
        )
        db.mode = self.mode
        db.provenance = dict(self.meta)
        db.fallback = list(self.stale)
        if combined is not None:
            db.fallback = [
                k
                for k in self.stale
                if k.startswith(s + ":")
                and k not in (s + ":price", s + ":cafe", s + ":shares", s + ":vs")
            ]
            db.provenance[s + ":unused_stale"] = [k for k in self.stale if k not in db.fallback]
        return db
