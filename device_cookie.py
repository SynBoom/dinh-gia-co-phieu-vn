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
 const report=(text)=>{
  const line=document.createElement("small");
  line.setAttribute("role","status");
  line.textContent=text;
  parentElement.replaceChildren(line);
 };
 const secure = location.protocol === "https:";
 if (!secure && !["localhost","127.0.0.1","[::1]"].includes(location.hostname)) return;
 let local=false, cookie=false;
 try {
  if(data.token) localStorage.setItem(data.name,data.token);
  else {
   localStorage.removeItem(data.name);
   if (data.main) localStorage.removeItem(data.journal);
  }
  local=localStorage.getItem(data.name)===(data.token || null);
 } catch {}
 if(data.main) {
  try {
   const base=data.name+"="+data.token+"; Path=/; Max-Age="+data.age;
   const suffix=secure?"; Secure; SameSite=None; Partitioned":"; SameSite=Lax";
   if(secure && !data.token) document.cookie=base+"; Secure; SameSite=Lax";
   document.cookie=base+suffix;
   cookie=document.cookie.split("; ").some(x=>x.startsWith(data.name+"=") && (!data.token || x===data.name+"="+data.token));
  } catch {}
 }
 if(!data.token) {
  if(!local || cookie) report("Chưa xác nhận được việc xóa phiên. Hãy xóa dữ liệu trang trên máy dùng chung.");
 } else if(local) {
  report(data.main?"Đã lưu đăng nhập trên trình duyệt này.":"Đã lưu đăng nhập nhật ký trên trình duyệt này.");
 } else if(cookie) {
  report("Chỉ lưu được cookie. Bộ nhớ trang bị chặn nên không thể ghi nhớ riêng nhật ký.");
 } else {
  report("Không lưu được đăng nhập. Hãy kiểm tra quyền lưu dữ liệu của trang trong trình duyệt.");
 }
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
 let token="", blocked=false;
 try { token=localStorage.getItem(data.name) || ""; } catch { blocked=true; }
 if(!token && data.main) {
  try {
   const prefix=data.name+"=";
   token=document.cookie.split("; ").find(x=>x.startsWith(prefix))?.slice(prefix.length) || "";
  } catch {}
 }
 const message=document.createElement("small");
 message.setAttribute("role","status");
 if(token) {
  message.textContent="Đang kiểm tra đăng nhập đã lưu…";
  parentElement.replaceChildren(message);
  setTriggerValue("saved",token);
  return;
 }
 message.textContent=blocked
  ? "Trình duyệt đang chặn bộ nhớ của trang này."
  : data.main
   ? "Không tìm thấy đăng nhập đã lưu trong trình duyệt này."
   : "Chưa có đăng nhập nhật ký đã lưu trong trình duyệt này.";
 parentElement.replaceChildren(message);
}
""",
    )
    result = component(
        data={"name": name, "main": name == COOKIE},
        key="read_" + name,
        on_saved_change=lambda: None,
    )
    return str(result.saved or "")
