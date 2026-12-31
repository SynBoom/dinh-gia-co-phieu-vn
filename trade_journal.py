import base64
import io
import json
import re
from collections import Counter
from datetime import datetime
from typing import Any

from PIL import Image
from psycopg import connect
from psycopg.types.json import Jsonb

Row = dict[str, Any]
LABELS = ["H4", "H1", "M5", "M1", "Kết quả", "Khác"]
RESULTS = ["Đang mở", "Thắng", "Thua", "Hòa"]
FIELDS = {
    "account": "Tài khoản",
    "mt": "Số tài khoản MT5",
    "order": "Mã lệnh",
    "risk": "Rủi ro tối đa (1R)",
    "strategy": "Phương pháp",
    "rule": "Tuân thủ nguyên tắc",
    "h4": "Bối cảnh H4",
    "h1": "Bối cảnh H1",
    "setup": "Thiết lập và lý do vào lệnh M1",
    "m5": "Quan sát M5",
    "exit": "Điều kiện thoát lệnh",
    "mind": "Diễn biến tâm lý",
    "review": "Đánh giá sau giao dịch",
    "lesson": "Bài học kinh nghiệm",
}
METHOD = {
    "h4": "Bối cảnh H4",
    "h1": "Bối cảnh H1",
    "setup": "Điều kiện kích hoạt lệnh",
    "m5": "Xác nhận M5",
    "exit": "Quy tắc thoát lệnh",
    "lesson": "Lưu ý",
}


class Conflict(Exception):
    pass


def image(data: bytes) -> str:
    if len(data) > 4_400_000:
        raise ValueError
    try:
        with Image.open(io.BytesIO(data)) as img:
            if (
                img.format not in {"PNG", "JPEG", "WEBP", "GIF"}
                or img.width * img.height > 24000000
            ):
                raise ValueError
            kind = img.format.lower()
            img.verify()
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError from exc
    return "data:image/" + kind + ";base64," + base64.b64encode(data).decode("ascii")


def raw(value: str) -> bytes:
    return base64.b64decode(value.partition(",")[2], validate=True)


def valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("[a-z0-9-]{1,64}", value))


def check(row: Row) -> None:
    text = set(FIELDS) | {"name", "when", "result", "id", "side"}
    if not isinstance(row, dict) or row.keys() - text - {"rev", "pics", "deleted", "method"}:
        raise ValueError
    if any(
        not isinstance(row[k], str) or len(row[k]) > 60000 or "\x00" in row[k]
        for k in text & row.keys()
    ):
        raise ValueError
    if (
        not valid_id(row.get("id"))
        or not row.get("name", "").strip()
        or row.get("side") not in ("BUY", "SELL")
    ):
        raise ValueError
    if (
        type(row.get("rev")) is not int
        or not 0 <= row["rev"] < 2**53
        or not isinstance(row.get("pics"), list)
    ):
        raise ValueError
    if any(type(row.get(k, False)) is not bool for k in ("method", "deleted")):
        raise ValueError
    if not row.get("method"):
        when = row.get("when", "")
        if (
            row.get("result") not in RESULTS
            or datetime.strptime(when, "%Y-%m-%dT%H:%M").isoformat(timespec="minutes") != when
        ):
            raise ValueError
    for pic in row["pics"]:
        if (
            not isinstance(pic, dict)
            or set(pic) != {"label", "url"}
            or pic["label"] not in LABELS
            or not valid_id(pic["url"])
        ):
            raise ValueError


def validate(rows: list[Row], photos: dict[str, str]) -> None:
    if not isinstance(rows, list) or not rows or not isinstance(photos, dict):
        raise ValueError
    for row in rows:
        check(row)
    if len({r["id"] for r in rows}) != len(rows) or {
        p["url"] for r in rows for p in r["pics"]
    } != set(photos):
        raise ValueError
    for value in photos.values():
        if not isinstance(value, str) or image(raw(value)) != value:
            raise ValueError


def decode(data: bytes) -> tuple[list[Row], dict[str, str]]:
    if len(data) > 150_000_000:
        raise ValueError
    d = json.loads(data)
    if not isinstance(d, dict) or d.get("version") != 1:
        raise ValueError
    rows, photos = d.get("rows", []), d.get("images")
    if not isinstance(photos, dict):
        raise ValueError
    validate(rows, photos)
    return rows, photos


