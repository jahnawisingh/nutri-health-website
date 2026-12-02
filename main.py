
import os
import json
import secrets
import sqlite3
import datetime
import hmac
import hashlib
import base64
import logging

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nutri_health")

BASE = Path(__file__).resolve().parent
DATA = BASE

DB_PATH = Path(
    os.getenv("DATABASE_PATH", str(BASE / "restaurant.db"))
)

MENU = json.loads(
    (BASE / "menu.json").read_text(encoding="utf-8")
)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

app = FastAPI(title="Nutri × Health")


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_inputs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            business_date TEXT NOT NULL,
            product_name TEXT NOT NULL,
            orders INTEGER NOT NULL DEFAULT 0,
            stock_on_hand REAL,
            notes TEXT DEFAULT ''
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS stock(
            ingredient TEXT PRIMARY KEY,
            quantity REAL NOT NULL,
            unit TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    conn.commit()
    return conn


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class LoginIn(BaseModel):
    password: str


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1200)


class DailyInput(BaseModel):
    business_date: str
    product_name: str
    orders: int = Field(ge=0, le=10000)
    stock_on_hand: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=500)


class StockInput(BaseModel):
    ingredient: str
    quantity: float = Field(ge=0)
    unit: str


# --------------------------------------------------
# PUBLIC WEBSITE
# --------------------------------------------------

@app.get("/")
def home():
    return FileResponse(BASE / "index.html")


@app.get("/styles.css")
def styles():
    return FileResponse(
        BASE / "styles.css",
        media_type="text/css"
    )


@app.get("/app.js")
def javascript():
    return FileResponse(
        BASE / "app.js",
        media_type="application/javascript"
    )


ALLOWED_IMAGES = {
    "brand-opening-poster.jpg",
    "brand-promo.jpg",
    "broccoli-paneer-salad.jpg",
    "sandwich.jpg",
    "storefront.jpg"
}


@app.get("/images/{filename}")
def image_file(filename: str):
    if filename not in ALLOWED_IMAGES:
        raise HTTPException(404, "Image not found")

    return FileResponse(BASE / filename)


# --------------------------------------------------
# HEALTH AND MENU APIs
# --------------------------------------------------

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL,
        "menu_items": len(MENU)
    }


@app.get("/api/menu")
def menu():
    return MENU


# --------------------------------------------------
# OWNER LOGIN
# --------------------------------------------------

@app.post("/api/admin/login")
def login(payload: LoginIn):

    if not ADMIN_PASSWORD:
        raise HTTPException(
            503,
            "Owner dashboard is not configured. Set ADMIN_PASSWORD on the server."
        )

    if not secrets.compare_digest(
        payload.password,
        ADMIN_PASSWORD
    ):
        raise HTTPException(401, "Incorrect password.")

    return {"token": make_session()}


def make_session():

    secret = os.getenv("SESSION_SECRET", ADMIN_PASSWORD)

    if not secret:
        raise HTTPException(
            503,
            "Owner dashboard is not configured."
        )

    issued = str(
        int(datetime.datetime.now(
            datetime.timezone.utc
        ).timestamp())
    )

    nonce = secrets.token_urlsafe(12)
    payload = f"{issued}.{nonce}"

    signature = hmac.new(
        secret.encode(),
        payload.encode(),
        hashlib.sha256
    ).hexdigest()

    token = f"{payload}.{signature}"

    return base64.urlsafe_b64encode(
        token.encode()
    ).decode().rstrip("=")


