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

from app_title import TITLE as TITLE
from device_cookie import COOKIE, issue, valid, write_cookie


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


def device_marker(token: str) -> str:
    return fingerprint(token.split(".")[1]).hex()


def require_login() -> None:
    secret = password()
    version = fingerprint(secret)
    state = st.session_state
    token = st.context.cookies.get(COOKIE, "")
    marker = st.query_params.get("auth", "")
    if (
        secret
        and not state.get("forgot_device")
        and "auth_version" not in state
        and not valid(token, version)
    ):
        from device_cookie import restore_device

        saved = restore_device() if not state.get("restore_failed") else ""
        if valid(saved, version):
            token = saved
        elif saved:
            state.restore_failed = True
    if (
        secret
        and "auth_version" not in state
        and not state.get("forgot_device")
        and valid(token, version)
    ):
        state.auth_version = version
        state.issue_cookie = True
        state.device_nonce = token.split(".")[1]
    if "auth_version" in state:
        if secret and hmac.compare_digest(state.auth_version, version):
            if state.get("issue_cookie"):
                signed = issue(version, state.get("device_nonce"))
                state.device_marker = device_marker(signed)
                state.pending_device = (signed, time.monotonic() + 15)
                state.issue_cookie = False
                state.pop("device_nonce", None)
            if "pending_device" in state:
                signed, until = state.pending_device
                if time.monotonic() < until:
                    write_cookie(signed)
                else:
                    del state.pending_device
            if state.get("device_marker") and marker != state.device_marker:
                st.query_params["auth"] = state.device_marker
            if st.sidebar.button("Đăng xuất khỏi thiết bị", key="forget_device"):
                if "auth" in st.query_params:
                    del st.query_params["auth"]
                state.clear()
                state.forgot_device = True
                st.rerun()
            revalidate()
            return
        state.clear()
        state.forgot_device = True
    if state.get("forgot_device") and "auth" in st.query_params:
        del st.query_params["auth"]
    if not secret:
        st.error(
            "Ứng dụng đang khóa. Chủ ứng dụng cần cấu hình APP_PASSWORD trong Secrets hoặc .env."
        )
        st.stop()
    if state.get("forgot_device"):
        write_cookie("")
    elif state.get("restore_failed"):
        st.caption("Đăng nhập đã lưu không còn hiệu lực. Hãy đăng nhập lại.")
    gate = attempts(version)
    seconds = math.ceil(gate.until - time.monotonic())
    st.title("Đăng nhập · " + TITLE)
    st.caption("Ghi nhớ thiết bị · v3 · Chỉ bật trên máy cá nhân.")
    with st.form("access", clear_on_submit=True):
        entry = st.text_input("Mật khẩu", type="password", disabled=seconds > 0)
        remember = st.checkbox("Ghi nhớ đăng nhập trên thiết bị này", value=True)
        submit = st.form_submit_button("Đăng nhập", disabled=seconds > 0)
    if seconds > 0:
        countdown()
    elif submit:
        if gate.submit(version, entry):
            state.pop("forgot_device", None)
            state.pop("restore_failed", None)
            if not remember and "auth" in st.query_params:
                del st.query_params["auth"]
            state.issue_cookie = remember
            state.auth_version = version
            st.rerun()
        elif gate.until > time.monotonic():
            st.rerun()
        else:
            st.error("Mật khẩu không đúng.")
    st.stop()
