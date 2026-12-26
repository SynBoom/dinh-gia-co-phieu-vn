import html

import streamlit as st

from normalizer import Block

ss = st.session_state


def fmt(v: float | None) -> str:
    return "—" if v is None else f"{v:,.0f}".replace(",", ".")


def pc(v: float | None) -> str:
    return "—" if v is None else f"{v:.2%}"


def label(text: str) -> None:
    st.markdown('<div class="eyebrow">' + html.escape(text) + "</div>", unsafe_allow_html=True)


def msg(e: Exception) -> str:
    if str(e) == "NONPOSITIVE_EARNINGS":
        return "Lợi nhuận hoạt động không dương. Chưa đủ điều kiện áp dụng mô hình này."
    return (
        str(e)[:200]
        if isinstance(e, (Block, ValueError))
        else "Không đọc được dữ liệu. Kiểm tra kết nối hoặc cấu trúc nguồn."
    )


def go(s: str) -> None:
    ss.ticker = s
    ss.page = "Định giá"
    ss.load_now = True


def reset() -> None:
    for name in list(ss):
        if str(name).startswith(("sector_", "auto_")):
            ss.pop(name, None)
    for k in ("g", "w", "ke", "m", "t"):
        ss.pop(k, None)


def clear_mode() -> None:
    for k in ("data", "scan", "stage", "load_error", "news", "analysis", "scan_meta"):
        ss.pop(k, None)
    reset()


def theme() -> None:
    st.set_page_config(page_title="Giá trị • Việt Nam", page_icon="◈", layout="wide")
    st.markdown(
        """<style>
    .block-container{max-width:1450px;padding-top:4.3rem;padding-bottom:4rem}
    h1,h2,h3{letter-spacing:-.035em}
    [data-testid="stSidebar"]{border-right:1px solid #d5e2e4}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:2rem}
    .brand{display:flex;align-items:center;gap:11px;margin-bottom:24px;font-size:23px;font-weight:750;letter-spacing:-.7px}
    .mark{background:#006855;color:white;width:40px;height:40px;border-radius:12px;text-align:center;line-height:40px}
    .eyebrow{font-size:11px;letter-spacing:1.45px;font-weight:700;color:#487178;text-transform:uppercase}
    .co{font-size:29px;font-weight:750;line-height:1.35;letter-spacing:-1px;margin:7px 0}
    .quote{background:#123948;color:#f5fffe;padding:20px 25px;border-radius:16px;display:flex;justify-content:space-between;gap:15px;align-items:flex-start;flex-wrap:wrap}
    .quote small{color:#b9d9da;font-weight:500}
    .quote>div:first-child{flex:1 1 0;min-width:0;overflow-wrap:anywhere}
    .quote-price{margin-left:auto;text-align:right;max-width:100%}
    .quote .quote-credit{font-size:14px;line-height:1.45;color:#f5fffe;font-weight:550;margin-bottom:10px}
    .quote .quote-credit strong{font-weight:750;color:#9ef5d9;letter-spacing:.035em;white-space:nowrap}
    @media(max-width:760px){.quote{padding:16px}.quote-price{order:-1;width:100%}}
    .hero-price{font-size:32px;font-weight:690;letter-spacing:-1px}
    .tile{background:#fff;border:1px solid #dce6e9;padding:16px 20px;border-radius:14px;min-height:129px}
    .tile.focus{background:#e0f3ed;border-color:#77b7a7}
    .tile .val{font-size:29px;letter-spacing:-1px;font-weight:700}
    .tile small{color:#536d77}
    [data-testid="stVerticalBlockBorderWrapper"]{background:#fff}
    </style>""",
        unsafe_allow_html=True,
    )
