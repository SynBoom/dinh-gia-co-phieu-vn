import streamlit as st

from auth import TITLE, require_login


def main() -> None:
    st.set_page_config(page_title=TITLE, page_icon="◈", layout="wide")
    require_login()
    from ui.dashboard import render

    render()


main()
