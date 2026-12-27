import html
import json
import re
from dataclasses import asdict, replace
from datetime import date
from typing import Any

import streamlit as st

from cafef_v3 import count, decide
from cloud_session import public_store
from engines.v3_registry import PLUGINS
from market_v3 import NEW, MarketFeed, overview_data
from news import headlines
from normalizer import check, eligible, market, raw
from sector_rates import propose
from share_policy import amounts, synchronize
from share_sources import capital_hint, consensus, profiles
from sources import FROZEN, PLAY
from store import Store, pack
from ui.auto import controls, prepare
from ui.common import fmt, ss
from ui.comparison import compare
from ui.new_sectors import controls as new_controls
from ui.overview import closing, heading
from ui.share_picker import picker
from v3_data import SAMPLE_DAY


def resolve(db: Any, store: Store) -> None:
    s = db.symbol
    d = db.asof
    votes: dict[str, tuple[str, date, int]] = {}
    if not any(k.startswith(s + ":shares") for k in db.fallback):
        try:
            r = eligible(db, s)
            votes["VNDIRECT"] = (s, date.fromisoformat(r["reportDate"]), count(r["value"]))
        except (KeyError, TypeError, ValueError):
            pass
    if s + ":vs" not in db.fallback:
        try:
            page = html.unescape(db.files[s + "_vs.html"])
            check("<title>" + s + ":" in page, "Mã")
            (number,) = re.findall(r"Khối lượng lưu hành.{1,350}?([\d,]{8,})", page, re.S)
            votes["Vietstock"] = (s, db.cafe.observed, count(int(number.replace(",", ""))))
        except (KeyError, TypeError, ValueError):
            pass
    observed = db.cafe.observed
    check(observed >= d and (observed - d).days <= 7, "Thời điểm cổ phiếu khác xa phiên giá")
    if hasattr(db, "profiles"):
        votes.update(db.profiles)
        values = {k: v[2] for k, v in votes.items()}
        if db.cafe.shares:
            values["CafeF"] = db.cafe.shares
        decision, db.issue_notice = consensus(s, d, values, db.cafe.reference.get("issues90", []))
    else:
        decision = decide(s, observed, votes, db.cafe)
    if hasattr(db, "field_sources"):
        db.field_sources["shares"] = " + ".join(decision.sources) or "Chờ xác nhận"
    db.decision = replace(decision, day=d)
    db.evidence = pack(
        dict(
            votes={k: [str(v[1]), v[2]] for k, v in votes.items()},
            CafeF=db.cafe.shares,
            observed=str(observed),
            price_day=str(d),
            issuance90=db.cafe.reference.get("issues90", []),
        )
    )
    db.resolved = decision.shares
    db.vote_count = len(votes) + int(db.cafe.shares is not None)
    synchronize(store, db)
    if db.resolved:
        record(store, db)
    db.fallback = [x for x in db.fallback if x not in (s + ":shares", s + ":vs")]


def record(store: Store, db: Any) -> None:
    d = db.decision
    with store.conn() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS share_votes(mode TEXT,symbol TEXT,day TEXT,evidence TEXT,number INTEGER,decision TEXT,PRIMARY KEY(mode,symbol,day,evidence))"
        )
        c.execute(
            "INSERT OR REPLACE INTO share_votes VALUES(?,?,?,?,?,?)",
            (
                db.mode,
                d.symbol,
                str(d.day),
                db.evidence,
                d.shares,
                pack(asdict(d) | {"day": str(d.day)}),
            ),
        )
    db.provenance["shares_v3"] = {
        "evidence": json.loads(db.evidence),
        "status": d.status,
        "sources": list(d.sources),
        "number": d.shares,
    }


