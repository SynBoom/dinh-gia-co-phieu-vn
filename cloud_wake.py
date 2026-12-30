import os
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error, Page, sync_playwright

from app_title import TITLE

URL = "https://dinh-gia-co-phieu-vn.streamlit.app/"
WAKE = "Yes, get this app back up!"


def verify_login(page: Page, timeout: float = 180) -> bool:
    deadline = time.monotonic() + timeout
    clicked = False
    while time.monotonic() < deadline:
        for frame in page.frames:
            origin = urlsplit(frame.url)
            if origin.scheme != "https" or origin.hostname not in (
                urlsplit(URL).hostname,
                "share.streamlit.io",
            ):
                continue
            try:
                if (
                    frame.get_by_role(
                        "heading", name="Đăng nhập · " + TITLE, exact=True
                    ).first.is_visible()
                    and frame.locator('input[type="password"]').first.is_visible()
                    and frame.get_by_role("button", name="Đăng nhập", exact=True).first.is_visible()
                ):
                    return clicked
                wake = frame.get_by_role("button", name=WAKE, exact=True).first
                if not clicked and wake.is_visible():
                    wake.click(timeout=5000)
                    clicked = True
                    print("Đã bấm đánh thức. Đang chờ ứng dụng khởi động.", flush=True)
            except Error:
                if page.is_closed():
                    raise
        page.wait_for_timeout(500)
    raise RuntimeError(
        "Đã bấm đánh thức nhưng chưa thấy màn hình đăng nhập."
        if clicked
        else "Không thấy màn hình đăng nhập hoặc nút đánh thức hợp lệ."
    )


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("HOSE_CHROMIUM"))
        try:
            page = browser.new_page(locale="en-US")
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            woke = verify_login(page)
            print(
                "PASS · Đã đánh thức và xác nhận đăng nhập."
                if woke
                else "PASS · Màn hình đăng nhập đã sẵn sàng."
            )
        finally:
            browser.close()


if __name__ == "__main__":
    try:
        main()
    except Error as exc:
        raise SystemExit(
            f"Không truy cập được ứng dụng bằng Chromium ({type(exc).__name__})."
        ) from None
