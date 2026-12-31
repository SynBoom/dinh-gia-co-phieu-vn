import hashlib
import hmac
import re
import secrets
import time
from functools import lru_cache
from pathlib import Path

from streamlit.components.v1 import declare_component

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


_device = declare_component("device_state", path=str(Path(__file__).parent / "ui" / "device"))


def write_cookie(token: str, name: str = COOKIE) -> None:
    _device(
        action="write",
        storage_name=name,
        token=token,
        age=AGE if token else 0,
        main=name == COOKIE,
        journal=JOURNAL,
        key=("write_" if token else "clear_") + name,
    )


def restore_device(name: str = COOKIE) -> str:
    result = _device(
        action="read", storage_name=name, main=name == COOKIE, key="read_" + name, default=""
    )
    return result if isinstance(result, str) else ""
