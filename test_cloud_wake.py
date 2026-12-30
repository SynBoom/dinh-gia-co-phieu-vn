import os
from collections.abc import Iterator

import pytest
import yaml
from playwright.sync_api import Page, Route, sync_playwright

from app_title import TITLE
from cloud_wake import URL, WAKE, verify_login


@pytest.fixture(scope="module")
def page() -> Iterator[Page]:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("HOSE_CHROMIUM"))
        try:
            yield browser.new_page()
        finally:
            browser.close()


LOGIN = f'<h1>Đăng nhập · {TITLE}</h1><label>Mật khẩu<input type="password"></label><button>Đăng nhập</button>'


@pytest.mark.parametrize("state", ["ready", "sleep", "broken", "stuck", "wrong", "foreign"])
def test_cloud_login(page: Page, state: str) -> None:
    hits = []

    def respond(route: Route) -> None:
        path = route.request.url
        if path == URL:
            origin = "https://other.invalid/" if state == "foreign" else URL
            html = f'<iframe src="{origin}app"></iframe>'
        elif path.endswith("/login"):
            hits.append(path)
            html = LOGIN
        elif state == "ready":
            html = LOGIN
        elif state == "wrong":
            html = LOGIN.replace(TITLE, "Other")
        elif state == "broken":
            html = "<h1>HTTP 200</h1>"
        else:
            html = f"""<button onclick="location.href='/login'">{WAKE}</button>"""
            if state == "stuck":
                html = html.replace("/login", "/blocked")
        route.fulfill(status=200, body=html, content_type="text/html; charset=utf-8")

    page.route("**/*", respond)
    try:
        page.goto(URL)
        if state in ("ready", "sleep"):
            assert verify_login(page, 5) == (state == "sleep")
        else:
            with pytest.raises(RuntimeError):
                verify_login(page, 1)
        assert len(hits) == int(state == "sleep")
    finally:
        page.unroute("**/*", respond)


def test_workflow_schedule() -> None:
    from pathlib import Path

    config = yaml.safe_load(Path(".github/workflows/keep_alive.yml").read_text(encoding="utf8"))
    assert config["on"]["schedule"] == [{"cron": "17 */6 * * *"}]
    assert "workflow_dispatch" in config["on"]
    assert config["permissions"] == {"contents": "read"}
    assert any(
        step.get("run") == "python cloud_wake.py" for step in config["jobs"]["check"]["steps"]
    )
