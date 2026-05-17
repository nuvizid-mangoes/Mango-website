import base64
import json
from pathlib import Path
from typing import Any

import requests
import streamlit as st


ROOT_DIR = Path(__file__).resolve().parent
STOCK_FILE = ROOT_DIR / "mango_stock.json"
STYLES_FILE = ROOT_DIR / "styles.css"
IMAGES_DIR = ROOT_DIR / "data" / "images"

LOCAL_IMAGE_MAP = {
    "banginapalli": IMAGES_DIR / "banginapalli.jpeg",
    "chinna rasam": IMAGES_DIR / "chinna.jpeg",
    "pedda rasam": IMAGES_DIR / "pedda.jpeg",
    "totapur": IMAGES_DIR / "totapur.jpeg",
    "cheruku rasam": IMAGES_DIR / "cheruku.jpeg",
    "naatu mangoes": IMAGES_DIR / "naatu.jpeg",
    "suvarna rekha": IMAGES_DIR / "suvarna.jpeg",
    "ima pasand": IMAGES_DIR / "ima.jpeg",
    "pedda naatu": IMAGES_DIR / "pedhar.jpeg"
}


def load_styles() -> None:
    if STYLES_FILE.exists():
        styles = STYLES_FILE.read_text(encoding="utf-8")
        st.markdown(f"<style>{styles}</style>", unsafe_allow_html=True)


def read_local_stock() -> dict[str, Any]:
    with STOCK_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


@st.cache_data(show_spinner=False)
def load_stock(backend_url: str) -> tuple[dict[str, Any], bool]:
    try:
        response = requests.get(f"{backend_url}/stock", timeout=8)
        response.raise_for_status()
        return response.json(), True
    except requests.RequestException:
        return read_local_stock(), False


