# Shades of Mangoes Ecommerce Website

A simple mango ordering website using Streamlit for the frontend and FastAPI for the backend. Customers submit their name, phone number, address, one or more mango box selections, and notes. The backend saves every order and can send you a confirmation email.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your notification details.

## Run Everything

Run both the FastAPI backend and the Streamlit frontend together:

```powershell
python main.py
```

This starts:

- backend on `http://127.0.0.1:8000`
- frontend on `http://127.0.0.1:8501`

Press `Ctrl+C` in that terminal to stop both.

## Run The Backend Separately

```powershell
uvicorn main:app --reload --port 8000
```

## Run The Frontend Separately

Open a second terminal:

```powershell
streamlit run frontend.py
```

## Edit Products And Design

Mango stock, prices, images, page text, delivery details, and contact cards live in:

```text
mango_stock.json
```

The Streamlit styling lives in:

```text
styles.css
```

The backend also reads `mango_stock.json`, so order totals and stock validation use the same source of truth as the website.

## Brevo Email Notifications

Order emails are sent through Brevo Transactional Email API.

Brevo setup:

1. Create a free Brevo account.
2. In Brevo, verify the sender email you want to use.
3. Create/copy an API v3 key from Brevo SMTP & API settings. Do not use the SMTP password/key.
3. Copy `.env.example` to `.env`.
4. Fill the values like this:

```text
BREVO_API_KEY=your_brevo_api_key
BREVO_SENDER_NAME=Shades of Mangoes
BREVO_SENDER_EMAIL=your_verified_sender@example.com
OWNER_EMAIL=your_order_receiver@example.com
```

If `SAVE_ORDERS_LOCALLY=true`, orders are saved in `data/orders.jsonl`.

For platforms like Vercel, keep:

```text
SAVE_ORDERS_LOCALLY=false
```

That allows the API to accept orders and send notifications without trying to write to the local filesystem.

Check email configuration:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/notifications/status
Invoke-RestMethod http://127.0.0.1:8000/notifications/test-email -Method Post
```
