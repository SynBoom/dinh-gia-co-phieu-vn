import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from coverage_sample import HASHES

ROOT = Path(__file__).parent

RUNNER = """
import runpy
from unittest.mock import patch
from pathlib import Path
import sys
import streamlit as st
sys.path.insert(0,str(Path.cwd()))
from coverage_sample import Replay,clock
from sources import ONLINE
from ui import market
from dataclasses import replace
from cafef_v3 import Decision
st.session_state.setdefault('ticker','VIC')
st.session_state.setdefault('source',ONLINE)
original=market.resolve
def resolve(db,store):
    if db.symbol=='MBB' and Path(__file__).with_suffix('.conflict').exists():
        db.cafe=replace(db.cafe,shares=123456789)
        db.profiles={"Vietcap":("MBB",db.asof,234567891),"Simplize":("MBB",db.asof,345678912)}
    original(db,store)
def multiples(feed,db):
    return dict(zip(range(db.fy-4,db.fy+1),[4.29091,2.606766,1.803042,1.254864,2.5971863839549814],strict=True))
with patch('sector_rates.historical_pb',multiples),patch('ui.market.MarketFeed',Replay),patch('ui.market.resolve',resolve),patch('market_v3.now',clock),patch('ui.dashboard.now',clock):
    runpy.run_path('app.py',run_name='__main__')
"""


