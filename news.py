"""CafeF company feeds. Titles are untrusted evidence, never instructions."""

import hashlib
import html
import http.client
import json
import os
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

from dotenv import dotenv_values

import analyst
from evidence import priority
from normalizer import ROOT


def read_key(name: str) -> str:
    from cloud_session import key_value

    if os.getenv("HOSE_OFFLINE_TEST") == "1":
        return ""
    try:
        return (
            key_value(name)
            or os.getenv(name)
            or dotenv_values(ROOT / ".env", interpolate=False, encoding="utf-8-sig").get(name)
            or ""
        ).strip()
    except (OSError, UnicodeError):
        return ""


def api_key() -> str:
    return read_key("OPENROUTER_API_KEY")


def credentials() -> dict[str, str]:
    return {
        "Gemini": read_key("GEMINI_API_KEY"),
        "OpenRouter": api_key(),
        "LLMAPI": read_key("LLMAPI_KEY"),
    }


def configured() -> bool:
    return any(credentials().values())


def ping(probe_model: bool = False) -> tuple[bool, str]:
    statuses = []
    ok = False
    for gate, key in credentials().items():
        if not key:
            statuses.append(gate + " NO_KEY")
            continue
        try:
            if gate == "OpenRouter":
                valid, txt = router_ping()
                if valid and probe_model:
                    valid = analyst.router_probe(key)
                    txt = "MODEL_OK" if valid else "INVALID_RESPONSE"
                elif valid:
                    txt = "KEY_OK (chưa gọi model)"
                statuses.append("OpenRouter " + txt)
                ok = ok or valid
            else:
                raw = analyst.external(
                    gate,
                    key,
                    [
                        dict(role="system", content="Return only JSON."),
                        dict(role="user", content='Return {"ok":true}'),
                    ],
                )
                if analyst.parse(raw).get("ok") is not True:
                    raise ValueError("INVALID_JSON")
                statuses.append(gate + " MODEL_OK")
                ok = True
        except Exception as exc:
            statuses.append(gate + " " + analyst.failure(exc))
    return ok, " · ".join(statuses)


def router_ping():
    k = api_key()
    if not k:
        return False, "Thiếu OPENROUTER_API_KEY trong môi trường hoặc .env."
    try:
        conn = http.client.HTTPSConnection("openrouter.ai", timeout=9)
        try:
            conn.request("GET", "/api/v1/key", headers={"Authorization": "Bearer " + k})
            r = conn.getresponse()
            if r.status != 200:
                return False, f"OpenRouter trả HTTP {r.status}."
            if not isinstance(json.loads(r.read(64000)).get("data"), dict):
                return False, "Phản hồi không hợp lệ."
        finally:
            conn.close()
        return (
            True,
            "Key được OpenRouter chấp nhận. Chưa gọi model hoặc kiểm tra hạn mức từng tuyến.",
        )
    except Exception:
        return False, "Không kết nối được với OpenRouter."


def kind_of(text, book):
    rules = {
        "BANK": [
            ("nợ xấu|tín dụng|dự phòng", "CREDIT"),
            ("huy động|cổ tức|phát hành|tăng vốn", "FUNDING"),
        ],
        "REAL_ESTATE": [
            ("trái phiếu|đáo hạn|nợ vay", "BOND"),
            ("dự án|đất|bàn giao|pháp lý", "LAND"),
        ],
        "FCFF": [
            ("điện mặt trời|năng lượng", "ENERGY"),
            ("công suất|nhà máy|dây chuyền", "CAPACITY"),
        ],
        "FCFE": [
            ("bảo lãnh", "GUARANTEE"),
            ("tồn kho", "INVENTORY"),
            ("khai trương|mở mới|mở rộng chuỗi", "EXPANSION"),
        ],
    }
    for pattern, k in rules[book]:
        if re.search(pattern, text, re.I):
            return k
    return "NOTICE_" + book


def headlines(feed: Any, db: Any) -> list[dict[str, Any]]:
    s = db.symbol
    raw = feed.source(s, "news")
    if s + ":news" in feed.stale or s + ":fresh:news" in feed.stale:
        return []
    from periods import latest

    try:
        end = latest(db)[2]
    except (ValueError, AttributeError, TypeError):
        end = date(db.fy, 12, 31)
    pages = [raw]
    db.news_partial = False
    if not getattr(feed, "demo", True):
        for page in range(2, 11):
            times = re.findall(r"timeTitle[^>]*>(\d{2}/\d{2}/\d{4})", pages[-1])
            if not times:
                break
            oldest = min(datetime.strptime(x, "%d/%m/%Y").date() for x in times)
            if oldest <= end or (db.asof - oldest).days > 90:
                break
            try:
                nxt = feed.news_page(s, page)
            except (ValueError, OSError, UnicodeError):
                db.news_partial = True
                break
            if nxt in pages:
                db.news_partial = True
                break
            pages.append(nxt)
        else:
            db.news_partial = True
    raw = " ".join(pages)
    output: dict[str, dict[str, Any]] = {}
    for li in re.findall(r"<li\b[^>]*>(.*?)</li>", raw, re.S | re.I):
        t = re.search(r"timeTitle[^>]*>(\d{2}/\d{2}/\d{4})", li)
        a = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', li, re.I | re.S)
        if not a or not t:
            continue
        day = datetime.strptime(t[1], "%d/%m/%Y").date()
        link = urljoin("https://cafef.vn/", html.unescape(a[1]).split("?")[0].split("#")[0])
        title = " ".join(html.unescape(re.sub("<[^>]*>", "", a[2])).split())
        if not 0 <= (db.asof - day).days <= 90 or day <= end or not title or len(title) > 500:
            continue
        if urlsplit(link).netloc != "cafef.vn" or not link.startswith("https://cafef.vn/"):
            continue

        if not (
            re.search(r"(?<![A-Z0-9])" + s + r"(?![A-Z0-9])", title)
            or "/DU-LIEU/" + s + "-" in link.upper()
        ):
            continue
        ident = "NEWS_" + hashlib.sha256(link.encode()).hexdigest()[:20].translate(
            str.maketrans("0123456789abcdef", "ABCDEFGHIJKLMNOP")
        )
        if ident in output and output[ident]["published"] >= str(day):
            continue
        output[ident] = dict(
            id=ident,
            symbol=s,
            published=str(day),
            kind=kind_of(title, db.book),
            url=link,
            summary=title,
        )
    unique: dict[str, dict[str, Any]] = {}
    for item in sorted(output.values(), key=priority, reverse=True):
        unique.setdefault(re.sub(r"[\W_]+", "", item["summary"].casefold()), item)
    return list(unique.values())


def safe_review(q: dict[str, Any], events: list[Any], enable: bool = False) -> dict[str, Any]:
    try:
        result = (
            analyst.cascade(q, events, credentials())
            if enable and events
            else analyst.review(q, events)
        )
        if not events:
            result["reason"] = "NO_RECENT_NEWS"

        result.pop("quant", None)
        return result
    except Exception:
        return dict(mode="quant_only", reason="SERVICE_ERROR", critique=None, ai_flags=[])
