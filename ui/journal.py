import hmac
import os
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import streamlit as st
from dotenv import dotenv_values

from auth import Attempts, fingerprint, password
from trade_journal import (
    FIELDS,
    LABELS,
    METHOD,
    RESULTS,
    Book,
    Conflict,
    Row,
    decode,
    encode,
    image,
    raw,
    summary,
)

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
        if str(key).startswith("journal_") and key not in {"journal_temp", "journal_temp_version"}:
            ss.pop(key, None)


def version() -> bytes:
    return fingerprint(setting("JOURNAL_PASSWORD") + "\0" + setting("JOURNAL_DATABASE_URL"))


@st.fragment(run_every=10)
def check_session() -> None:
    if time.monotonic() > ss.get("journal_until", 0) or not hmac.compare_digest(
        version(), ss.get("journal_version", b"")
    ):
        lock()
        st.rerun()


def unlock() -> bool:
    if "journal_temp" in ss and ss.get("journal_temp_version") != version():
        ss.pop("journal_temp", None)
        ss.pop("journal_temp_version", None)
    secret = setting("JOURNAL_PASSWORD")
    if not secret or hmac.compare_digest(fingerprint(secret), fingerprint(password())):
        lock()
        st.warning("Nhật ký đang khóa. Đặt JOURNAL_PASSWORD riêng trong Streamlit Secrets.")
        return False
    current = version()
    if hmac.compare_digest(current, ss.get("journal_version", b"")) and time.monotonic() < ss.get(
        "journal_until", 0
    ):
        ss.journal_until = time.monotonic() + 1800
        check_session()
        return True
    if "journal_version" in ss:
        lock()
    gate = attempts(fingerprint(secret))
    with st.form("journal_login", clear_on_submit=True):
        entered = st.text_input("Mật khẩu riêng của nhật ký", type="password", key="journal_entry")
        submit = st.form_submit_button("Mở nhật ký", type="primary")
    if gate.until > time.monotonic():
        st.warning("Đã sai 5 lần. Hãy thử lại sau 60 giây.")
    elif submit:
        if gate.submit(fingerprint(secret), entered):
            ss.journal_version = current
            ss.journal_until = time.monotonic() + 1800
            st.rerun()
        st.error("Mật khẩu nhật ký không đúng.")
    return False


def reset_form(message: str = "") -> None:
    ss.pop("journal_draft", None)
    ss.journal_nonce = uuid4().hex
    if message:
        ss.journal_message = message
    st.rerun()


def editor(book: Book, method: bool) -> None:
    draft: Row = ss.get("journal_draft", {})
    title = "phương pháp" if method else "giao dịch"
    st.subheader(("Chỉnh sửa " if draft else "Thêm ") + title)
    if draft and st.button("Hủy chỉnh sửa"):
        reset_form()
    nonce = ss.setdefault("journal_nonce", uuid4().hex)
    with st.form("journal_edit_" + nonce):
        cols = st.columns(2 if method else 4)
        name = cols[0].text_input(
            "Tên phương pháp" if method else "Tài sản", draft.get("name", ""), max_chars=120
        )
        side = cols[1].selectbox(
            "Hướng lệnh", ["SELL", "BUY"], index=int(draft.get("side") == "BUY")
        )
        row: Row = dict(
            draft,
            id=draft.get("id", uuid4().hex),
            rev=draft.get("rev", 0),
            name=name.strip(),
            side=side,
            method=method,
        )
        if not method:
            moment = (
                datetime.fromisoformat(draft["when"])
                if draft
                else datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
            )
            day = cols[2].date_input("Ngày giao dịch", moment.date())
            hour = cols[3].time_input("Giờ Việt Nam", moment.time(), step=60)
            row["when"] = datetime.combine(day, hour).isoformat(timespec="minutes")
            row["result"] = st.radio(
                "Kết quả",
                RESULTS,
                index=RESULTS.index(draft.get("result", RESULTS[0])),
                horizontal=True,
            )
        pics = []
        if draft.get("pics"):
            st.markdown("**Ảnh đã lưu**")
            for i, p in enumerate(draft["pics"]):
                left, right = st.columns([1, 3])
                left.image(raw(book.photo(p["url"])), width=100)
                label = right.selectbox(
                    f"Khung ảnh {i + 1}", LABELS, index=LABELS.index(p["label"])
                )
                if not right.checkbox(f"Bỏ ảnh {i + 1}"):
                    pics.append(dict(p, label=label))
        files = {}
        with st.expander("Thêm ảnh biểu đồ · H4, H1, M5, M1 và kết quả", expanded=True):
            upload_cols = st.columns(2)
            for i, frame in enumerate(LABELS):
                files[frame] = upload_cols[i % 2].file_uploader(
                    frame,
                    type=["jpg", "jpeg", "png", "webp", "gif"],
                    accept_multiple_files=True,
                    key=f"journal_file_{nonce}_{frame}",
                )
        pair = st.columns(2)
        for i, (k, label) in enumerate((METHOD if method else FIELDS).items()):
            val = draft.get(k, "")
            if k in {"mt", "order", "risk", "account", "strategy", "rule"}:
                row[k] = pair[i % 2].text_input(
                    label, val, placeholder="Đúng / Sai / Chưa rõ" if k == "rule" else None
                )
            else:
                row[k] = pair[i % 2].text_area(label, val, height=105)
        save = st.form_submit_button("Lưu thay đổi" if draft else "Lưu " + title, type="primary")
    if not save:
        return
    if not row["name"]:
        st.warning("Hãy nhập " + ("tên phương pháp." if method else "tài sản."))
        return
    photos = {}
    for frame, uploads in files.items():
        for file in uploads:
            key = uuid4().hex
            photos[key] = image(file.getvalue())
            pics.append({"label": frame, "url": key})
    row["pics"] = pics
    book.save(row, photos)
    reset_form("Đã lưu " + title + ".")