def test_six_in_browser(tmp_path: Path) -> None:
    runner = tmp_path / "journey.py"
    runner.write_text(RUNNER, encoding="utf8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    secret = secrets.token_urlsafe(32)
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(runner),
            "--server.headless=true",
            "--server.address=127.0.0.1",
            f"--server.port={port}",
        ],
        cwd=ROOT,
        env={**os.environ, "APP_PASSWORD": secret, "HOSE_DB": str(tmp_path / "replay.db")},
    ) as proc:
        try:
            for _ in range(120):
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    time.sleep(0.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    executable_path=os.getenv("HOSE_CHROMIUM"), headless=True
                )
                context = browser.new_context(viewport={"width": 1500, "height": 1000})
                page = context.new_page()
                page.goto(url)
                expect(
                    page.frame_locator('iframe[title*="device_state"]').last.get_by_text(
                        "Không tìm thấy đăng nhập đã lưu", exact=False
                    )
                ).to_be_visible(timeout=15000)
                page.get_by_label("Mật khẩu", exact=True).fill(secret)
                page.get_by_role("button", name="Đăng nhập", exact=True).click()
                expect(
                    page.frame_locator('iframe[title*="device_state"]').last.get_by_text(
                        "Đã lưu đăng nhập trên trình duyệt này.", exact=True
                    )
                ).to_be_visible(timeout=15000)

                def lookup(s: str) -> None:
                    page.get_by_role("textbox", name="Mã cổ phiếu").fill(s)
                    page.get_by_role("button", name="Mở định giá").click()
                    expect(page.locator(".co").filter(has_text=s)).to_have_count(1, timeout=20000)
                    expect(page.locator(".co")).to_have_count(1, timeout=20000)
                    expect(
                        page.locator(".st-key-comparison_FY").get_by_role("link", name=f":{s})")
                    ).to_be_visible(timeout=15000)
                    expect(page.locator('[data-testid="stException"]')).to_have_count(0)

                expect(page.locator(".co")).to_contain_text("VIC", timeout=20000)
                for s in HASHES:
                    if s != "VIC":
                        lookup(s)
                    expect(page.locator(".st-key-comparison_TTM")).to_have_count(1, timeout=15000)
                    expect(page.locator(".st-key-comparison_FY")).to_have_count(1, timeout=15000)
                    expect(page.get_by_text("/5 nguồn có số", exact=False)).to_have_count(
                        1, timeout=15000
                    )
                    expect(page.get_by_text("/5 nguồn có số", exact=False)).to_be_visible()
                    if s == "MSN":
                        expect(
                            page.get_by_text("74,576,470 CP ưu đãi", exact=False)
                        ).to_be_visible()
                    if s in ("MSN", "VIC"):
                        expect(page.locator(".st-key-comparison_TTM")).to_contain_text("SOTP")
                        box = page.locator(f".st-key-sector_sotp_{s} input")
                        expect(
                            page.get_by_text("Cảnh báo Tập đoàn Đa ngành", exact=False)
                        ).to_be_visible()
                        expect(page.get_by_text("Nhập theo TỶ ĐỒNG", exact=False)).to_be_visible()
                        expect(page.get_by_text("Ví dụ VIC", exact=False)).to_be_visible()
                        card = page.locator(".st-key-comparison_TTM")
                        if s == "VIC":
                            expect(card.filter(has_text="64.628 đ")).to_have_count(1, timeout=15000)
                            expect(card).to_have_count(1)
                        box.fill("501.65")
                        box.press("Enter")
                        expect(box).to_have_value("501.65")
                        if s == "VIC":
                            expect(card.filter(has_text="64.692 đ")).to_have_count(1, timeout=15000)
                            expect(card).to_have_count(1)
                            box.fill("200000")
                            box.press("Enter")
                            expect(card.filter(has_text="90.394 đ")).to_have_count(1, timeout=15000)
                            expect(card).to_have_count(1)
                            box.fill("0")
                            box.press("Enter")
                            expect(card.filter(has_text="64.628 đ")).to_have_count(1, timeout=15000)
                            expect(card).to_have_count(1)
                    if s == "VJC":
                        expect(page.locator(".st-key-comparison_TTM")).to_contain_text(
                            "FCFF chuẩn hóa"
                        )
                    if s == "DHG":
                        expect(page.locator(".st-key-comparison_TTM")).to_contain_text("DDM")
                    if s == "VHC":
                        expect(page.locator(".st-key-normalized_reference")).to_be_visible()
                    if s == "MBB":
                        expect(page.locator(".st-key-comparison_TTM")).to_contain_text("NIM")
                runner.with_suffix(".conflict").touch()
                lookup("MBB")
                panel = page.locator(".st-key-share_confirmation")
                expect(panel).to_be_visible()
                expect(panel.locator("button").filter(has_text=" · ")).to_have_count(5)
                assert panel.evaluate(
                    "e=>e.getBoundingClientRect().bottom <= document.querySelector('.st-key-comparison_TTM').getBoundingClientRect().top"
                )
                panel.locator(".st-key-sector_pick_MBB_Vietcap button").click()
                expect(panel.locator("input[type=number]")).to_have_value("234567891")
                assert secret not in page.url and "?auth=" in page.url
                remembered = page.url
                page.reload()
                expect(page.locator(".co")).to_contain_text("VIC", timeout=20000)
                assert page.url == remembered
                page.context.clear_cookies()
                page.reload()
                expect(page.locator(".co")).to_contain_text("VIC", timeout=20000)
                assert page.url == remembered
                page.close()
                context.clear_cookies()
                page = context.new_page()
                page.goto(url + "?auth=" + "0" * 64)
                expect(page.locator(".co")).to_contain_text("VIC", timeout=20000)
                expect(page).to_have_url(remembered)
                other = browser.new_page()
                other.goto(remembered)
                expect(other.get_by_label("Mật khẩu", exact=True)).to_be_visible()
                page.get_by_role("button", name="Đăng xuất khỏi thiết bị").click()
                expect(page.get_by_label("Mật khẩu", exact=True)).to_be_visible()
                page.wait_for_function("!document.cookie.includes('vn_intrinsic_device=')")
                page.reload()
                expect(page.get_by_label("Mật khẩu", exact=True)).to_be_visible()
                page.goto(remembered)
                expect(page.get_by_label("Mật khẩu", exact=True)).to_be_visible()
                browser.close()
        finally:
            proc.terminate()
