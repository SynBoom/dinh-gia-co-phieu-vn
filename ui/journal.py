import hmac
import os
import re
import time
from functools import lru_cache
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values

from auth import Attempts, fingerprint, password
from device_cookie import JOURNAL, issue, restore_device, valid, write_cookie

ss = st.session_state


def setting(key: str) -> str:
    try:
        v = st.secrets.get(key)
    except FileNotFoundError:
        v = None
    if v is None:
        v = os.getenv(key)
    if v is None:
        v = dotenv_values(
            Path(__file__).parents[1] / ".env", interpolate=False, encoding="utf-8-sig"
        ).get(key)
    return v if isinstance(v, str) and v.strip() else ""


@lru_cache(maxsize=4)
def attempts(token: bytes) -> Attempts:
    return Attempts()


def lock() -> None:
    for key in list(ss):
        if str(key).startswith("journal_"):
            ss.pop(key, None)


def version() -> bytes:
    return fingerprint(setting("JOURNAL_PASSWORD") + "\0" + setting("TRADELOG_URL"))


@st.fragment(run_every=10)
def check_session() -> None:
    if time.monotonic() > ss.get("journal_until", 0) or not hmac.compare_digest(
        version(), ss.get("journal_version", b"")
    ):
        lock()
        st.rerun()


def device_key(current: bytes) -> bytes:
    return hmac.digest(
        ss.auth_version, b"journal-v1" + current + ss.device_marker.encode(), "sha256"
    )


def unlock() -> bool:
    secret = setting("JOURNAL_PASSWORD")
    if not secret or hmac.compare_digest(fingerprint(secret), fingerprint(password())):
        lock()
        st.warning("Nhật ký đang khóa. Đặt JOURNAL_PASSWORD riêng trong Streamlit Secrets.")
        return False
    current = version()
    trusted = bool(ss.get("device_marker"))
    if ss.pop("forget_journal", False):
        write_cookie("", JOURNAL)
    elif trusted and "journal_version" not in ss and not ss.get("journal_checked"):
        saved = restore_device(JOURNAL)
        if saved:
            ss.journal_checked = True
            if valid(saved, device_key(current)):
                ss.journal_version = current
                ss.journal_until = time.monotonic() + 1800
    if hmac.compare_digest(current, ss.get("journal_version", b"")) and time.monotonic() < ss.get(
        "journal_until", 0
    ):
        ss.journal_until = time.monotonic() + 1800
        if ss.pop("journal_issue", False) and trusted:
            write_cookie(issue(device_key(current)), JOURNAL)
        check_session()
        return True
    if "journal_version" in ss:
        lock()
    gate = attempts(fingerprint(secret))
    with st.form("journal_login", clear_on_submit=True):
        entered = st.text_input("Mật khẩu riêng của nhật ký", type="password", key="journal_entry")
        remember = st.checkbox(
            "Ghi nhớ nhật ký trên thiết bị này", value=False, disabled=not trusted
        )
        if not trusted:
            st.caption("Để ghi nhớ nhật ký, hãy chọn ghi nhớ khi đăng nhập trang chứng khoán.")
        submit = st.form_submit_button("Mở nhật ký", type="primary")
    if gate.until > time.monotonic():
        st.warning("Đã sai 5 lần. Hãy thử lại sau 60 giây.")
    elif submit:
        if gate.submit(fingerprint(secret), entered):
            ss.journal_issue = remember and trusted
            ss.forget_journal = not ss.journal_issue
            ss.journal_version = current
            ss.journal_until = time.monotonic() + 1800
            st.rerun()
        st.error("Mật khẩu nhật ký không đúng.")
    return False


def render() -> None:
    st.subheader("Nhật ký giao dịch")
    if not unlock():
        return
    url = setting("TRADELOG_URL").strip()
    if re.fullmatch(r"https://script[.]google[.]com/macros/s/[A-Za-z0-9_-]+/exec", url):
        st.link_button("Mở nhật ký giao dịch", url, type="primary")
        st.caption("TradeLog mở trong tab mới. Dùng tài khoản Google đã triển khai nhật ký.")
    else:
        st.warning(
            "Đặt TRADELOG_URL trong Streamlit Secrets bằng URL ứng dụng web Google Apps Script kết thúc bằng /exec."
        )
    if st.button("Khóa nhật ký"):
        lock()
        ss.forget_journal = True
        ss.journal_checked = True
        st.rerun()
