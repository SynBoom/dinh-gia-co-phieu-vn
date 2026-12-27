import hashlib
import hmac
import math
import os
import time
from functools import lru_cache
from pathlib import Path
from threading import Lock

import streamlit as st
from dotenv import dotenv_values

TITLE = "Định giá Nội tại chứng khoán Việt Nam"


class Attempts:
    def __init__(self) -> None:
        self.lock = Lock()
        self.failures = 0
        self.until = 0.0

    def submit(self, expected: bytes, supplied: str) -> bool:
        with self.lock:
            if self.until > time.monotonic():
                return False
            if hmac.compare_digest(expected, fingerprint(supplied)):
                self.failures = 0
                return True
            self.failures += 1
            if self.failures >= 5:
                self.until = time.monotonic() + 60
                self.failures = 0
            return False


@lru_cache(maxsize=4)
def attempts(version: bytes) -> Attempts:
    return Attempts()


def fingerprint(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def password() -> str:
    try:
        value = st.secrets.get("APP_PASSWORD")
    except FileNotFoundError:
        value = None
    if value is None:
        value = os.environ.get("APP_PASSWORD")
    if value is None:
        value = dotenv_values(
            Path(__file__).with_name(".env"), interpolate=False, encoding="utf-8-sig"
        ).get("APP_PASSWORD")
    return value if isinstance(value, str) and value.strip() else ""


@st.fragment(run_every=2)
def countdown() -> None:
    seconds = math.ceil(attempts(fingerprint(password())).until - time.monotonic())
    if seconds <= 0:
        st.rerun()
    st.warning(f"Đã sai 5 lần. Vui lòng đợi {seconds} giây.")


@st.fragment(run_every=10)
def revalidate() -> None:
    if not hmac.compare_digest(st.session_state.get("auth_version", b""), fingerprint(password())):
        st.rerun()


def require_login() -> None:
    secret = password()
    version = fingerprint(secret)
    state = st.session_state
    if "auth_version" in state:
        if secret and hmac.compare_digest(state.auth_version, version):
            revalidate()
            return
        state.clear()
    if not secret:
        st.error(
            "Ứng dụng đang khóa. Chủ ứng dụng cần cấu hình APP_PASSWORD trong Secrets hoặc .env."
        )
        st.stop()
    gate = attempts(version)
    seconds = math.ceil(gate.until - time.monotonic())
    st.title("Đăng nhập · " + TITLE)
    with st.form("access", clear_on_submit=True):
        entry = st.text_input("Mật khẩu", type="password", disabled=seconds > 0)
        submit = st.form_submit_button("Đăng nhập", disabled=seconds > 0)
    if seconds > 0:
        countdown()
    elif submit:
        if gate.submit(version, entry):
            state.auth_version = version
            st.rerun()
        elif gate.until > time.monotonic():
            st.rerun()
        else:
            st.error("Mật khẩu không đúng.")
    st.stop()