def load(store: Store, mode: str, force: bool, s: str) -> Any:
    feed = MarketFeed(public_store(store), mode, force)
    if feed.demo and s in NEW:
        feed.limit = SAMPLE_DAY
    db = feed.detail(s)
    raw(db, s, str(db.asof))
    if feed.demo and s not in NEW and db.book in ("FCFF", "FCFE"):
        market(db, s)
    db.cafe = overview_data(feed, s)
    if not feed.demo:
        if hasattr(db, "profile_votes"):
            db.profiles = {k: (s, db.cafe.observed, v) for k, v in db.profile_votes.items()}
            for k in ("RoomConLai", "KhoiLuongNNMua", "KhoiLuongNNBan", "latest"):
                current = db.cafe.reference.get(k)
                if (
                    k == "latest"
                    and current
                    and ("latest" not in db.info or current["day"] > db.info["latest"]["day"])
                ):
                    db.field_sources[k] = "CafeF"
                elif k in db.info and (k == "latest" or db.info.get("session") == db.asof):
                    db.cafe.reference[k] = db.info[k]
                elif db.cafe.reference.get(k) is not None:
                    db.field_sources[k] = "CafeF"
            db.field_sources["BCTC"] = db.provider
        else:
            db.profiles = profiles(s, db.cafe.observed, feed.loader)
    if not feed.demo or s in NEW:
        resolve(db, store)
    if db.book in PLUGINS:
        db.auto = propose(feed, db)
    else:
        prepare(feed, db)
    ss.news = []
    ss.news_warning = ""
    if db.book not in PLUGINS:
        try:
            ss.news = headlines(feed, db)
        except Exception:
            ss.news_warning = "Nguồn tin chưa sẵn sàng. Chỉ hiển thị kết quả định lượng."
    db.provenance.update(feed.meta)
    ss.analysis = None
    return db


