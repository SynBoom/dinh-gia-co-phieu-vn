import hashlib
import hmac
import re
import secrets
import time
from functools import lru_cache

import streamlit as st

COOKIE = "vn_intrinsic_device"
JOURNAL = "vn_journal_device"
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


def write_cookie(token: str, name: str = COOKIE) -> None:
    component = st.components.v2.component(
        "remember_vn_device",
        js="""
export default function({data,parentElement}) {
 const secure = location.protocol === "https:";
 if (!secure && !["localhost","127.0.0.1","[::1]"].includes(location.hostname)) return;
 try {
  if(data.token) localStorage.setItem(data.name,data.token);
  else {
   localStorage.removeItem(data.name);
   if (data.main) localStorage.removeItem(data.journal);
  }
 } catch {
  const warning=document.createElement("small");
  warning.textContent=data.token
   ? "Trình duyệt chặn bộ nhớ trang. Ghi nhớ có thể không hoạt động khi mở lại."
   : "Không thể xóa bộ nhớ trang. Hãy xóa dữ liệu trang trong trình duyệt.";
  parentElement.replaceChildren(warning);
 }
 if (!data.main) return;
 if(secure) document.cookie=data.name+"=; Path=/; Max-Age=0; Secure; SameSite=Lax";
 document.cookie = data.name+"="+data.token+"; Path=/; Max-Age="+data.age+(secure?"; Secure; SameSite=None; Partitioned":"; SameSite=Lax");
}
""",
    )
    component(
        data={
            "name": name,
            "token": token,
            "age": AGE if token else 0,
            "main": name == COOKIE,
            "journal": JOURNAL,
        },
        key="write_" + name,
    )


def restore_device(name: str = COOKIE) -> str:
    component = st.components.v2.component(
        "read_vn_device",
        js="""
export default function({data,setTriggerValue,parentElement}) {
 try {
  const token=localStorage.getItem(data.name);
  if(token) {
   setTriggerValue("saved",token);
   return;
  }
  if (!data.previous) return;
  const message=document.createElement("small");
  message.textContent="Không tìm thấy đăng nhập đã lưu trong hồ sơ trình duyệt này. Hãy dùng cùng hồ sơ và kiểm tra chế độ xóa dữ liệu khi đóng.";
  parentElement.replaceChildren(message);
 } catch {
  const message=document.createElement("small");
  message.textContent="Trình duyệt đang chặn bộ nhớ của trang này.";
  parentElement.replaceChildren(message);
 }
}
""",
    )
    result = component(
        data={"name": name, "previous": name == COOKIE and bool(st.query_params.get("auth"))},
        key="read_" + name,
        on_saved_change=lambda: None,
    )
    return str(result.saved or "")
