import argparse
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from market_v3 import MarketFeed
from share_policy import amounts
from share_sources import NAMES
from sources import FROZEN, ONLINE, now
from store import Store
from ui.comparison import value

SYMBOLS = "HPG NKG MWG VCB MBB NLG KDH SSI BVH REE GMD FPT CTD PVS ACV".split()


def probes(store: Store) -> list[str]:
    feed = MarketFeed(store, ONLINE, True)
    failures = []
    try:
        catalog = feed.catalog()
        unmapped = [s for s, v in catalog.items() if v["book"] == "SKIP"]
        print(f"\nICB · {len(catalog) - len(unmapped)}/{len(catalog)} mã có mô hình")
        if unmapped or {v["floor"] for v in catalog.values()} != {"HOSE", "HNX", "UPCOM"}:
            failures.append("Thiếu sàn hoặc chưa ánh xạ ICB · " + ", ".join(unmapped))
    except Exception as exc:
        failures.append("Danh mục · " + type(exc).__name__)
    for name, loader in (("VNDIRECT", feed.vnd_data), ("CafeF", feed.cafe_data)):
        try:
            data = loader("HPG", "FCFF", now().date())
            for k, keys in {
                "IS": ("isa3", "isa5", "isa20"),
                "BS": ("bsa78", "bsa53"),
                "CF": ("cfa18", "cfa19"),
            }.items():
                for group in ("years", "quarters"):
                    row = data[k]["data"][group][0]
                    for key in keys:
                        if row.get(key) is None:
                            raise ValueError(key)
            print(f"\n{name} · HPG IS/BS/CF đạt")
        except Exception as exc:
            failures.append(f"{name} HPG {type(exc).__name__} {str(exc)[:90]}")
    return failures


def audit(online: bool = False, strict: bool = False) -> None:
    failures: list[str] = []
    mode = ONLINE if online else FROZEN
    with (
        TemporaryDirectory() as tmp,
        patch.dict(
            os.environ,
            {
                "HOSE_DB": str(Path(tmp) / "audit.db"),
                "HOSE_DEPLOYMENT": "local",
                "HOSE_OFFLINE_TEST": "1",
            },
        ),
        patch("auth.password", return_value=secrets.token_urlsafe()) as credential,
    ):
        app = AppTest.from_file("app.py", default_timeout=300).run()
        app.text_input[0].input(credential.return_value)
        app.button[0].click().run()
        if online:
            app.selectbox(key="source").select(ONLINE).run()
        print("|Mã|Sàn|Nhánh|Ngày giá|BCTC|Kiểm tra /5|TTM đ|FY đ|Trạng thái|")
        print("|---|---|---|---|---|---|---|---|---|")
        for symbol in SYMBOLS + ("VIC MSN VJC DHG VHC".split() if online else []):
            app.text_input(key="ticker").input(symbol)
            next(b for b in app.button if b.label == "Mở định giá").click().run()
            if app.exception:
                raise RuntimeError(symbol + " " + app.exception[0].message)
            if "data" not in app.session_state:
                print(f"|{symbol}|—|—|—|—|0|—|—|{app.error[0].value}|", flush=True)
                failures.append(symbol + " · không tải được")
                continue
            db = app.session_state["data"]
            if db.symbol != symbol:
                raise RuntimeError(symbol)
            buttons = {b.label: b for b in app.button}
            html = " ".join(x.value for x in app.markdown)
            checks = [
                bool(db.latest_quarter),
                "PHAM THANH" in html,
                any(
                    f"{db.info['floor']}%3A{symbol}" in getattr(x, "url", "")
                    for x in app.get("link_button")
                ),
                "Dùng lại số đề xuất" in buttons,
                any(
                    "Giá hiện tại" in x.value
                    or "Xác nhận số cổ phiếu" in x.value
                    or "chuẩn hóa giữa chu kỳ" in x.value
                    or "Chưa thể so sánh" in x.value
                    for kind in (app.success, app.info, app.error, app.warning)
                    for x in kind
                ),
            ]
            if not all(checks):
                failures.append(symbol + " · thiếu thành phần giao diện hoặc quý")
            if online:
                if db.provider != "Vietcap":
                    failures.append(symbol + " · Vietcap dự phòng " + db.provider)
                if db.vote_count < 5 or db.cafe.errors:
                    missing = set(NAMES) - amounts(db.evidence).keys()
                    absent = "thiếu " + ", ".join(sorted(missing)) + " · " if missing else ""
                    failures.append(
                        f"{symbol} · {db.vote_count}/5 nguồn cổ phiếu · "
                        + absent
                        + ", ".join(db.cafe.errors)
                    )
            values = ["—", "—"]
            status = "Chờ xác nhận" if not getattr(db, "resolved", None) else "Khóa"
            if any("Tham chiếu cổ tức minh họa" in i.value for i in app.info):
                status = "DDM minh họa"
            if "Lưu phân tích" in buttons and not buttons["Lưu phân tích"].disabled:
                buttons["Lưu phân tích"].click().run()
                detail = Store().history(symbol, mode)[0]["detail"]
                pair = detail["comparison"]
                values = [
                    str(round(v)) if (v := value(pair[k])) is not None else "—"
                    for k in ("TTM", "FY")
                ]
                status = detail["method"]
            print(
                f"|{symbol}|{db.info['floor']}|{db.book}|{db.asof}|{db.provider}|{sum(checks)}|{values[0]}|{values[1]}|{status}|",
                flush=True,
            )

        if online and strict:
            failures.extend(probes(Store()))
    if strict and failures:
        print("\n### Cần kiểm tra")
        for failure in failures:
            print("- " + failure)
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    audit(args.live, args.strict)
