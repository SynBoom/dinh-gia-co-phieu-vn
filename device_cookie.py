import hashlib
import hmac
import re
import secrets
import time
from functools import lru_cache

import streamlit as st

COOKIE = "vn_intrinsic_device"
AGE = 365 * 86400


@lru_cache(maxsize=4)
def signing_key(password_hash: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password_hash, b"vn-intrinsic-device-v1", 600000)


def issue(password_hash: bytes, nonce: str | None = None) -> str:
    payload = f"{int(time.time()) + AGE}.{nonce or secrets.token_hex(24)}"
    return payload + "." + hmac.digest(signing_key(password_hash), payload.encode(), "sha256").hex()


def valid(token: str, password_hash: bytes) -> bool:
    if not isinstance(token, str) or not re.fullmatch(
        r"[0-9]{10}\.[a-f0-9]{48}\.[a-f0-9]{64}", token
    ):
        return False
    payload, signature = token.rsplit(".", 1)
    expected = hmac.digest(signing_key(password_hash), payload.encode(), "sha256").hex()
    return hmac.compare_digest(signature, expected) and int(payload.split(".")[0]) > time.time()


def write_cookie(token: str) -> None:
    component = st.components.v2.component(
        "remember_vn_device",
        js="""
export default function({data}) {
 const secure = location.protocol === "https:";
 if (!secure && !["localhost","127.0.0.1","[::1]"].includes(location.hostname)) return;
 try {
  if(data.token) localStorage.setItem(data.name,data.token);
  else localStorage.removeItem(data.name);
 } catch {}
 if(secure) document.cookie=data.name+"=; Path=/; Max-Age=0; Secure; SameSite=Lax";
 document.cookie = data.name+"="+data.token+"; Path=/; Max-Age="+data.age+(secure?"; Secure; SameSite=None; Partitioned":"; SameSite=Lax");
}
""",
    )
    component(data={"name": COOKIE, "token": token, "age": AGE if token else 0}, key="vn_device")


def restore_device() -> str:
    component = st.components.v2.component(
        "read_vn_device",
        js="""
export default function({data,setTriggerValue}) {
 try {
  const token=localStorage.getItem(data.name);
  if(token) setTriggerValue("saved",token);
 } catch {}
}
""",
    )
    result = component(data={"name": COOKIE}, key="vn_device_read", on_saved_change=lambda: None)
    return str(result.saved or "")