def locked_view(db: Any) -> Any:
    title = heading(db.symbol, db.info["name"], PLAY[db.book])
    price = raw(db, db.symbol, str(db.asof))
    st.markdown(
        f'<div class="quote"><div>{title}<small>Giá ngày {db.asof:%d/%m/%Y}</small></div>{closing(price)}</div></div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([2, 1], gap="large")
    with left:
        st.subheader("Đối chiếu giá trị nội tại")
        slot = st.container(key="share_confirmation")
        compare(
            {
                k: dict(period_label=name, error="Chờ xác nhận số cổ phiếu lưu hành")
                for k, name in (
                    ("TTM", "TTM"),
                    ("FY", f"FY{db.fy}" if db.symbol != "CTD" else "FY · 30/06"),
                )
            },
            db.symbol,
            header=False,
        )
        with st.container(key="price_position"):
            st.info("Chưa thể so sánh giá trước khi xác nhận số cổ phiếu đang lưu hành.")
    with right, st.container(border=True):
        if db.book in PLUGINS:
            new_controls(db)
        elif db.book in ("BANK", "REAL_ESTATE"):
            if "roe" in db.auto:
                controls(db, db.auto["roe"])
            else:
                st.warning("Thiếu dữ liệu ROE để tạo giả định.")
        else:
            controls(db)
        if db.vote_count < 3:
            st.button("Lưu phân tích", disabled=True, width="stretch")
            st.caption("Chưa đủ nguồn đối chiếu để lưu phân tích. Thử làm mới khi có thêm dữ liệu.")
    reference_panel(db)
    return slot


def guard(db: Any, store: Store) -> None:
    ss.exchange = db.info["floor"]
    if db.provider != "Vietcap":
        info = db.provenance[db.symbol + ":provider"]
        label = "HTTP " + str(info["vietcap_status"]) if info["vietcap_status"] else "gián đoạn"
        if db.provider == "CafeF":
            st.warning(
                f"BCTC dự phòng · CafeF · Vietcap {label}, VNDIRECT không khả dụng. Bảng hiện tại chưa xác nhận ngày công bố. Không dùng cho định giá lịch sử. Dòng tiền quý chỉ tách lũy kế khi đối chiếu được số đầu kỳ."
            )
        else:
            st.info(
                f"BCTC dự phòng · VNDIRECT · Vietcap {label}. Dùng mốc cập nhật của nguồn, chưa xác nhận ngày công bố hay kiểm toán."
            )
    if ss.exchange == "UPCOM":
        st.warning(
            "UPCOM · Biên độ thông thường ±15%. Thanh khoản có thể thấp, cần kiểm tra khối lượng khớp lệnh."
        )
    if db.zero_sessions:
        st.warning(
            f"Có {len(db.zero_sessions)} phiên chưa khớp lệnh sau {db.asof:%d/%m/%Y}. Dùng giá khớp gần nhất, thanh khoản cần thận trọng."
        )
    if not hasattr(db, "decision"):
        return
    if "ChiSoTaiChinh:KlcpLuuHanh=n/a" in db.cafe.errors:
        st.caption("CafeF trả n/a cho KLCP lưu hành. Chỉ dùng các nguồn có số hợp lệ để đối chiếu.")
    if hasattr(db, "profiles"):
        st.caption(f"{db.vote_count}/5 nguồn có số · " + capital_hint(db))
        if db.issue_notice:
            st.info(db.issue_notice)
    if getattr(db, "share_notice", ""):
        st.info(db.share_notice)
    if db.resolved:
        if db.decision.status != "MATCH" or len(db.decision.sources) == 2:
            st.caption(
                f"Số cổ phiếu {fmt(db.resolved)} · "
                + " / ".join(db.decision.sources)
                + " · đối chiếu tại ngày tải, kiểm tra ngày hiệu lực nếu thay đổi vốn."
            )
        return
    slot = locked_view(db)
    with slot:
        form(db, store)


def form(db: Any, store: Store) -> None:
    if db.decision.status == "STALE":
        st.stop()
    if getattr(db, "evidence", ""):
        picker(db.symbol, db.info["floor"], amounts(db.evidence), "sector_manual_" + db.symbol)
    if db.vote_count < 2 or not getattr(db, "evidence", ""):
        st.error("Không đủ hai nguồn tham chiếu. Hãy làm mới dữ liệu.")
        st.stop()
    st.warning("Chưa có đồng thuận hợp lệ về số cổ phiếu đang lưu hành.")
    n = st.number_input(
        "Xác nhận số cổ phiếu đang lưu hành thực tế (cổ phiếu)",
        min_value=1,
        value=None,
        step=1,
        key="sector_manual_" + db.symbol,
    )
    st.caption(
        "Tra hồ sơ Vietstock, CafeF hoặc công bố của doanh nghiệp. Không lấy vốn điều lệ chia mệnh giá."
    )
    source = st.text_input("Nguồn xác nhận và ngày hiệu lực", key="sector_proof_" + db.symbol)
    if not st.button("Xác nhận và lưu", disabled=not n or not source.strip()):
        st.stop()
    synchronize(store, db, source.strip(), count(n))
    if not db.resolved:
        st.stop()
    record(store, db)
    feed = MarketFeed(public_store(store), db.mode)
    feed.floor = db.info["floor"]
    if db.book in PLUGINS:
        db.auto = propose(feed, db)
    else:
        prepare(feed, db)
    st.rerun()


def reference_panel(db: Any) -> None:
    o = db.cafe
    data = o.reference
    with st.container(border=True):
        st.subheader(
            "Thông tin tham khảo · CafeF và các nguồn đối chiếu"
            if hasattr(db, "field_sources")
            else "Thông tin tham khảo · CafeF"
        )
        if hasattr(db, "field_sources"):
            with st.expander("Nguồn từng trường"):
                st.json(db.field_sources)
        stamp = str(data.get("header_time", ""))[:10]
        st.caption(
            f"Lấy dữ liệu {o.observed:%d/%m/%Y} · Mốc bảng giá {stamp or 'chưa có'} · Nguồn khối ngoại không ghi riêng giờ chốt phiên."
        )
        a, b, c = st.columns(3)
        room = data.get("RoomConLai")
        a.metric("Room ngoại còn lại", f"{room:.2f}%" if room is not None else "—")
        b.metric("NN mua (CP)", fmt(data.get("KhoiLuongNNMua")))
        c.metric("NN bán (CP)", fmt(data.get("KhoiLuongNNBan")))
        event = data.get("latest")
        st.markdown("**Cổ tức và tăng vốn gần nhất**")
        if event:
            st.text(
                f"Ngày ghi nhận trên {getattr(db, 'field_sources', {}).get('latest', 'CafeF')} {event['day']} · "
                + " · ".join(event["text"])
            )
            st.caption(
                "Kiểm tra ngày chốt quyền và ngày thanh toán trong thông báo của doanh nghiệp."
            )
        else:
            st.caption("Chưa có sự kiện trong phản hồi.")
        if o.errors:
            st.caption("Thiếu một phần dữ liệu CafeF. Không quy đổi thành 0.")
        if hasattr(db, "evidence"):
            with st.expander("Đối chiếu cổ phiếu lưu hành"):
                st.json(json.loads(db.evidence))
        elif db.mode == FROZEN:
            st.caption(
                "Mẫu V2.1 giữ nguyên xác nhận lịch sử. Dữ liệu CafeF thu sau ngày mẫu chỉ dùng để tham khảo."
            )
