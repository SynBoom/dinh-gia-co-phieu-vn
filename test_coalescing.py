import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from coverage_sample import Replay, clock, sample_data
from market_v3 import MarketFeed
from normalizer import Block, coalesce, raw
from risk import adjusted
from share_sources import consensus
from sources import ONLINE
from store import Store
from test_report_backup import DAY, response
from ui.market import load


class Gaps(Replay):
    def source(self, s: str, k: str) -> Any:
        item = super().source(s, k)
        if k == "price":
            raise OSError("HTTP 503")
        if k == "vs":
            return (
                item
                + "var _stockTrade=("
                + json.dumps(
                    dict(
                        TradingDate="25/12/2026 14:59",
                        StatusName="Kết thúc phiên",
                        ClosePrice="61,100",
                        LowestPrice="59,600",
                        HighestPrice="61,400",
                        RemainRoomValue=0,
                    )
                )
                + ");"
            )
        return item

    def transport(self, url: str) -> bytes:
        if "vietcap.com.vn" in url:
            return json.dumps(
                {"data": {"ticker": "MSN", "viOrganName": "Masan", "icbCodeLv4": "  "}}
            ).encode()
        return super().transport(url)


def test_partial_profile(tmp_path: Path) -> None:
    with (
        patch("ui.market.MarketFeed", Gaps),
        patch("market_v3.now", clock),
        patch("ui.market.ss", SimpleNamespace()),
    ):
        db = load(Store(tmp_path / "db"), ONLINE, True, "MSN")
    assert db.info["name"] == "Masan" and db.info["floor"] == "HOSE"
    assert [db.info["icb" + k] for k in "234"] == ["3500", "3570", "3577"]
    assert db.field_sources["icb4"] == "VNDIRECT"
    assert db.cafe.shares is None and db.cafe.reference["RoomConLai"] == 0
    assert db.cafe.reference["KhoiLuongNNBan"] > 0 and db.cafe.reference["latest"]
    assert raw(db, "MSN", str(DAY)) == 61100 and db.field_sources["close"] == "Vietstock + CafeF"
    assert db.resolved == 1534951081 and "ưu đãi" in db.issue_notice
    db.info["quote"] = (61.2, 59.6, 61.4)
    with pytest.raises(Block, match="MISMATCH"):
        raw(db, "MSN", str(DAY))
    db.info["session"] = DAY - timedelta(days=1)
    with pytest.raises(Block, match="độc lập"):
        raw(db, "MSN", str(DAY))


def test_issued_classes() -> None:
    common, total = 1460374611, 1534951081
    votes = dict(Vietstock=common, Vietcap=common, Simplize=common, VNDIRECT=total, CafeF=total)
    decision, note = consensus("MSN", DAY, votes, [])
    assert decision.shares == total and "74,576,470" in note
    assert consensus("MSN", date(2026, 9, 30), votes, [])[0].shares == common
    assert consensus("XYZ", DAY, votes, [])[0].shares == common
    assert consensus("MSN", DAY, {"CafeF": total, "Vietcap": common}, [])[0].shares is None


def test_priority() -> None:
    record, origin = coalesce(
        {
            "CafeF": {"name": "E"},
            "Vietstock": {"floor": "HNX"},
            "Simplize": {"floor": "UPCOM"},
            "VNDIRECT": {"name": "B", "icb4": "3577"},
            "Vietcap": {"name": "A", "floor": "?", "icb4": None},
        }
    )
    assert record == dict(name="A", floor="UPCOM", icb4="3577")
    assert origin["floor"] == "Simplize"


def test_atomic_midway(tmp_path: Path) -> None:
    def get(url: str) -> bytes:
        if "INCOME_STATEMENT" in url:
            return json.dumps(sample_data("MSN")["IS"]).replace("MSN", "HPG").encode()
        if "BALANCE_SHEET" in url:
            raise OSError("HTTP 503")
        return response("HPGA" if "ANNUAL" in url else "HPGQ")

    db = MarketFeed(Store(tmp_path / "db"), ONLINE, True, get).reports("HPG", "FCFF", DAY)
    assert db.provider == "VNDIRECT"
    assert all(
        db.files["HPG_" + k + ".json"]["data"]["years"][0]["provider"] == "VNDIRECT"
        for k in ("IS", "BS", "CF")
    )


def test_history_fallback() -> None:
    feed = SimpleNamespace(demo=False, meta={}, floor="HOSE")

    def page(k: str, url: str) -> dict[str, Any]:
        return {
            "Data": {
                "Data": [
                    dict(
                        Symbol="MSN",
                        Ngay=(DAY - timedelta(days=i)).strftime("%d/%m/%Y"),
                        GiaDongCua=50,
                        GiaCaoNhat=51,
                        GiaThapNhat=49,
                        GiaDieuChinh=42,
                    )
                    for i in range(730)
                ]
                if k == "history1"
                else []
            }
        }

    assert len(adjusted(feed, "MSN", [], DAY - timedelta(days=730), DAY, page)) == 730
    assert feed.meta["MSN:fields"]["history"] == "CafeF"
