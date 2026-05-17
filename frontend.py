import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from frontend_components import (
    load_stock,
    load_styles,
    render_contact_page,
    render_home_page,
    render_order_page,
)

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


st.set_page_config(
    page_title="Shades of Mangoes",
    page_icon="🥭",
    layout="wide",
)


def main() -> None:
    load_styles()
    stock_data, backend_online = load_stock(BACKEND_URL)

    if "page" not in st.session_state:
        st.session_state.page = "Home"

    if st.session_state.page == "Home":
        nav_class = "current-home"
    elif st.session_state.page == "Order":
        nav_class = "current-order"
    else:
        nav_class = "current-contact"

    st.markdown(f'<div class="nav-shell nav-native {nav_class}">', unsafe_allow_html=True)
    current_index = ["Home", "Order", "Contact"].index(st.session_state.page)
    selected_page = st.radio(
        "Navigation",
        ["Home", "Order", "Contact"],
        index=current_index,
        horizontal=True,
        label_visibility="collapsed",
        key="nav_radio",
    )
    st.markdown("</div>", unsafe_allow_html=True)
    st.session_state.page = selected_page

    if st.session_state.page == "Home":
        render_home_page(stock_data, backend_online)
    elif st.session_state.page == "Order":
        render_order_page(stock_data, backend_online, BACKEND_URL)
    else:
        render_contact_page(stock_data, backend_online)


if __name__ == "__main__":
    main()
