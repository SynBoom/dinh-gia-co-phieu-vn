import streamlit as st

from share_sources import NAMES
from ui.common import fmt, ss


def pick(key: str, value: int) -> None:
    ss[key] = value


def picker(symbol: str, floor: str, values: dict[str, int], key: str) -> None:
    st.caption(
        "Đối chiếu KLCP đang lưu hành trên app DNSE, Vietstock Finance hoặc thông báo HOSE/HNX rồi chọn nhanh bên dưới."
    )
    a, b = st.columns(2)
    a.link_button(f"Vietstock · {symbol}", f"https://finance.vietstock.vn/{symbol}-ctcp.htm")
    b.link_button(
        f"CafeF · {symbol}",
        f"https://cafef.vn/du-lieu/{floor.lower()}/{symbol.lower()}-cong-ty.chn",
    )
    for col, name in zip(st.columns(3) + st.columns(2), NAMES, strict=True):
        value = values.get(name)
        if value is None:
            col.caption(name + " · chưa có số liệu")
        else:
            col.button(
                f"{name} · {fmt(value)}",
                key=f"sector_pick_{symbol}_{name}",
                on_click=pick,
                args=(key, value),
                width="stretch",
            )
