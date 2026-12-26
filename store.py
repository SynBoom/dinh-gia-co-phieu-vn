"""One local SQLite database. No API credentials or request headers persisted."""

import hashlib
import json
import os
import sqlite3
import time
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from engines.v2_common import Confirmation, Snapshot


def pack(obj: object) -> str:
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


class Store:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.getenv("HOSE_DB") or Path(__file__).with_name("hose.sqlite3"))
        with self.conn() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY,ts REAL,url TEXT,sha TEXT,body BLOB);
            CREATE TABLE IF NOT EXISTS annual(symbol TEXT, section TEXT, fy INTEGER, sha TEXT,ts REAL, body BLOB,
                PRIMARY KEY(symbol,section,fy,sha));
            CREATE TABLE IF NOT EXISTS tape(day TEXT, symbol TEXT, row TEXT, PRIMARY KEY(day,symbol));
            CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, t TEXT,symbol TEXT,mode TEXT,inputs TEXT,detail TEXT,news TEXT,provenance TEXT);
            CREATE TABLE IF NOT EXISTS share_confirmations(id INTEGER PRIMARY KEY,mode TEXT,symbol TEXT,effective TEXT,reported TEXT,vnd INTEGER,vs INTEGER,number INTEGER,source TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP, active INTEGER DEFAULT 1);
            CREATE INDEX IF NOT EXISTS snap ON snapshots(symbol,mode,id);
            """)

    def forget(self, mode: str, s: str) -> None:
        with self.conn() as c:
            c.execute(
                "UPDATE share_confirmations SET active=0 WHERE mode=? AND symbol=?", (mode, s)
            )

    def confirm(self, mode: str, v: Snapshot, proof: Confirmation) -> None:
        a = v.shares
        if (
            a.resolve(v.symbol, v.day, None) is not None
            or a.resolve(v.symbol, v.day, proof) != proof.number
            or proof.source not in ("Vietstock", "CafeF", "HOSE")
        ):
            raise ValueError("Xác nhận không hợp lệ")
        with self.conn() as c:
            c.execute(
                "UPDATE share_confirmations SET active=0 WHERE mode=? AND symbol=?",
                (mode, v.symbol),
            )
            c.execute(
                "INSERT INTO share_confirmations(mode,symbol,effective,reported,vnd,vs,number,source) VALUES(?,?,?,?,?,?,?,?)",
                (
                    mode,
                    v.symbol,
                    str(v.day),
                    str(a.reported),
                    a.vndirect,
                    a.vietstock,
                    proof.number,
                    proof.source,
                ),
            )

    def recall(self, mode: str, v: Snapshot) -> Confirmation | None:
        a = v.shares
        with self.conn() as c:
            r = c.execute(
                "SELECT * FROM share_confirmations WHERE mode=? AND symbol=? AND active=1 ORDER BY id DESC LIMIT 1",
                (mode, v.symbol),
            ).fetchone()
            if not r or r["effective"] > str(v.day):
                return None
            if (r["vnd"], r["vs"], r["reported"]) != (a.vndirect, a.vietstock, str(a.reported)):
                c.execute("UPDATE share_confirmations SET active=0 WHERE id=?", (r["id"],))
                return None
            proof = Confirmation(v.symbol, v.day, r["number"], r["source"], r["effective"])
            a.resolve(v.symbol, v.day, proof)
            return proof

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.path, timeout=12)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def get(self, k: str) -> tuple[bytes, float, str] | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM cache WHERE k=?", (k,)).fetchone()
        if not r:
            return None
        body = zlib.decompress(r["body"])
        if hashlib.sha256(body).hexdigest() != r["sha"]:
            raise ValueError("Cache sai SHA-256")
        return body, r["ts"], r["sha"]

    def put(
        self, k: str, url: str, body: bytes, archive: tuple[str, str] | None = None
    ) -> tuple[bytes, float, str]:
        now = time.time()
        sha = hashlib.sha256(body).hexdigest()
        with self.conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?)",
                (k, now, url, sha, zlib.compress(body)),
            )
            if archive:
                s, section = archive
                for row in json.loads(body)["data"]["years"]:
                    b = pack(row).encode()
                    c.execute(
                        "INSERT OR IGNORE INTO annual VALUES (?,?,?,?,?,?)",
                        (
                            s,
                            section,
                            row["yearReport"],
                            hashlib.sha256(b).hexdigest(),
                            now,
                            zlib.compress(b),
                        ),
                    )
        return body, now, sha

    def save_tape(self, rows: list[dict[str, Any]]) -> None:
        with self.conn() as c:
            c.executemany(
                "INSERT OR REPLACE INTO tape VALUES (?,?,?)",
                ((x["date"], x["code"], pack(x)) for x in rows),
            )

    def tape(self, cutoff: str) -> tuple[list[str], list[dict[str, Any]]]:
        with self.conn() as c:
            dates = [
                r[0]
                for r in c.execute(
                    "SELECT DISTINCT day FROM tape WHERE day<=? ORDER BY day DESC LIMIT 20",
                    (cutoff,),
                )
            ]
            if not dates:
                return [], []
            rows = [
                json.loads(r[0])
                for r in c.execute(
                    "SELECT row FROM tape WHERE day BETWEEN ? AND ? ORDER BY day DESC",
                    (dates[-1], cutoff),
                )
            ]
        return dates, rows

    def save(
        self,
        stamp: str,
        mode: str,
        params: dict[str, Any],
        q: dict[str, Any],
        ai: Any,
        sources: Any,
    ) -> int | None:
        with self.conn() as c:
            return c.execute(
                "INSERT INTO snapshots(t,symbol,mode,inputs,detail,news,provenance) VALUES(?,?,?,?,?,?,?)",
                (stamp, q["symbol"], mode, pack(params), pack(q), pack(ai), pack(sources)),
            ).lastrowid

    def history(self, s: str, mode: str) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT * FROM snapshots WHERE symbol=? AND mode=? ORDER BY id DESC", (s, mode)
            ).fetchall()
        return [
            dict(
                id=r["id"],
                time=r["t"],
                **{k: json.loads(r[k]) for k in ("inputs", "detail", "news", "provenance")},
            )
            for r in rows
        ]


def diff(previous: dict[str, Any], current: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    return [
        (k, previous.get(k), current.get(k))
        for k in sorted(previous.keys() | current.keys())
        if previous.get(k) != current.get(k)
    ]