def submit_order(backend_url: str, payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    try:
        response = requests.post(f"{backend_url}/orders", json=payload, timeout=20)
        try:
            data = response.json()
        except ValueError:
            data = {"detail": response.text or "Unexpected backend response."}
        return response.ok, data
    except requests.RequestException as exc:
        return False, {"detail": f"Could not connect to the backend: {exc}"}


def currency(value: int | float) -> str:
    return f"Rs. {value:,.0f}"


def clean_name(mango: dict[str, Any]) -> str:
    display_name = (mango.get("display_name") or "").strip()
    if not display_name or "Ã" in display_name or "à°" in display_name:
        return mango["name"]
    return display_name


def get_name_parts(mango: dict[str, Any]) -> tuple[str, str]:
    display_name = clean_name(mango)
    if "(" in display_name and display_name.endswith(")"):
        primary, secondary = display_name.split("(", 1)
        return primary.strip(), secondary[:-1].strip()
    return display_name, ""


def normalize_name(value: str) -> str:
    return " ".join(value.strip().lower().replace("-", " ").split())


@st.cache_data(show_spinner=False)
def image_to_data_uri(path_str: str) -> str:
    path = Path(path_str)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    suffix = path.suffix.lower().replace(".", "") or "jpeg"
    mime = "jpeg" if suffix == "jpg" else suffix
    return f"data:image/{mime};base64,{encoded}"


def get_image_source(mango: dict[str, Any]) -> str:
    local_path = LOCAL_IMAGE_MAP.get(normalize_name(mango["name"]))
    if local_path and local_path.exists():
        return image_to_data_uri(str(local_path))
    return mango.get("image", "")


def render_top_bar(backend_online: bool) -> None:
    status_text = "Backend connected" if backend_online else "Local preview mode"
    status_class = "status-online" if backend_online else "status-offline"
    st.markdown(
        f"""
        <section class="top-bar">
            <div>
                <span class="eyebrow">Shades of Mangoes</span>
                <h1>Fresh mango orders made simple.</h1>
                <p>Browse the available boxes, choose quantities, and send the order for personal confirmation.</p>
            </div>
           
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_page_intro(title: str, copy: str) -> None:
    st.markdown(
        f"""
        <section class="page-intro">
            <h2>{title}</h2>
            <p>{copy}</p>
        </section>
        """,
        unsafe_allow_html=True,
    )


def render_metrics(stock_data: dict[str, Any]) -> None:
    metrics = stock_data.get("metrics", [])
    if not metrics:
        return

    columns = st.columns(len(metrics))
    for column, metric in zip(columns, metrics):
        with column:
            st.markdown(
                f"""
                <div class="metric-card">
                    <div class="metric-value">{metric.get("value", "")}</div>
                    <div class="metric-label">{metric.get("label", "")}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def build_product_card(mango: dict[str, Any]) -> str:
    primary_name, secondary_name = get_name_parts(mango)
    subtitle_html = f'<p class="product-subtitle">{secondary_name}</p>' if secondary_name else ""
    return f"""
    <article class="product-card">
        <div class="product-image-wrap">
            <img src="{get_image_source(mango)}" alt="{clean_name(mango)}" class="product-image">
        </div>
        <div class="product-body">
            <h3>{primary_name}</h3>
            {subtitle_html}
            <p class="product-price">{currency(mango["box_price"])} per box</p>
            <p class="product-meta">{mango.get("min_pieces", 50)} pieces • {mango.get("weight_range", "15-20 kg")}</p>
            <p class="product-desc">{mango.get("description", "")}</p>
            <p class="product-best">Best for: {mango.get("best_for", "Fresh orders")}</p>
        </div>
    </article>
    """


def render_catalog(mangoes: list[dict[str, Any]]) -> None:
    st.markdown("## Available varieties")
    available_mangoes = [mango for mango in mangoes if mango.get("in_stock", True)]
    if not available_mangoes:
        st.info("No mango boxes are available right now.")
        return

    for index in range(0, len(available_mangoes), 3):
        row = st.columns(3)
        for column, mango in zip(row, available_mangoes[index:index + 3]):
            with column:
                st.markdown(build_product_card(mango), unsafe_allow_html=True)


def render_selection_row(mango: dict[str, Any], max_boxes: int, row_index: int, total_rows: int) -> int:
    info_col, qty_col = st.columns([4.6, 1.1])
    row_classes = ["selection-table-cell"]
    if row_index == 0:
        row_classes.append("selection-row-first")
    if row_index == total_rows - 1:
        row_classes.append("selection-row-last")
    with info_col:
        st.markdown(
            f"""
            <div class="selection-row {' '.join(row_classes)}">
                <div class="selection-copy">
                    <strong class="selection-title">{clean_name(mango)}</strong>
                    <div class="selection-meta">{currency(mango["box_price"])} per box &#8226; {mango.get("weight_range", "15-20 kg")}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with qty_col:
        raw_value = st.text_input(
            f"Boxes for {mango['name']}",
            key=f"boxes_{mango['name']}",
            label_visibility="collapsed",
            placeholder="0",
        ).strip()

    if not raw_value:
        return 0
    if not raw_value.isdigit():
        return -1
    boxes = int(raw_value)
    if boxes > max_boxes:
        return max_boxes + 1
    return boxes

def clear_order_inputs(mangoes: list[dict[str, Any]]) -> None:
    for mango in mangoes:
        st.session_state[f"boxes_{mango['name']}"] = ""
    for field_key in [
        "order_name",
        "order_phone",
        "order_email",
        "order_city",
        "order_address",
        "order_notes",
    ]:
        st.session_state[field_key] = ""


def render_order_form(stock_data: dict[str, Any], backend_url: str) -> None:
    mangoes = [mango for mango in stock_data.get("mangoes", []) if mango.get("in_stock", True)]
    settings = stock_data.get("settings", {})
    min_boxes = int(settings.get("min_boxes", 1))
    max_boxes = int(settings.get("max_boxes", 50))

    if st.session_state.pop("clear_order_form", False):
        clear_order_inputs(mangoes)

    success_notice = st.session_state.pop("order_success_notice", None)

    st.markdown(
        """
        <section class="page-intro order-lead">
            <h2>Place your order</h2>
            <p>Choose one or more boxes, enter your details, and send the request for confirmation.</p>
        </section>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="order-form-shell">', unsafe_allow_html=True)
    st.markdown("### Quantities")
    selected_items = []

    for row_index, mango in enumerate(mangoes):
        boxes = render_selection_row(mango, max_boxes, row_index, len(mangoes))
        if boxes == -1:
            st.error(f"Enter a valid whole number for {clean_name(mango)}.")
            selected_items = []
            break
        if boxes > max_boxes:
            st.error(f"{clean_name(mango)} cannot be more than {max_boxes} boxes.")
            selected_items = []
            break
        if boxes >= min_boxes:
            selected_items.append(
                {
                    "variety": mango["name"],
                    "boxes": boxes,
                    "box_price": mango["box_price"],
                }
            )
    if selected_items:
        total = sum(item["boxes"] * item["box_price"] for item in selected_items)
        st.markdown(
            f"""
            <div class="summary-card">
                <span>{len(selected_items)} selections</span>
                <strong>{currency(total)}</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.caption("Pick at least one box quantity to continue.")

    st.markdown("### Customer details")
    name_col, phone_col = st.columns(2)
    with name_col:
        name = st.text_input("Full name", key="order_name")
    with phone_col:
        phone = st.text_input("Phone number", key="order_phone")

    email_col, city_col = st.columns(2)
    with email_col:
        email = st.text_input("Email address", key="order_email")
    with city_col:
        city = st.text_input("City", key="order_city")

    address = st.text_area("Delivery address", height=100, key="order_address")
    notes = st.text_area("Notes (optional)", height=80, key="order_notes")
    submitted = st.button("Send order request", use_container_width=True, key="send_order_request")
    st.markdown("</div>", unsafe_allow_html=True)

    if success_notice:
        st.success(success_notice.get("title", "Order submitted successfully."))
        message = success_notice.get("message", "").strip()
        if message:
            st.caption(message)

    if not submitted:
        return

    if not selected_items:
        st.error("Please select at least one mango box.")
        return

    payload = {
        "name": name.strip(),
        "phone": phone.strip(),
        "email": email.strip() or None,
        "city": city.strip(),
        "address": address.strip(),
        "notes": notes.strip() or None,
        "items": selected_items,
    }

    success, result = submit_order(backend_url, payload)
    if success:
        st.session_state["order_success_notice"] = {
            "title": f"Order submitted successfully. Your order ID is {result['order_id']}.",
            "message": result.get("message", ""),
        }
        st.session_state["clear_order_form"] = True
        load_stock.clear()
        st.rerun()
    else:
        detail = result.get("detail", "Something went wrong while submitting the order.")
        if isinstance(detail, list):
            detail = "; ".join(item.get("msg", "Validation error") for item in detail)
        st.error(detail)


def render_order_steps(stock_data: dict[str, Any]) -> None:
    steps = stock_data.get("order_steps", [])
    summary = stock_data.get("order_summary", {})
    if not steps and not summary:
        return

    st.markdown('<div class="order-steps-shell">', unsafe_allow_html=True)
    left_col, right_col = st.columns([1.3, 1])
    with left_col:
        st.markdown("## Order process")
        for index, step in enumerate(steps, start=1):
            st.markdown(
                f"""
                <div class="step-card">
                    <div class="step-index">0{index}</div>
                    <div class="step-copy">{step}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    # with right_col:
    #     if summary:
    #         st.markdown(
    #             f"""
    #             <section class="info-band">
    #                 <div class="product-tag">{summary.get("highlight", "")}</div>
    #                 <h3>{summary.get("title", "How it works")}</h3>
    #                 <p>{summary.get("copy", "")}</p>
    #             </section>
    #             """,
    #             unsafe_allow_html=True,
    #         )
    st.markdown("</div>", unsafe_allow_html=True)


def render_contact_cards(stock_data: dict[str, Any]) -> None:
    cards = stock_data.get("contact_cards", [])
    if not cards:
        return

    columns = st.columns(2)
    for index, card in enumerate(cards):
        href = card.get("href", "").strip()
        body = card.get("copy", "")
        if href:
            body = f'<a href="{href}" target="_blank">{body}</a>'

        with columns[index % 2]:
            st.markdown(
                f"""
                <div class="contact-card">
                    <div class="contact-title">{card.get("title", "")}</div>
                    <div class="contact-copy">{body}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_order_page(stock_data: dict[str, Any], backend_online: bool, backend_url: str) -> None:
    render_top_bar(backend_online)
    order_page = stock_data.get("pages", {}).get("order", {})
    render_page_intro(
        order_page.get("title", "Place an Order"),
        order_page.get("copy", "Choose one or more mango boxes, then send your details for confirmation."),
    )
    render_order_steps(stock_data)
    render_order_form(stock_data, backend_url)


def render_home_page(stock_data: dict[str, Any], backend_online: bool) -> None:
    render_top_bar(backend_online)
    home_page = stock_data.get("pages", {}).get("home", {})
    render_page_intro(
        home_page.get("title", "Fresh Mango Boxes"),
        home_page.get("copy", "Beautiful seasonal mango boxes for home orders, gifting, and direct farm pickup."),
    )
    render_metrics(stock_data)
    render_catalog(stock_data.get("mangoes", []))


def render_contact_page(stock_data: dict[str, Any], backend_online: bool) -> None:
    render_top_bar(backend_online)
    contact_page = stock_data.get("pages", {}).get("contact", {})
    render_page_intro(
        contact_page.get("title", "Contact"),
        contact_page.get("copy", "Reach out directly if you want to confirm availability or ask about a box before ordering."),
    )
    render_contact_cards(stock_data)

    info_band = stock_data.get("info_bands", {}).get("contact", {})
    if info_band:
        st.markdown(
            f"""
            <section class="info-band">
                <h3>{info_band.get("title", "Direct contact is always open.")}</h3>
                <p>{info_band.get("copy", "")}</p>
            </section>
            """,
            unsafe_allow_html=True,
        )
