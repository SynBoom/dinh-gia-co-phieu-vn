import json
import os
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from normalizer import check, num
from store import Store, pack

KEYS = ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "LLMAPI_KEY")


def cloud() -> bool:
    return (
        os.getenv(
            "HOSE_DEPLOYMENT", "local" if os.name == "nt" or os.getenv("HOSE_DB") else "cloud"
        )
        == "cloud"
    )


def key_value(name: str) -> str:
    if get_script_run_ctx(suppress_warning=True) is None:
        return ""
    value = st.session_state.get("tmp_" + name, "").strip()
    if value:
        return str(value)
    try:
        return str(st.secrets.get(name, "")).strip()
    except (FileNotFoundError, KeyError):
        return ""


def keys_ui() -> None:
    with st.expander("Khóa API riêng của bạn"):
        st.caption(
            "Chỉ dùng trong phiên này. Khóa được gửi tới máy chủ ứng dụng và nhà cung cấp tương ứng. Không nhập trên máy chủ bạn không tin cậy."
        )
        for k in KEYS:
            st.text_input(k, type="password", key="tmp_" + k)
        st.button("Xóa khóa tạm", on_click=clear_keys)


def clear_keys() -> None:
    for k in KEYS:
        st.session_state["tmp_" + k] = ""


def private_store() -> Store:
    if not cloud():
        return Store()
    if "_private_dir" not in st.session_state:
        st.session_state["_private_dir"] = tempfile.TemporaryDirectory(prefix="valuation-")
    return Store(Path(st.session_state["_private_dir"].name) / "private.sqlite3")


@st.cache_resource
def shared_path() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(prefix="prices-")


def public_store(store: Store) -> Store:
    return Store(Path(shared_path().name) / "public.sqlite3") if cloud() else store


def export_data(store: Store) -> bytes:
    with store.conn() as con:
        rows = [
            dict(r)
            for r in con.execute(
                "SELECT t,symbol,mode,inputs,detail,news,provenance FROM snapshots ORDER BY id"
            )
        ]
    for row in rows:
        for k in ("inputs", "detail", "news", "provenance"):
            row[k] = json.loads(row[k])
    return pack(dict(format="VN-stock-history-1", records=rows)).encode()


def validate_record(r: dict[str, Any]) -> tuple[str, ...]:
    from sources import FROZEN, ONLINE

    check(
        set(r) == {"t", "symbol", "mode", "inputs", "detail", "news", "provenance"},
        "Trường không hợp lệ",
    )
    check(
        r["mode"] in (FROZEN, ONLINE) and re.fullmatch("[A-Z0-9]{3}", r["symbol"]),
        "Mã hoặc nguồn sai",
    )
    datetime.fromisoformat(r["t"])
    for k in ("inputs", "detail", "news", "provenance"):
        check(isinstance(r[k], dict), k)
    for name, val in r["inputs"].items():
        check(isinstance(name, str) and len(name) < 150, "Tên giả định")
        num(val, name)
    d = r["detail"]
    check(d.get("basis", "FY") in ("TTM", "FY"), "Kỳ")
    if "report_end" in d:
        date.fromisoformat(d["report_end"])
    if "report_age_days" in d:
        num(d["report_age_days"], "age")
    check(isinstance(d.get("comparison", {}), dict), "comparison")
    check(d["symbol"] == r["symbol"] and num(d["price"], "price") > 0, "Sai giá hoặc mã")
    date.fromisoformat(d["as_of"])
    check(isinstance(d["flags"], list) and all(isinstance(x, str) for x in d["flags"]), "flags")
    check(isinstance(d["scenarios"], list) and 1 <= len(d["scenarios"]) <= 3, "scenarios")
    for x in d["scenarios"]:
        check(x["name"] in ("Thận trọng", "Cơ sở", "Tích cực"), "scenario")
        num(x["per_share"], "price")
    for e in r["news"].get("events", []):
        check(isinstance(e["published"], str) and isinstance(e["summary"], str), "news")
    if d.get("comparison"):
        for k in ("TTM", "FY"):
            row = d["comparison"][k]
            check(isinstance(row, dict), "report")
            check(isinstance(row.get("period_label", ""), str), "period")
            if "error" in row:
                check(
                    isinstance(row["error"], str)
                    and bool(row["error"])
                    and not row.get("scenarios"),
                    "error",
                )
            else:
                check(
                    row.get("symbol") == r["symbol"] and isinstance(row["metrics"], dict),
                    "comparison",
                )
                date.fromisoformat(row["report_end"])
                num(row["report_age_days"], "age")
                check(
                    isinstance(row["scenarios"], list)
                    and any(x["name"] == "Cơ sở" for x in row["scenarios"]),
                    "scenario",
                )
                check(
                    isinstance(row.get("period_warnings", []), list)
                    and all(isinstance(t, str) for t in row.get("period_warnings", [])),
                    "warnings",
                )
                m = row["metrics"]
                if row.get("v3"):
                    check(
                        isinstance(row["model_label"], str) and isinstance(row["summary"], str),
                        "V3",
                    )
                elif row.get("detail"):
                    for field in (
                        "ROE",
                        "parent",
                        *(("nim", "provision") if "nim" in m else ("inventory", "cfo")),
                    ):
                        if field not in ("nim", "provision") or m[field] is not None:
                            num(m[field], field)
                    for field in ("pb", "roe"):
                        num(row["detail"][field], field)
                else:
                    check(row["method"] in ("FCFF", "FCFE"), "method")
                    for field in ("sales", "parent_NI", row["method"] + "_" + k):
                        num(m[field], field)
                for x in row["scenarios"]:
                    num(x["per_share"], "scenario")
    return (
        r["t"],
        r["symbol"],
        r["mode"],
        *(pack(r[k]) for k in ("inputs", "detail", "news", "provenance")),
    )


def import_data(store: Store, body: bytes) -> int:
    check(len(body) <= 20_000_000, "Tệp quá lớn")
    obj = json.loads(body)
    check(
        obj["format"] == "VN-stock-history-1"
        and isinstance(obj["records"], list)
        and len(obj["records"]) <= 5000,
        "Định dạng",
    )
    rows = [validate_record(x) for x in obj["records"]]
    with store.conn() as con:
        con.execute("BEGIN IMMEDIATE")
        existing = {
            tuple(r)
            for r in con.execute(
                "SELECT t,symbol,mode,inputs,detail,news,provenance FROM snapshots"
            )
        }
        fresh = [r for r in dict.fromkeys(rows) if r not in existing]
        con.executemany(
            "INSERT INTO snapshots(t,symbol,mode,inputs,detail,news,provenance) VALUES(?,?,?,?,?,?,?)",
            fresh,
        )
    return len(fresh)


def transfer(store: Store) -> None:
    st.caption(
        "Tệp cá nhân gồm cả mẫu và trực tuyến. Không lưu khóa API. Hãy xuất trước khi làm mới hoặc đóng phiên trên Cloud."
    )
    st.download_button(
        "Xuất lịch sử (.json)",
        export_data(store),
        file_name="lich_su_dinh_gia.json",
        mime="application/json",
    )
    uploaded = st.file_uploader("Chọn tệp lịch sử cá nhân", type=["json"])
    if st.button("Nạp lại lịch sử (.json)", disabled=uploaded is None) and uploaded is not None:
        try:
            total = import_data(store, uploaded.getvalue())
            st.success(f"Đã nạp {total} bản ghi mới. Bỏ qua bản trùng.")
        except Exception:
            st.error("Không thể nạp tệp. Hãy chọn đúng JSON đã xuất từ ứng dụng.")