def history(book: Book, rows: list[Row], method: bool) -> None:
    visible = [r for r in rows if not r.get("deleted") and bool(r.get("method")) == method]
    query = st.text_input("Tìm theo tên hoặc ghi chú", key="journal_q").strip().casefold()
    month = "Tất cả"
    if not method:
        month = st.selectbox(
            "Tháng",
            ["Tất cả", *sorted({r["when"][:7] for r in visible}, reverse=True)],
            key="journal_month",
        )
    matches = [
        r
        for r in visible
        if (month == "Tất cả" or r["when"].startswith(month))
        and any(query in str(v).casefold() for v in r.values())
    ]
    if not matches:
        st.caption("Chưa có mục phù hợp. Điền thông tin ở bên dưới để thêm mới.")
    order = sorted(reversed(matches), key=lambda r: r.get("when", ""), reverse=True)
    for r in order:
        key = r["id"]
        selected = ss.get("journal_view") == key
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.text(f"{r['name']}  ·  {r['side']}" + ("" if method else f"  ·  {r['result']}"))
            left.caption(f"{r.get('when', '').replace('T', ' ')}  ·  {len(r['pics'])} ảnh")
            if right.button("Thu gọn" if selected else "Xem", key="journal_view_" + key):
                ss.journal_view = "" if selected else key
                st.rerun()
            if right.button("Sửa", key="journal_edit_" + key):
                ss.journal_draft = r
                ss.journal_nonce = uuid4().hex
            if selected:
                for k, label in (METHOD if method else FIELDS).items():
                    if r.get(k):
                        st.caption(label)
                        st.text(r[k])
                for pic in r["pics"]:
                    st.image(raw(book.photo(pic["url"])), caption=pic["label"], width="stretch")
                if st.checkbox("Xác nhận xóa mục này", key="journal_confirm_" + key) and st.button(
                    "Xóa khỏi danh sách", key="journal_delete_" + key
                ):
                    book.save(dict(r, deleted=True), {})
                    reset_form("Đã ẩn mục khỏi danh sách.")
    editor(book, method)


def transfer(book: Book, rows: list[Row]) -> None:
    if not rows:
        st.info("Chỉ phục hồi vào kho trống. Chọn bản sao JSON v1 gồm cả ảnh.")
        file = st.file_uploader("Bản sao TradeLog", type="json", key="journal_restore")
        if file and st.button("Phục hồi bản sao"):
            book.restore(*decode(file.getvalue()))
            reset_form("Đã phục hồi nhật ký.")
    else:
        st.caption("Bản sao chứa ghi chú, ảnh và cả mục đã ẩn. Chỉ lưu tại nơi riêng tư.")
        options = sorted({r["when"][:7] for r in rows if not r.get("method")}, reverse=True)
        month = st.selectbox("Phạm vi sao lưu", ["Tất cả", *options])
        if st.button("Tạo bản sao"):
            subset = [
                r
                for r in rows
                if month == "Tất cả" or r.get("method") or r["when"].startswith(month)
            ]
            payload = encode(book, subset)
            if len(payload) > 150_000_000:
                st.error("Bản sao quá lớn. Hãy chọn từng tháng.")
                return
            st.download_button(
                "Tải bản sao JSON",
                payload,
                "TradeLog-" + datetime.now().strftime("%Y%m%d") + ".backup.json",
                "application/json",
                on_click="ignore",
            )


def render() -> None:
    st.subheader("Nhật ký giao dịch")
    if not unlock():
        return
    if st.button("Khóa nhật ký"):
        lock()
        st.rerun()
    url = setting("JOURNAL_DATABASE_URL")
    if not url:
        st.warning(
            "Chưa kết nối kho lâu dài. Bản thử chỉ giữ trong phiên này. Hãy sao lưu trước khi tải lại, đăng xuất hoặc đóng trang."
        )
        if not st.checkbox("Dùng thử trong phiên này", key="journal_demo"):
            return
        ss.journal_temp_version = version()
        book: Book = ss.setdefault("journal_temp", Book(""))
    else:
        book = Book(url)
    tab = st.radio(
        "Nhật ký",
        ["Giao dịch", "Phương pháp", "Thống kê", "Sao lưu"],
        horizontal=True,
        key="journal_tab",
        label_visibility="collapsed",
    )
    if ss.get("journal_last") != tab:
        ss.journal_last = tab
        ss.pop("journal_draft", None)
        ss.pop("journal_view", None)
        ss.journal_nonce = uuid4().hex
    if note := ss.pop("journal_message", None):
        st.success(note)
    try:
        rows = book.rows()
        if url:
            st.caption("Kho riêng PostgreSQL · Giờ Việt Nam")
        if tab == "Thống kê":
            stats = summary(rows)
            if stats:
                st.dataframe(stats, hide_index=True, width="stretch")
                st.caption(
                    "Tỷ lệ thắng chỉ tính lệnh thắng và thua. Tuân thủ dựa trên ghi chú Đúng hoặc Sai của bạn."
                )
            else:
                st.info("Chưa có giao dịch.")
        elif tab == "Sao lưu":
            transfer(book, rows)
        else:
            history(book, rows, tab == "Phương pháp")
    except Conflict:
        st.error("Dữ liệu đã thay đổi. Sao chép ghi chú rồi mở lại mục mới nhất.")
    except psycopg.Error:
        st.error("Không xác nhận được thao tác với kho riêng. Kiểm tra kết nối trước khi ghi lại.")
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        st.error(
            "Kiểm tra lại dữ liệu và ảnh hợp lệ dưới 4,4 MB. Không gửi thông tin cá nhân để báo lỗi."
        )