def require_admin(authorization: Optional[str]):

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            401,
            "Please sign in to the owner dashboard."
        )

    token = authorization.split(" ", 1)[1]

    try:
        decoded = base64.urlsafe_b64decode(
            token + "=" * (-len(token) % 4)
        ).decode()

        issued, nonce, signature = decoded.split(".", 2)

        payload = f"{issued}.{nonce}"

        secret = os.getenv(
            "SESSION_SECRET",
            ADMIN_PASSWORD
        )

        expected = hmac.new(
            secret.encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()

        age = (
            int(datetime.datetime.now(
                datetime.timezone.utc
            ).timestamp())
            - int(issued)
        )

        if (
            not secret
            or not hmac.compare_digest(signature, expected)
            or age < 0
            or age > 12 * 60 * 60
        ):
            raise ValueError("Invalid session")

    except Exception:
        raise HTTPException(
            401,
            "Your session has expired. Please sign in again."
        )


# --------------------------------------------------
# DAILY POS OBSERVATIONS
# --------------------------------------------------

@app.post("/api/admin/daily-input")
def add_daily_input(
    payload: DailyInput,
    authorization: Optional[str] = Header(default=None)
):

    require_admin(authorization)

    known = {p["name"] for p in MENU}

    if payload.product_name not in known:
        raise HTTPException(
            400,
            "Choose a product from the restaurant menu."
        )

    conn = db()

    conn.execute(
        """
        INSERT INTO daily_inputs(
            created_at,
            business_date,
            product_name,
            orders,
            stock_on_hand,
            notes
        )
        VALUES(?,?,?,?,?,?)
        """,
        (
            datetime.datetime.now().isoformat(),
            payload.business_date,
            payload.product_name,
            payload.orders,
            payload.stock_on_hand,
            payload.notes
        )
    )

    conn.commit()
    conn.close()

    return {"saved": True}


# --------------------------------------------------
# OWNER DASHBOARD SUMMARY
# --------------------------------------------------

@app.get("/api/admin/summary")
def summary(
    authorization: Optional[str] = Header(default=None)
):

    require_admin(authorization)

    conn = db()

    rows = conn.execute(
        """
        SELECT
            business_date,
            product_name,
            SUM(orders) orders,
            MAX(stock_on_hand) stock_on_hand
        FROM daily_inputs
        GROUP BY business_date, product_name
        ORDER BY business_date DESC
        """
    ).fetchall()

    stocks = conn.execute(
        """
        SELECT ingredient, quantity, unit, updated_at
        FROM stock
        ORDER BY ingredient
        """
    ).fetchall()

    conn.close()

    return {
        "daily_inputs": [dict(x) for x in rows],
        "stock": [dict(x) for x in stocks]
    }


# --------------------------------------------------
# INGREDIENT STOCK MANAGEMENT
# --------------------------------------------------

@app.post("/api/admin/stock")
def update_stock(
    payload: StockInput,
    authorization: Optional[str] = Header(default=None)
):

    require_admin(authorization)

    conn = db()

    conn.execute(
        """
        INSERT INTO stock(
            ingredient,
            quantity,
            unit,
            updated_at
        )
        VALUES(?,?,?,?)

        ON CONFLICT(ingredient)
        DO UPDATE SET
            quantity=excluded.quantity,
            unit=excluded.unit,
            updated_at=excluded.updated_at
        """,
        (
            payload.ingredient.strip(),
            payload.quantity,
            payload.unit.strip(),
            datetime.datetime.now().isoformat()
        )
    )

    conn.commit()
    conn.close()

    return {"saved": True}


# --------------------------------------------------
# GEMINI OPERATIONS CHATBOT
# --------------------------------------------------

@app.post("/api/admin/chat")
async def admin_chat(
    payload: ChatIn,
    authorization: Optional[str] = Header(default=None)
):

    require_admin(authorization)

    if not GEMINI_API_KEY:
        logger.error("Gemini API key is missing from Render environment.")

        raise HTTPException(
            503,
            "Gemini is not configured. Check GEMINI_API_KEY in Render."
        )

    try:

        # Fetch owner-entered records
        conn = db()

        sales = conn.execute(
            """
            SELECT
                business_date,
                product_name,
                SUM(orders) orders,
                MAX(stock_on_hand) stock_on_hand
            FROM daily_inputs
            GROUP BY business_date, product_name
            ORDER BY business_date DESC
            LIMIT 300
            """
        ).fetchall()

        stocks = conn.execute(
            """
            SELECT ingredient, quantity, unit
            FROM stock
            """
        ).fetchall()

        conn.close()

        # Verified restaurant context
        context = {
            "restaurant": "Nutri × Health Cafe, Mira Road East, Thane, Maharashtra",

            "menu": MENU,

            "owner_entered_order_and_stock_records": [
                dict(x) for x in sales
            ],

            "current_stock_records": [
                dict(x) for x in stocks
            ],

            "operating_information": {
                "hours": "11:00 AM–11:00 PM (owner-provided; confirm against current store schedule)",

                "staff": "2 chefs, 1 service person, 1 temporary support person",

                "known_busy_periods": "Weekday 4:00 PM–8:00 PM; student lunch rush (exact timing not confirmed)"
            },

            "data_limitations": (
                "Only one itemised POS transaction was supplied "
                "in the initial project material. There is not enough "
                "actual item-level history to validate demand forecasts. "
                "Demonstration workbook scenario values are not actual sales."
            )
        }

        system = """
You are the private operations assistant for Nutri × Health Cafe.

Answer only from the JSON context supplied with the user question.

Never invent sales, stock, recipes, ingredient quantities,
supplier lead times, customer counts, preparation times,
profits, or demand forecasts.

If the requested fact is absent, say clearly:
'I don't have verified data for that yet.'

Then state exactly what input is needed.

Never treat demonstration or simulated workbook data as actual sales.

Do not claim to have live POS access.
The current app only uses owner-entered records unless a POS
integration is separately implemented.

For arithmetic, show the inputs and calculation.

Do not provide a stock purchase quantity unless both a verified
recipe/BOM and a verified current stock count exist.

If either is missing, explain that a reliable quantity cannot
be calculated.

You may describe the known busy periods as owner-reported
patterns, not measured forecasts.

Keep answers concise, practical, and in Indian English.

Do not make medical or nutrition claims about menu items.
"""

        # Import Google Gemini SDK
        from google import genai

        logger.info(
            "Starting Gemini request. Model: %s",
            GEMINI_MODEL
        )

        client = genai.Client(
            api_key=GEMINI_API_KEY
        )

        response = client.models.generate_content(
            model=GEMINI_MODEL,

            contents=(
                f"{system}\n\n"
                f"VERIFIED CONTEXT JSON:\n"
                f"{json.dumps(context, ensure_ascii=False)}\n\n"
                f"OWNER QUESTION:\n"
                f"{payload.message}"
            )
        )

        answer = response.text

        if not answer:
            logger.error(
                "Gemini returned an empty response."
            )

            raise HTTPException(
                502,
                "Gemini returned an empty response. Please try again."
            )

        logger.info("Gemini request completed successfully.")

        return {"reply": answer}

    except HTTPException:
        raise

    except Exception as e:

        # IMPORTANT:
        # This records the actual error and traceback in Render logs.
        # It does not expose your API key to the website visitor.

        logger.exception(
            "GEMINI CHAT FAILED. Error type: %s",
            type(e).__name__
        )

        raise HTTPException(
            502,
            "Gemini request failed. Check Render application logs for the actual error."
        )
