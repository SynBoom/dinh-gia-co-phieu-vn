import argparse
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from sources import FROZEN, ONLINE
from store import Store
from ui.comparison import value

SYMBOLS = "HPG NKG MWG VCB MBB NLG KDH SSI BVH REE GMD FPT CTD PVS ACV".split()


def audit(online: bool = False) -> None:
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
        for symbol in SYMBOLS:
            app.text_input(key="ticker").input(symbol)
            next(b for b in app.button if b.label == "Mở định giá").click().run()
            if app.exception:
                raise RuntimeError(symbol + " " + app.exception[0].message)
            if "data" not in app.session_state:
                print(f"|{symbol}|—|—|—|—|0|—|—|{app.error[0].value}|", flush=True)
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
            values = ["—", "—"]
            status = "Chờ xác nhận" if not getattr(db, "resolved", None) else "Khóa"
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    audit(parser.parse_args().live)
