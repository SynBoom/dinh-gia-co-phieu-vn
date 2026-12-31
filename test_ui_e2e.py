"""Browser acceptance. No production DB or external data source is used."""

import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

import yaml
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent


class BrowserTest(unittest.TestCase):
    def test_boundaries(self) -> None:
        from ui.scenarios import position

        for inputs, tone, phrase in (
            ((18900, 23191), "success", "+4.291 đ (+22,70%)"),
            ((51000, 15080), "warning", "-35.920 đ (-70,43%)"),
            ((70, 100, 80, 125), "success", "Thận trọng 10 đ"),
            ((80, 100, 80, 125), "success", "+20 đ (+25,00%)"),
            ((100, 100, 80, 125), "info", "bằng giá trị Cơ sở"),
            ((125, 100, 80, 125), "warning", "-25 đ (-20,00%)"),
            ((150, 100, 80, 125), "warning", "vượt cả kịch bản Tích cực"),
            ((10, 0, -12, 14), "info", "chuẩn hóa giữa chu kỳ"),
            ((90, 100, 120, 125), "info", "Chưa thể"),
            ((90, None), "info", "Xác nhận"),
        ):
            kind, message = position(*inputs)
            self.assertEqual(kind, tone)
            self.assertIn(phrase, message)

    def test_user_journey(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "acceptance.sqlite3"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        password = secrets.token_urlsafe(32)
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "app.py",
                "--server.headless=true",
                "--server.address=127.0.0.1",
                f"--server.port={port}",
            ],
            cwd=ROOT,
            env={**os.environ, "HOSE_DB": str(db), "APP_PASSWORD": password},
        )

        def shutdown() -> None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()

        self.addCleanup(shutdown)
        for _ in range(150):
            self.assertIsNone(server.poll())
            try:
                with urlopen(url + "/_stcore/health", timeout=1) as response:
                    if response.read() == b"ok":
                        break
            except OSError:
                time.sleep(0.2)
        else:
            self.fail("Streamlit health check failed")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("HOSE_CHROMIUM"), headless=True)
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("crash", lambda _: errors.append("tab crashed"))
            page.add_init_script("""window.exceptionsSeen=[];
            new MutationObserver(() => {
              const box=document.querySelector('[data-testid="stException"]');
              if(box || document.body?.innerText.includes('Traceback (most recent call last)'))
                window.exceptionsSeen.push(box?.innerText || 'Traceback');
            }).observe(document,{childList:true,subtree:true});""")

            def login() -> None:
                entry = page.get_by_label("Mật khẩu", exact=True)
                expect(entry).to_be_visible()
                expect(page.get_by_role("textbox", name="Mã cổ phiếu")).to_have_count(0)
                entry.fill(password)
                page.get_by_role("button", name="Đăng nhập", exact=True).click()

            page.goto(url)
            login()
            page.set_default_timeout(15000)

            def healthy() -> None:
                self.assertEqual(errors, [])
                self.assertEqual(page.evaluate("window.exceptionsSeen"), [])
                expect(page.locator('[data-testid="stException"]')).to_have_count(0)

            def lookup(code: str) -> None:
                page.get_by_role("textbox", name="Mã cổ phiếu").fill(code)
                page.get_by_role("button", name="Mở định giá").click()
                if code and code not in ("ZZZ", "@#!"):
                    expect(page.locator(".co").filter(has_text=code)).to_have_count(1)
                    expect(page.locator(".co")).to_have_count(1)
                    expect(
                        page.locator(".st-key-comparison_FY").get_by_role("link", name=f":{code})")
                    ).to_have_count(1)
                    expect(page.locator(".st-key-comparison_FY")).to_have_count(1)
                    expect(page.locator('[data-testid="stApp"]')).to_have_attribute(
                        "data-test-script-state", "notRunning", timeout=15000
                    )
                    expect(page.locator(".quote .quote-credit")).to_have_count(1)

            def check_save() -> None:
                expect(
                    page.get_by_text(
                        "Soi chi tiết từng bước tính toán (Kiểm chứng công thức)", exact=True
                    )
                ).to_be_visible()
                restore = page.get_by_role("button", name="Dùng lại số đề xuất", exact=True)
                save = page.get_by_role("button", name="Lưu phân tích", exact=True)
                expect(save).to_be_visible()
                first, second = restore.bounding_box(), save.bounding_box()
                assert first and second
                self.assertAlmostEqual(first["x"], second["x"], delta=2)
                self.assertAlmostEqual(first["width"], second["width"], delta=2)
                self.assertAlmostEqual(second["y"] - first["y"] - first["height"], 16, delta=5)

            def check_panel(code: str, locked: bool = False) -> None:
                action = page.get_by_role(
                    "link", name=f"Mở biểu đồ kỹ thuật TradingView (HOSE:{code})", exact=True
                )
                expect(action).to_have_attribute(
                    "href", f"https://www.tradingview.com/chart/?symbol=HOSE%3A{code}"
                )
                expect(action).to_have_attribute("target", "_blank")
                expect(
                    page.get_by_role("link", name="Mở biểu đồ kỹ thuật TradingView")
                ).to_have_count(1)
                panel = page.locator(".st-key-price_position [data-testid=stAlert]")
                expect(panel).to_have_count(1)
                expect(panel).to_contain_text(
                    "Xác nhận số cổ phiếu"
                    if locked
                    else "chuẩn hóa giữa chu kỳ"
                    if code == "NKG"
                    else "Giá hiện tại"
                )
                fy = page.locator(".st-key-comparison_FY")
                expect(fy).to_contain_text("FY2025")
                expect(fy.get_by_role("link")).to_have_count(1)
                last = fy.locator("[data-testid=stCaptionContainer]").last.bounding_box()
                link = action.bounding_box()
                assert last and link
                self.assertGreater(link["y"], last["y"] + last["height"])
                if not locked:
                    check_save()

            cards = page.locator(".tile .val")
            expect(cards).to_have_count(3, timeout=30000)
            for width in (1024, 390, 1500):
                page.set_viewport_size({"width": width, "height": 1000})
                page.wait_for_function("""() => {
                    const box = s => document.querySelector(s)?.getBoundingClientRect()
                    const c = box('.quote-credit'), h = box('.quote'), p = box('.quote-price small')
                    return c && h && p && c.bottom <= p.top && c.top >= h.top &&
                        c.top - h.top < 28 && Math.abs(h.right - c.right) < 30
                }""")
            books = yaml.safe_load((ROOT / "sector_playbooks.yaml").read_text(encoding="utf8"))
            for code, key in (
                ("HPG", "FCFF"),
                ("MWG", "FCFE"),
                ("VCB", "BANK"),
                ("NLG", "REAL_ESTATE"),
                ("MBB", "BANK"),
                ("KDH", "REAL_ESTATE"),
            ):
                lookup(code)
                expect(page.locator(".co").filter(has_text=code)).to_have_count(1)
                expect(page.locator(".co")).to_have_count(1)
                expect(page.locator(".co")).to_contain_text(code)
                expect(page.get_by_text("TTM Q3/2026", exact=True).first).to_be_visible()
                expect(page.get_by_text("FY2025", exact=True).first).to_be_visible()
                credit = page.locator(".quote .quote-credit")
                expect(credit).to_have_text("Thiết kế & Phát triển bởi PHAM THANH")
                expect(credit).to_be_visible()
                expect(page.locator(".quote-price small").first).to_have_text("Đóng cửa · đồng/cp")
                expect(page.locator(".philosophy")).to_contain_text(
                    " / ".join(books[key]["investors"])
                )
                expect(page.locator(".focus-line")).to_have_text(books[key]["focus"])
                expect(cards).to_have_count(3 if key in ("FCFF", "FCFE") else 0)
                check_panel(code, code in ("MBB", "KDH"))
                healthy()
                if key in ("BANK", "REAL_ESTATE"):
                    save = page.get_by_role("button", name="Lưu phân tích")
                    if code in ("MBB", "KDH"):
                        expect(
                            page.get_by_text("Chờ xác nhận số cổ phiếu", exact=False)
                        ).to_be_visible()
                        expect(save).to_have_count(0)
                        entry = page.locator(f".st-key-sector_shares_{code} input")
                        expect(entry).to_have_value("")
                        for name, part in (
                            ("Vietstock", code + "-ctcp.htm"),
                            ("CafeF", code.lower() + "-cong-ty.chn"),
                        ):
                            link = page.get_by_role("link", name=f"{name} · {code}")
                            expect(link).to_be_visible()
                            self.assertIn(part, link.get_attribute("href") or "")
                        page.locator(f".st-key-sector_pick_{code}_Vietstock button").click()
                        expect(entry).not_to_have_value("")
                        entry.fill("123456789")
                        entry.press("Enter")
                        expect(
                            page.get_by_text("Đã nhập 123.456.789 cổ phiếu " + code)
                        ).to_be_visible()
                        page.locator(f".st-key-sector_source_{code}").get_by_role(
                            "combobox"
                        ).click()
                        page.get_by_role("option", name="Vietstock").click()
                        page.get_by_text("Tôi xác nhận", exact=False).click()
                        expect(page.get_by_text("Đã dùng số cổ phiếu", exact=False)).to_be_visible()
                    check_save()
                    if code in ("VCB", "MBB", "NLG", "KDH"):
                        expect(
                            page.get_by_text(
                                {"VCB": "17.51", "MBB": "22.88", "NLG": "5.22", "KDH": "7.52"}[
                                    code
                                ],
                                exact=True,
                            ).first
                        ).to_be_visible()
                    old = page.get_by_text("P/B hợp lý theo ROE", exact=False)
                    value = old.inner_text()
                    page.locator(f".st-key-sector_roe_{code}").get_by_role("slider").press("PageUp")
                    expect(old).not_to_have_text(value)
                    if code == "NLG":
                        delta = page.locator(f".st-key-sector_land_{code} input")
                        delta.fill("-100")
                        delta.press("Enter")
                        expect(
                            page.get_by_text("Chênh lệch ròng -100 tỷ", exact=False)
                        ).to_be_visible()
                    save.click()
                    ident = {"VCB": 1, "NLG": 2, "MBB": 3, "KDH": 4}[code]
                    expect(page.get_by_text(f"Đã lưu #{ident}", exact=False)).to_be_visible()
                    healthy()
            for symbol in ("TCB", "ACB", "GVR"):
                lookup(symbol)
                expect(page.locator(".quote")).to_contain_text(symbol)
                expect(page.locator(".quote")).to_contain_text("TTM Q3/2026")
                if symbol == "TCB":
                    expect(
                        page.get_by_text("Chờ xác nhận số cổ phiếu", exact=False)
                    ).to_be_visible()
                    entry = page.locator(".st-key-sector_shares_TCB input")
                    entry.fill("123456789")
                    entry.press("Enter")
                    expect(page.get_by_text("Đã nhập 123.456.789 cổ phiếu TCB")).to_be_visible()
                    page.locator(".st-key-sector_source_TCB").get_by_role("combobox").click()
                    page.get_by_role("option", name="HOSE", exact=True).click()
                    page.get_by_text("Tôi xác nhận", exact=False).click()
                    expect(page.get_by_text("Đã dùng số cổ phiếu", exact=False)).to_be_visible()
                if symbol == "GVR":
                    expect(page.get_by_text("Tạm tính · isa3", exact=False)).to_be_visible()
                healthy()
            page.reload()
            expect(page.get_by_role("textbox", name="Mã cổ phiếu")).to_be_visible(timeout=25000)
            expect(page.get_by_label("Mật khẩu", exact=True)).to_have_count(0)
            expect(cards).to_have_count(3, timeout=30000)
            for symbol in ("MBB", "KDH", "TCB"):
                lookup(symbol)
                expect(page.locator(".co")).to_contain_text(symbol)
                expect(page.get_by_text("Đã nhớ 123.456.789", exact=False)).to_be_visible()
                expect(page.get_by_role("button", name="Lưu phân tích")).to_be_visible()
                healthy()
            for stock, phrase in (
                ("PNJ", "thấp hơn cả kịch bản Thận trọng"),
                ("HPG", "đang thấp hơn giá trị Cơ sở"),
                ("MWG", "đang cao hơn giá trị Cơ sở"),
                ("FRT", "đã vượt cả kịch bản Tích cực"),
            ):
                lookup(stock)
                expect(page.locator(".co")).to_contain_text(stock)
                expect(
                    page.get_by_role(
                        "link", name=f"Mở biểu đồ kỹ thuật TradingView (HOSE:{stock})", exact=True
                    )
                ).to_have_count(1)
                summary = page.locator(".st-key-price_position [data-testid=stAlert]")
                expect(summary).to_have_count(1)
                expect(summary).to_contain_text(phrase)
                expect(summary).to_be_visible()
                healthy()
            lookup("NKG")
            expect(page.locator(".co")).to_contain_text("NKG")
            expect(
                page.get_by_text("Giá trị chuẩn hóa giữa chu kỳ 5 năm", exact=True)
            ).to_be_visible()
            check_panel("NKG")
            handle = page.locator(".st-key-auto_NKG_g").get_by_role("slider")
            thumb = page.locator(".st-key-auto_NKG_g [data-testid=stSliderThumbValue]")
            initial = thumb.inner_text()
            assert initial is not None
            handle.press("PageUp")
            expect(page.get_by_text("Đang chỉnh tay", exact=False).first).to_be_visible()
            expect(thumb).not_to_have_text(initial)
            updated = thumb.inner_text()
            assert updated is not None
            page.reload()
            expect(page.get_by_role("textbox", name="Mã cổ phiếu")).to_be_visible(timeout=25000)
            expect(page.get_by_label("Mật khẩu", exact=True)).to_have_count(0)
            expect(page.locator(".co")).to_contain_text("HPG", timeout=30000)
            lookup("NKG")
            expect(page.locator(".co")).to_contain_text("NKG")
            expect(thumb).to_have_text(updated)
            page.get_by_role("button", name="Dùng lại số đề xuất").click()
            expect(thumb).to_have_text(initial)
            healthy()
            for invalid in ("ZZZ", "", "@#!"):
                lookup(invalid)
                expect(page.get_by_text("Đã dừng tính toán", exact=False)).to_be_visible()
                expect(cards).to_have_count(0)
                healthy()
                lookup("MWG")
                expect(page.locator(".co")).to_contain_text("MWG")
                expect(cards).to_have_count(3)
                healthy()
            lookup("HPG")
            expect(page.locator(".co")).to_contain_text("HPG")
            expect(cards).to_have_count(3)
            slider = page.locator(".st-key-auto_HPG_g").get_by_role("slider")
            expect(slider).to_be_visible()
            slider.scroll_into_view_if_needed()
            for dx in (38, -23, 46, -32, 21, -14):
                slider.scroll_into_view_if_needed()
                before = cards.nth(1).inner_text()
                box = slider.locator(
                    "xpath=ancestor::div[./*[@data-testid='stSliderThumbValue']][1]"
                ).bounding_box()
                assert box is not None
                x = box["x"] + box["width"] / 2
                y = box["y"] + box["height"] / 2
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x + dx, y, steps=12)
                page.mouse.up()
                expect(cards.nth(1)).not_to_have_text(before, timeout=10000)
                healthy()
            for i in (1, 2):
                if i == 2:
                    page.get_by_text("BCTC Năm kiểm toán (FY)", exact=True).click()
                    expect(page.locator(".quote")).to_contain_text("FY2025")
                page.get_by_role("button", name="Lưu phân tích").click()
                expect(page.get_by_text(f"Đã lưu #{i + 4}", exact=False)).to_be_visible()
                healthy()
            page.get_by_text("Lịch sử", exact=True).click()
            expect(page.get_by_role("heading", name="Lịch sử định giá")).to_be_visible()
            expect(page.get_by_text("Kỳ đã lưu", exact=False)).to_be_visible()
            healthy()
            connection = sqlite3.connect(db)
            self.addCleanup(connection.close)
            items = connection.execute("SELECT symbol,detail FROM snapshots ORDER BY id").fetchall()
            self.assertEqual([s for s, _ in items[:4]], ["VCB", "NLG", "MBB", "KDH"])
            self.assertEqual(json.loads(items[1][1])["detail"]["adjustment"], -100_000_000_000)
            for code, record in items[2:4]:
                self.assertEqual(json.loads(record)["confirmation"]["symbol"], code)
            self.assertEqual(
                [(s, json.loads(d)["basis"]) for s, d in items[4:]], [("HPG", "TTM"), ("HPG", "FY")]
            )
            for _, record in items:
                pair = json.loads(record)["comparison"]
                self.assertEqual(pair["TTM"]["report_end"], "2026-09-30")
                self.assertEqual(pair["FY"]["report_end"], "2025-12-31")
                self.assertTrue(all(r["scenarios"] for r in pair.values()))
            page.get_by_text("Định giá", exact=True).first.click()
            lookup("CTD")
            expect(page.locator(".co")).to_contain_text("CTD")
            expect(page.locator(".st-key-comparison_FY")).to_contain_text("30/06")
            expect(page.get_by_text("Kỳ đã chọn bị khóa", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Lưu phân tích")).to_have_count(0)
            lookup("HPG")
            expect(page.locator(".quote")).to_contain_text("FY2025")
            page.get_by_text("TTM (4 quý gần nhất)", exact=True).click()
            expect(page.locator(".quote")).to_contain_text("TTM Q3/2026")
            for code in "SSI BVH REE FPT CTD PVS SHS IDC ACV VEA GMD".split():
                exchange = (
                    "HNX"
                    if code in ("PVS", "SHS", "IDC")
                    else "UPCOM"
                    if code in ("ACV", "VEA")
                    else "HOSE"
                )
                lookup(code)
                expect(page.locator(".co").filter(has_text=code)).to_have_count(1)
                expect(page.locator(".co")).to_have_count(1)
                expect(page.locator(".co")).to_contain_text(code)
                branch = {
                    "SSI": "BROKER",
                    "SHS": "BROKER",
                    "BVH": "INSURER",
                    "FPT": "TECH",
                    "CTD": "BUILD",
                    "IDC": "REAL_ESTATE",
                    "VEA": "FCFF",
                }.get(code, "INFRA")
                credit = page.locator(".quote .quote-credit")
                expect(credit).to_have_text("Thiết kế & Phát triển bởi PHAM THANH")
                expect(credit).to_be_visible()
                expect(page.locator(".quote-price small").first).to_have_text("Đóng cửa · đồng/cp")
                expect(page.locator(".philosophy")).to_contain_text(
                    " / ".join(books[branch]["investors"])
                )
                expect(page.locator(".focus-line")).to_have_text(books[branch]["focus"])
                link = page.locator(".st-key-comparison_FY").get_by_role(
                    "link", name=f"Mở biểu đồ kỹ thuật TradingView ({exchange}:{code})"
                )
                expect(link).to_have_attribute(
                    "href", f"https://www.tradingview.com/chart/?symbol={exchange}%3A{code}"
                )
                expect(link).to_be_visible()
                expect(page.get_by_text("Room ngoại còn lại", exact=True)).to_be_visible()
                if exchange == "UPCOM":
                    expect(
                        page.get_by_text("Biên độ thông thường ±15%", exact=False)
                    ).to_be_visible()
                if code == "CTD":
                    expect(page.locator(".st-key-comparison_FY")).to_contain_text("30/06")
                if code not in ("VEA", "IDC"):
                    expect(page.locator(".st-key-price_position")).to_be_visible()
                    expect(page.get_by_text("Beta 2 năm (", exact=False).first).to_be_visible()
                if code == "ACV":
                    expect(page.locator(".st-key-normalized_reference")).to_contain_text(
                        "Tham chiếu chuẩn hóa · đồng/cp"
                    )
                    expect(page.get_by_role("button", name="Lưu phân tích")).to_be_disabled()
                    page.locator(".st-key-sector_v3_ACV_payout").get_by_role("slider").press(
                        "PageUp"
                    )
                    expect(page.locator(".st-key-comparison_TTM")).to_contain_text(
                        "Tham chiếu cổ tức minh họa"
                    )
                    expect(page.get_by_role("button", name="Lưu phân tích")).to_be_disabled()
                    expect(page.locator(".st-key-price_position")).to_contain_text(
                        "Chưa thể so sánh"
                    )
                if code == "VEA":
                    expect(
                        page.get_by_text("Lợi nhuận hoạt động không dương", exact=False).first
                    ).to_be_visible()
                else:
                    check_save()
                healthy()
            self.assertEqual(
                connection.execute("SELECT number FROM share_votes WHERE symbol='GMD'").fetchone(),
                (649337392,),
            )
            page.get_by_text("Khóa API riêng của bạn", exact=True).click()
            page.get_by_label("GEMINI_API_KEY", exact=True).fill("test-only-private")
            page.get_by_label("GEMINI_API_KEY", exact=True).press("Enter")
            page.get_by_role("button", name="Lưu phân tích").click()
            expect(page.get_by_text("Đã lưu #7", exact=False)).to_be_visible()
            page.get_by_text("Lịch sử", exact=True).click()
            with page.expect_download() as download:
                page.get_by_text("Xuất lịch sử (.json)", exact=True).click()
            path = Path(tmp.name) / "export.json"
            download.value.save_as(path)
            body = path.read_bytes()
            self.assertEqual(len(json.loads(body)["records"]), 7)
            self.assertNotIn(b"test-only-private", body)
            page.locator("input[type=file]").set_input_files(path)
            page.get_by_role("button", name="Nạp lại lịch sử (.json)").click()
            expect(page.get_by_text("Đã nạp 0 bản ghi mới", exact=False)).to_be_visible()
            healthy()
            browser.close()