class Book:
    def __init__(self, url: str) -> None:
        self._url = url
        self._rows: dict[str, Row] = {}
        self._photos: dict[str, str] = {}

    def rows(self) -> list[Row]:
        if not self._url:
            return list(self._rows.values())
        with connect(self._url, connect_timeout=10, prepare_threshold=None) as db:
            db.execute("SELECT pg_advisory_xact_lock(61505164)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS tradelog_rows(seq bigserial PRIMARY KEY,id text UNIQUE NOT NULL,rev bigint NOT NULL,body jsonb NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS tradelog_images(id text PRIMARY KEY,data text NOT NULL)"
            )
            return [r[0] for r in db.execute("SELECT body FROM tradelog_rows ORDER BY seq")]

    def photo(self, key: str) -> str:
        if not self._url:
            return self._photos[key]
        with connect(self._url, connect_timeout=10, prepare_threshold=None) as db:
            result = db.execute("SELECT data FROM tradelog_images WHERE id=%s", (key,)).fetchone()
            if not result:
                raise ValueError
            return str(result[0])

    def save(self, row: Row, photos: dict[str, str]) -> None:
        check(row)
        if not set(photos) <= {p["url"] for p in row["pics"]} or any(
            image(raw(v)) != v for v in photos.values()
        ):
            raise ValueError
        self._write([dict(row, rev=row["rev"] + 1)], photos, False)

    def restore(self, rows: list[Row], photos: dict[str, str]) -> None:
        validate(rows, photos)
        self._write([dict(r, rev=max(1, r["rev"])) for r in rows], photos, True)

    def _write(self, rows: list[Row], photos: dict[str, str], restore: bool) -> None:
        refs = {p["url"] for r in rows for p in r["pics"]} - photos.keys()
        if not self._url:
            if (
                restore
                and self._rows
                or self._photos.keys() & photos.keys()
                or refs - self._photos.keys()
            ):
                raise Conflict
            for row in rows:
                if not restore and self._rows.get(row["id"], {}).get("rev", 0) != row["rev"] - 1:
                    raise Conflict
            self._photos.update(photos)
            self._rows.update({r["id"]: r for r in rows})
            return
        with connect(self._url, connect_timeout=10, prepare_threshold=None) as db:
            db.execute("SELECT pg_advisory_xact_lock(61505164)")
            if restore and db.execute("SELECT 1 FROM tradelog_rows LIMIT 1").fetchone():
                raise Conflict
            for key in refs:
                if not db.execute("SELECT 1 FROM tradelog_images WHERE id=%s", (key,)).fetchone():
                    raise Conflict
            for key, val in photos.items():
                db.execute("INSERT INTO tradelog_images(id,data) VALUES (%s,%s)", (key, val))
            for row in rows:
                args = (row["id"], row["rev"], Jsonb(row))
                if restore or row["rev"] == 1:
                    changed = db.execute(
                        "INSERT INTO tradelog_rows(id,rev,body) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                        args,
                    )
                else:
                    changed = db.execute(
                        "UPDATE tradelog_rows SET rev=%s,body=%s WHERE id=%s AND rev=%s",
                        (row["rev"], Jsonb(row), row["id"], row["rev"] - 1),
                    )
                if changed.rowcount != 1:
                    raise Conflict


def encode(book: Book, rows: list[Row]) -> bytes:
    values = {key: book.photo(key) for key in {p["url"] for r in rows for p in r["pics"]}}
    validate(rows, values)
    return json.dumps({"version": 1, "rows": rows, "images": values}, ensure_ascii=False).encode()


def summary(rows: list[Row]) -> list[Row]:
    counts: dict[str, Counter[str]] = {}
    for r in rows:
        if r.get("deleted") or r.get("method"):
            continue
        c = counts.setdefault(r["when"][:7], Counter())
        c[r["result"]] += 1
        c["Tổng"] += 1
        rule = r.get("rule", "").lower().strip()
        if rule.startswith(("đúng", "đã tuân", "tuân thủ")):
            c["Đúng"] += 1
        elif rule.startswith(("sai", "chưa tuân", "không tuân", "vi phạm")):
            c["Sai"] += 1
    result = []
    for month, c in sorted(counts.items(), reverse=True):
        total = c["Thắng"] + c["Thua"]
        result.append(
            {
                "Tháng": month,
                "Tổng": c["Tổng"],
                **{k: c[k] for k in RESULTS},
                "Tỷ lệ thắng": f"{c['Thắng'] / total:.1%}" if total else "—",
                "Đúng quy tắc": c["Đúng"],
                "Vi phạm": c["Sai"],
                "Chưa rõ": c["Tổng"] - c["Đúng"] - c["Sai"],
            }
        )
    return result
