import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field, model_validator


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
ORDERS_FILE = DATA_DIR / "orders.jsonl"
STOCK_FILE = ROOT_DIR / "mango_stock.json"
SAVE_ORDERS_LOCALLY = os.getenv("SAVE_ORDERS_LOCALLY", "false").strip().lower() in {"1", "true", "yes", "on"}

load_dotenv(ROOT_DIR / ".env")


class OrderItem(BaseModel):
    variety: str
    boxes: float = Field(gt=0, le=50)
    box_price: int = Field(gt=0)

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_quantity_fields(cls, data: Any) -> Any:
        if isinstance(data, dict) and "boxes" not in data and "quantity_kg" in data:
            data = {
                **data,
                "boxes": data["quantity_kg"],
                "box_price": data.get("price_per_kg", data.get("box_price", 1)),
            }
        return data


class OrderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=8, max_length=20)
    email: Optional[EmailStr] = None
    address: str = Field(min_length=8, max_length=300)
    city: str = Field(min_length=2, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=500)
    items: list[OrderItem] = Field(default_factory=list, min_length=1)

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_single_item(cls, data: Any) -> Any:
        if isinstance(data, dict) and "items" not in data and "item" in data:
            data = {**data, "items": [data["item"]]}
        return data


class OrderResponse(BaseModel):
    order_id: str
    status: str
    message: str


class MessageResponse(BaseModel):
    status: str
    message: str


class NotificationStatus(BaseModel):
    email_enabled: bool
    provider: str
    api_key_configured: bool
    sender_email_configured: bool
    owner_email_configured: bool


app = FastAPI(title="Shades of Mangoes API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/notifications/status", response_model=NotificationStatus)
def notification_status() -> NotificationStatus:
    return NotificationStatus(
        email_enabled=email_settings_complete(),
        provider="brevo",
        api_key_configured=bool(get_env_value("BREVO_API_KEY")),
        sender_email_configured=bool(get_env_value("BREVO_SENDER_EMAIL")),
        owner_email_configured=bool(get_env_value("OWNER_EMAIL")),
    )


@app.get("/stock")
def stock() -> dict[str, Any]:
    return load_stock_data()


@app.post("/notifications/test-email", response_model=MessageResponse)
def send_test_email() -> MessageResponse:
    if not email_settings_complete():
        raise HTTPException(
            status_code=400,
            detail="Brevo email settings are incomplete. Add BREVO_API_KEY, BREVO_SENDER_EMAIL, and OWNER_EMAIL in .env.",
        )

    body = "\n".join(
        [
            "Brevo test email from Shades of Mangoes.",
            "",
            "If you received this email, backend order notifications are configured correctly.",
        ]
    )

    try:
        send_email_notification("EMAIL-TEST", body)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Test email failed: {exc}",
        ) from exc

    return MessageResponse(
        status="sent",
        message="Brevo test email sent to OWNER_EMAIL.",
    )


@app.post("/orders", response_model=OrderResponse)
def create_order(order: OrderCreate) -> OrderResponse:
    items = build_order_items(order.items)
    order_id = datetime.now().strftime("MANGO-%Y%m%d-%H%M%S")
    total_amount = sum(item["boxes"] * item["box_price"] for item in items)

    order_record = {
        "order_id": order_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "total_amount": total_amount,
        **order.model_dump(exclude={"items"}),
        "items": items,
    }

    if SAVE_ORDERS_LOCALLY:
        try:
            save_order(order_record)
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Order could not be saved: {exc}",
            ) from exc

    notify_owner(order_record)
    notify_customer(order_record)

    return OrderResponse(
        order_id=order_id,
        status="received",
        message="Order received. We will contact the customer for confirmation.",
    )


def save_order(order_record: dict) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    with ORDERS_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(order_record, ensure_ascii=True) + "\n")


def load_stock_data() -> dict[str, Any]:
    with STOCK_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_available_mango(variety: str) -> Optional[dict[str, Any]]:
    requested_variety = variety.strip().casefold()
    for mango in load_stock_data()["mangoes"]:
        if mango["name"].casefold() == requested_variety and mango.get("in_stock", True):
            return mango
    return None


def build_order_items(requested_items: list[OrderItem]) -> list[dict[str, Any]]:
    order_items = []
    seen_varieties = set()

    for requested_item in requested_items:
        mango = get_available_mango(requested_item.variety)
        if not mango:
            raise HTTPException(
                status_code=400,
                detail=f"{requested_item.variety} is not available.",
            )

        variety_key = mango["name"].casefold()
        if variety_key in seen_varieties:
            raise HTTPException(
                status_code=400,
                detail=f"{mango['name']} was selected more than once.",
            )
        seen_varieties.add(variety_key)

        order_items.append(
            {
                "variety": mango["name"],
                "display_name": mango["display_name"],
                "boxes": requested_item.boxes,
                "box_price": mango["box_price"],
                "min_pieces": mango["min_pieces"],
                "weight_range": mango["weight_range"],
                "line_total": requested_item.boxes * mango["box_price"],
            }
        )

    return order_items


