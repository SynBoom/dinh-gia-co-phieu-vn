import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

from normalizer import ROOT, check, digest, num


def supplemental(s: str) -> dict[str, Any]:
    b = (ROOT / "fixtures/sector_rates.json").read_bytes()
    check(
        digest(b) == "68134839bdd09e64ac266e9c68b4c3904ed41577f526092b06ec2281928c385a",
        "SECTOR_RATES",
    )
    return dict(json.loads(b)[s])


def frozen_file(k: str) -> bytes:
    index = (ROOT / "fixtures/AUTO.json").read_bytes()
    check(
        digest(index) == "5e96477e3eb36fe27c0a7b7831687791d501e1b282f5953ab724d1a4c5b8f71e",
        "AUTO_INDEX",
    )
    if k not in json.loads(index):
        keys = ("date", "floor", "low", "close", "high", "adClose")
        return json.dumps(
            {
                "data": [
                    dict(zip(keys, row, strict=True), code=k) for row in supplemental(k)["prices"]
                ]
            }
        ).encode()
    expected = json.loads(index)[k]
    b = (ROOT / "fixtures/auto" / k).read_bytes()
    check(digest(b) == expected, "AUTO_CHECKSUM")
    return b


def history(feed: Any, s: str, day: date) -> dict[str, Any]:
    end = day - timedelta(days=(day.weekday() - 4) % 7)
    start = end - timedelta(weeks=104)

    def load(k: str, url: str) -> Any:
        if feed.demo:
            return json.loads(frozen_file(k))
        tag = "risk|" + url
        row = feed.store.get(tag)
        if not row or feed.force or time.time() - row[1] > 86400:
            raw = feed.loader(url)
            data = json.loads(raw)
            check(
                data.get("data") or data.get("t") or data.get("Data", {}).get("Data"), "Thiếu giá"
            )
            row = feed.store.put(tag, url, raw)
        return json.loads(row[0])

    a = (start.toordinal() - date(1970, 1, 1).toordinal() - 10) * 86400
    b = a + 740 * 86400
    idx = load(
        "index",
        f"https://dchart-api.vndirect.com.vn/dchart/history?resolution=D&symbol=VNINDEX&from={a}&to={b}",
    )
    prices = load(
        s, f"https://api-finfo.vndirect.com.vn/v4/stock_prices?q=code:{s}&sort=date:desc&size=520"
    )["data"]

    def page(k: str) -> list[dict[str, Any]]:
        stop = end - timedelta(days={"a": 0, "b": 365, "c": 710}[k[0]])
        url = f"https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/PriceHistory.ashx?Symbol=VNINDEX&StartDate={start - timedelta(days=10):%m/%d/%Y}&EndDate={stop:%m/%d/%Y}&PageIndex={k[1]}&PageSize=30"
        return list(load(k, url)["Data"]["Data"])

    cf = {}
    with ThreadPoolExecutor(3) as pool:
        for rows in pool.map(page, ["c1"] + [k + str(i) for k in "ba" for i in range(1, 10)]):
            for r in rows:
                if r["Symbol"] == "VNINDEX":
                    cf[datetime.strptime(r["Ngay"], "%d/%m/%Y").date()] = r["GiaDongCua"]
    market = {}
    for stamp, c in zip(idx["t"], idx["c"], strict=True):
        d = datetime.fromtimestamp(stamp, UTC).date()
        if start <= d <= end:
            check(d not in market, "Trùng ngày chỉ số")
            market[d] = num(c, "VNINDEX")
    weeks = {d + timedelta(days=4 - d.weekday()): d for d in sorted(market) if d.weekday() < 5}
    check(end in weeks, "Chỉ số chưa cập nhật")
    stock = {}
    for r in prices:
        d = date.fromisoformat(r["date"])
        check(
            r["code"] == s and r["floor"] == getattr(feed, "floor", "HOSE") and d not in stock,
            "Sai chuỗi giá",
        )
        if (
            r["low"] <= r["close"] <= r["high"]
            and r["low"] > 0
            and num(r["adClose"], "adClose") > 0
        ):
            stock[d] = r["adClose"]
    valid = {
        w: d for w, d in weeks.items() if d in stock and market[d] > 0 and cf.get(d) == market[d]
    }
    x: list[float] = []
    y: list[float] = []
    for w, d in valid.items():
        prev = valid.get(w - timedelta(days=7))
        if prev:
            x.append(market[d] / market[prev] - 1)
            y.append(stock[d] / stock[prev] - 1)
    check(
        len(x) >= 80 and statistics.variance(x) > 0 and statistics.variance(y) > 0,
        "Thiếu 80 cặp tuần hợp lệ",
    )
    beta = statistics.covariance(x, y) / statistics.variance(x)
    r2 = statistics.correlation(x, y) ** 2
    se = (max(0.0, 1 - r2) * statistics.variance(y) / statistics.variance(x) / (len(x) - 2)) ** 0.5
    return dict(
        beta=beta,
        r2=r2,
        se=se,
        n=len(x),
        end=str(end),
        excluded=[str(d) for w, d in weeks.items() if w not in valid],
    )
