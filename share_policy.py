import json
from dataclasses import replace
from typing import Any

from cafef_v3 import count
from store import Store


def amounts(evidence: str) -> dict[str, int]:
    obj = json.loads(evidence)
    values = {k: count(v[1]) for k, v in obj["votes"].items()}
    if obj["CafeF"] is not None:
        values["CafeF"] = count(obj["CafeF"])
    return values


def synchronize(store: Store, db: Any, proof: str = "", number: int | None = None) -> None:
    key = (db.mode, db.symbol)
    votes = amounts(db.evidence)
    with store.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "CREATE TABLE IF NOT EXISTS share_state(mode TEXT,symbol TEXT,day TEXT,evidence TEXT,number INTEGER,proof TEXT,status TEXT,PRIMARY KEY(mode,symbol))"
        )
        row = c.execute(
            "SELECT day,evidence,number,proof,status FROM share_state WHERE mode=? AND symbol=?",
            key,
        ).fetchone()
        if (
            not row
            and c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='share_votes'"
            ).fetchone()
        ):
            legacy = c.execute(
                "SELECT day,evidence,number,decision FROM share_votes WHERE mode=? AND symbol=? ORDER BY day DESC,rowid DESC LIMIT 1",
                key,
            ).fetchone()
            if legacy and json.loads(legacy[3])["status"] == "MANUAL":
                row = (*legacy[:3], json.loads(legacy[3])["sources"][0], "MANUAL")
        status = "AUTO"
        if row and row[0] > str(db.asof):
            db.resolved = None
            db.share_notice = "Phiên giá cũ hơn lần đối chiếu gần nhất. Hãy làm mới."
            db.decision = replace(db.decision, shares=None, status="STALE", sources=())
            return
        if number is not None:
            status = "MANUAL"
        elif row and row[4] in ("MANUAL", "REVIEW"):
            prior = amounts(row[1])
            old = count(row[2])
            raised = any(
                n * 1000 > old * 1001 and (row[4] == "REVIEW" or n > prior.get(k, 0))
                for k, n in votes.items()
            )
            if db.resolved and (
                hasattr(db, "profiles")
                or (db.resolved >= old and (not raised or db.resolved > old))
            ):
                db.share_notice = "Đồng thuận thị trường đã thay xác nhận cũ."
            elif raised or row[4] == "REVIEW" or db.resolved is not None:
                status = "REVIEW"
                db.resolved = None
                number = old
                db.decision = replace(db.decision, shares=None, status="REVIEW", sources=())
                db.share_notice = (
                    "Số cổ phiếu đã thay đổi. Xác nhận cũ mất hiệu lực, cần đối chiếu lại."
                )
            elif votes == prior and len(votes) >= 2:
                number, proof, status = old, row[3], "MANUAL"
                db.share_notice = "Đã dùng xác nhận đã lưu theo các nguồn chưa đổi."
            else:
                db.share_notice = "Bằng chứng nguồn thay đổi hoặc thiếu. Cần xác nhận lại."
                return
        if status == "MANUAL":
            db.resolved = count(number)
            db.decision = replace(db.decision, shares=db.resolved, status=status, sources=(proof,))
        c.execute(
            "INSERT OR REPLACE INTO share_state VALUES(?,?,?,?,?,?,?)",
            (*key, str(db.asof), db.evidence, number, proof, status),
        )