def notify_owner(order_record: dict) -> None:
    if not email_settings_complete():
        print(
            "Owner email notification skipped. Add BREVO_* settings in .env "
            "to receive order alerts by email."
        )
        return

    notification_body = build_notification_body(order_record)

    try:
        owner_email = get_env_value("OWNER_EMAIL")
        send_email_notification(order_record["order_id"], notification_body, [owner_email])
    except Exception as exc:
        print(f"Owner email notification failed: {exc}")


def notify_customer(order_record: dict) -> None:
    customer_email = order_record.get("email")
    if not customer_email:
        return

    if not email_settings_complete():
        print(
            "Customer email notification skipped. Ensure BREVO_API_KEY, BREVO_SENDER_EMAIL, "
            "and OWNER_EMAIL are set in .env."
        )
        return

    customer_body = build_customer_notification_body(order_record)

    try:
        send_email_notification(order_record["order_id"], customer_body, [customer_email])
    except Exception as exc:
        print(f"Customer email notification failed: {exc}")


def build_notification_body(order: dict) -> str:
    item_lines = []
    for item in order["items"]:
        item_lines.append(
            (
                f"- {item['display_name']}: {item['boxes']} box(es) x "
                f"Rs. {item['box_price']} = Rs. {item['line_total']:.0f} "
                f"({item['min_pieces']} pcs/box, approx {item['weight_range']})"
            )
        )

    lines = [
        f"New mango order: {order['order_id']}",
        "",
        f"Customer: {order['name']}",
        f"Phone: {order['phone']}",
        f"Email: {order.get('email') or 'Not provided'}",
        f"Address: {order['address']}, {order['city']}",
        "",
        "Items:",
        *item_lines,
        "",
        f"Estimated total: Rs. {order['total_amount']:.0f}",
        "",
        f"Notes: {order.get('notes') or 'None'}",
    ]
    return "\n".join(lines)


def send_email_notification(order_id: str, body: str, recipients: list[str]) -> bool:
    api_key = get_env_value("BREVO_API_KEY")
    sender_email = get_env_value("BREVO_SENDER_EMAIL")
    sender_name = get_env_value("BREVO_SENDER_NAME", "Shades of Mangoes")

    if not all([api_key, sender_email]) or not recipients:
        return False

    unique_recipients = [
        {"email": email.strip()} for email in dict.fromkeys(recipients) if email and email.strip()
    ]
    if not unique_recipients:
        return False

    response = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        json={
            "sender": {"name": sender_name, "email": sender_email},
            "to": unique_recipients,
            "subject": f"New Mango Order - {order_id}",
            "textContent": body,
        },
        timeout=20,
    )

    if response.status_code == 401:
        raise RuntimeError(
            "Brevo rejected the API key. Create/copy an API v3 key from Brevo SMTP & API settings, not the SMTP password."
        )
    if response.status_code >= 300:
        raise RuntimeError(f"Brevo returned {response.status_code}: {response.text}")

    return True


def build_customer_notification_body(order: dict) -> str:
    item_lines = []
    for item in order["items"]:
        item_lines.append(
            (
                f"- {item['display_name']}: {item['boxes']} box(es) x "
                f"Rs. {item['box_price']} = Rs. {item['line_total']:.0f} "
                f"({item['min_pieces']} pcs/box, approx {item['weight_range']})"
            )
        )

    lines = [
        f"Thank you for your order, {order['name']}!",
        "",
        f"Order ID: {order['order_id']}",
        "",
        "We have received your request and will contact you soon to confirm availability, delivery time, and final payment.",
        "",
        "Order details:",
        *item_lines,
        "",
        f"Estimated total: Rs. {order['total_amount']:.0f}",
        "",
        f"Delivery address: {order['address']}, {order['city']}",
        f"Contact phone: {order['phone']}",
        "",
        f"Notes: {order.get('notes') or 'None'}",
        "",
        "If you need to change anything, reply to this email or contact us directly.",
    ]
    return "\n".join(lines)


def email_settings_complete() -> bool:
    required_settings = ["BREVO_API_KEY", "BREVO_SENDER_EMAIL", "OWNER_EMAIL"]
    return all(get_env_value(setting) for setting in required_settings)


def get_env_value(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()
