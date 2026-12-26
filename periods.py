from calendar import monthrange
from datetime import date
from decimal import Decimal
from typing import Any

from normalizer import Block, annual, check, field, report


def latest(db: Any) -> tuple[int, int, date]:
    check(db.latest_quarter, "Thiếu kỳ quý đã công bố")
    y, q = db.latest_quarter
    end = date(y, q * 3, monthrange(y, q * 3)[1])
    check(
        (y == db.fy + 1 or (y == db.fy and q == 4)) and end <= db.asof, "Kỳ quý ngoài khoảng hợp lệ"
    )
    return y, q, end


def flows(db: Any, section: str, keys: tuple[str, ...], notes: list[str]) -> dict[str, float]:
    year, q, _ = latest(db)
    base = annual(db, db.symbol, section, db.fy)

    def read(y: int, i: int) -> dict[str, Any]:
        row = report(db, db.symbol, section, y, i)
        check(
            not any(row.get(k) for k in ("isCumulative", "isYTD", "cumulative")),
            "Lũy kế chưa tách quý",
        )
        return row

    if year == db.fy:
        return {k: field(base, k) for k in keys}
    current = [read(year, i) for i in range(1, q + 1)]
    if q == 4:
        notes.append("Bốn quý rời của năm mới · chờ số năm chính thức")
        return {k: float(sum(Decimal(str(field(r, k))) for r in current)) for k in keys}
    prior: list[dict[str, Any] | None] = []
    for i in range(1, 5):
        try:
            prior.append(read(year - 1, i))
        except Block:
            rows = db.files[db.symbol + "_" + section + ".json"]["data"]["quarters"]
            if any(r.get("yearReport") == year - 1 and r.get("lengthReport") == i for r in rows):
                raise
            prior.append(None)
    result = {}
    for key in keys:
        ref = Decimal(str(field(base, key)))
        values = [
            Decimal(str(field(r, key))) if r is not None and r.get(key) is not None else None
            for r in prior
        ]
        added = sum((Decimal(str(field(r, key))) for r in current), Decimal(0))

        def total(group: list[Decimal | None]) -> Decimal | None:
            if None in group:
                return None
            return sum((x for x in group if x is not None), Decimal(0))

        first, tail = total(values[:q]), total(values[q:])
        if first is None and tail is None:
            raise Block("Thiếu quý đối chứng " + key)
        if first is not None and tail is not None:
            diff = first + tail - ref
            if diff and abs(diff) * 100 >= abs(ref):
                gap = f"{float(diff / abs(ref)):+.2%}" if ref else "khác mốc 0"
                notes.append(f"{key} lệch {gap} so với FY{db.fy} · dùng số năm trừ phần cùng kỳ")
        else:
            notes.append(
                key
                + " thiếu đối chứng trọn năm · "
                + ("dùng bốn quý rời" if first is None else "dùng số năm trừ phần cùng kỳ")
            )
        if first is not None:
            result[key] = float(ref - first + added)
        elif tail is not None:
            result[key] = float(tail + added)
    return result
