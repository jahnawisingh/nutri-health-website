import os, json, secrets, sqlite3, datetime, hmac, hashlib, base64, logging
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("nutri-health")
BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE / "restaurant.db")))
MENU = json.loads((BASE / "menu.json").read_text(encoding="utf-8"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
app = FastAPI(title="Nutri × Health")


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS daily_inputs(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
        business_date TEXT NOT NULL, product_name TEXT NOT NULL,
        orders INTEGER NOT NULL DEFAULT 0, stock_on_hand REAL, notes TEXT DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS stock(
        ingredient TEXT PRIMARY KEY, quantity REAL NOT NULL, unit TEXT NOT NULL, updated_at TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS recipes(
        id INTEGER PRIMARY KEY AUTOINCREMENT, product_name TEXT NOT NULL,
        ingredient TEXT NOT NULL, quantity REAL NOT NULL, unit TEXT NOT NULL,
        verified INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
        UNIQUE(product_name, ingredient))""")
    c.commit()
    return c


class LoginIn(BaseModel): password: str
class ChatIn(BaseModel): message: str = Field(min_length=1, max_length=1200)
class DailyInput(BaseModel):
    business_date: str
    product_name: str
    orders: int = Field(ge=0, le=10000)
    stock_on_hand: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=500)
class StockInput(BaseModel):
    ingredient: str = Field(min_length=1, max_length=100)
    quantity: float = Field(ge=0)
    unit: str = Field(min_length=1, max_length=30)
class RecipeInput(BaseModel):
    product_name: str
    ingredient: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0)
    unit: str = Field(min_length=1, max_length=30)
    verified: bool = False


def make_session():
    secret = os.getenv("SESSION_SECRET", ADMIN_PASSWORD)
    if not secret: raise HTTPException(503, "Owner dashboard is not configured.")
    issued = str(int(datetime.datetime.now(datetime.timezone.utc).timestamp()))
    nonce = secrets.token_urlsafe(12); payload = f"{issued}.{nonce}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}.{sig}".encode()).decode().rstrip("=")


def require_admin(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in to the owner dashboard.")
    try:
        token = authorization.split(" ", 1)[1]
        decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode()
        issued, nonce, sig = decoded.split(".", 2); payload = f"{issued}.{nonce}"
        secret = os.getenv("SESSION_SECRET", ADMIN_PASSWORD)
        expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        age = int(datetime.datetime.now(datetime.timezone.utc).timestamp()) - int(issued)
        if not secret or not hmac.compare_digest(sig, expected) or age < 0 or age > 12 * 60 * 60: raise ValueError()
    except Exception:
        raise HTTPException(401, "Your session has expired. Please sign in again.")


@app.get("/")
def home(): return FileResponse(BASE / "index.html")
@app.get("/styles.css")
def styles(): return FileResponse(BASE / "styles.css", media_type="text/css")
@app.get("/app.js")
def javascript(): return FileResponse(BASE / "app.js", media_type="application/javascript")
ALLOWED_IMAGES = {"brand-opening-poster.jpg", "brand-promo.jpg", "broccoli-paneer-salad.jpg", "sandwich.jpg", "storefront.jpg"}
@app.get("/images/{filename}")
def image_file(filename: str):
    if filename not in ALLOWED_IMAGES: raise HTTPException(404, "Image not found")
    return FileResponse(BASE / filename)
@app.get("/api/health")
def health(): return {"status":"ok", "gemini_configured":bool(GEMINI_API_KEY), "menu_items":len(MENU)}
@app.get("/api/menu")
def menu(): return MENU

@app.post("/api/admin/login")
def login(payload: LoginIn):
    if not ADMIN_PASSWORD: raise HTTPException(503, "Set ADMIN_PASSWORD on the server.")
    if not secrets.compare_digest(payload.password, ADMIN_PASSWORD): raise HTTPException(401, "Incorrect password.")
    return {"token":make_session()}

@app.post("/api/admin/daily-input")
def add_daily_input(payload: DailyInput, authorization: Optional[str]=Header(default=None)):
    require_admin(authorization)
    if payload.product_name not in {p["name"] for p in MENU}: raise HTTPException(400, "Choose a product from the menu.")
    try: datetime.date.fromisoformat(payload.business_date)
    except ValueError: raise HTTPException(400, "Enter a valid business date.")
    c=db(); c.execute("INSERT INTO daily_inputs(created_at,business_date,product_name,orders,stock_on_hand,notes) VALUES(?,?,?,?,?,?)", (datetime.datetime.now().isoformat(),payload.business_date,payload.product_name,payload.orders,payload.stock_on_hand,payload.notes)); c.commit(); c.close()
    return {"saved":True}

@app.post("/api/admin/stock")
def update_stock(payload: StockInput, authorization: Optional[str]=Header(default=None)):
    require_admin(authorization)
    c=db(); c.execute("INSERT INTO stock(ingredient,quantity,unit,updated_at) VALUES(?,?,?,?) ON CONFLICT(ingredient) DO UPDATE SET quantity=excluded.quantity,unit=excluded.unit,updated_at=excluded.updated_at", (payload.ingredient.strip(),payload.quantity,payload.unit.strip(),datetime.datetime.now().isoformat())); c.commit(); c.close()
    return {"saved":True}

@app.post("/api/admin/recipe")
def save_recipe(payload: RecipeInput, authorization: Optional[str]=Header(default=None)):
    require_admin(authorization)
    if payload.product_name not in {p["name"] for p in MENU}: raise HTTPException(400, "Choose a product from the menu.")
    c=db(); c.execute("INSERT INTO recipes(product_name,ingredient,quantity,unit,verified,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(product_name,ingredient) DO UPDATE SET quantity=excluded.quantity,unit=excluded.unit,verified=excluded.verified,updated_at=excluded.updated_at", (payload.product_name,payload.ingredient.strip(),payload.quantity,payload.unit.strip(),int(payload.verified),datetime.datetime.now().isoformat())); c.commit(); c.close()
    return {"saved":True}

@app.get("/api/admin/summary")
def summary(authorization: Optional[str]=Header(default=None)):
    require_admin(authorization); c=db()
    sales=c.execute("SELECT business_date,product_name,SUM(orders) orders,MAX(stock_on_hand) stock_on_hand FROM daily_inputs GROUP BY business_date,product_name ORDER BY business_date DESC LIMIT 300").fetchall()
    stocks=c.execute("SELECT ingredient,quantity,unit,updated_at FROM stock ORDER BY ingredient").fetchall()
    recipes=c.execute("SELECT product_name,ingredient,quantity,unit,verified,updated_at FROM recipes ORDER BY product_name,ingredient").fetchall(); c.close()
    return {"daily_inputs":[dict(x) for x in sales],"stock":[dict(x) for x in stocks],"recipes":[dict(x) for x in recipes]}

@app.get("/api/admin/forecast")
def forecast(authorization: Optional[str]=Header(default=None)):
    """Transparent baseline: average daily units over last 14 calendar days with records; not ML."""
    require_admin(authorization); c=db()
    rows=c.execute("SELECT business_date,product_name,SUM(orders) units FROM daily_inputs WHERE business_date >= date('now','-14 day') GROUP BY business_date,product_name ORDER BY business_date").fetchall()
    stock_rows=c.execute("SELECT ingredient,quantity,unit FROM stock").fetchall()
    recipe_rows=c.execute("SELECT product_name,ingredient,quantity,unit,verified FROM recipes").fetchall(); c.close()
    distinct_days=sorted({r["business_date"] for r in rows})
    if len(distinct_days)<3:
        return {"ready":False,"message":"At least 3 distinct dates of owner-entered POS sales are needed before a basic demand estimate is shown.","dates_with_sales":len(distinct_days),"products":[],"purchase_plan":[]}
    # Use observed calendar days only; label baseline as estimate and show sample coverage.
    totals={}
    for r in rows: totals[r["product_name"]]=totals.get(r["product_name"],0)+int(r["units"])
    products=[{"product":name,"average_daily_units":round(total/len(distinct_days),2),"estimated_7_day_units":round(total/len(distinct_days)*7,1)} for name,total in sorted(totals.items())]
    # Purchase plan only for recipes explicitly marked verified and matching inventory units.
    stock={r["ingredient"].casefold():r for r in stock_rows}
    ingredient_need={}; blockers=[]
    for r in recipe_rows:
        if not r["verified"]: continue
        p=next((x for x in products if x["product"]==r["product_name"]),None)
        if not p: continue
        key=r["ingredient"].casefold(); entry=ingredient_need.setdefault(key,{"ingredient":r["ingredient"],"unit":r["unit"],"estimated_need":0,"unit_match":True})
        if entry["unit"] != r["unit"]: entry["unit_match"]=False
        entry["estimated_need"] += p["estimated_7_day_units"]*r["quantity"]
    purchase=[]
    for key,v in ingredient_need.items():
        s=stock.get(key)
        if not v["unit_match"]: blockers.append(f"Inconsistent recipe units for {v['ingredient']}"); continue
        if not s: blockers.append(f"No current stock count for {v['ingredient']}"); continue
        if s["unit"] != v["unit"]: blockers.append(f"Unit mismatch for {v['ingredient']}: recipe uses {v['unit']}, stock uses {s['unit']}"); continue
        purchase.append({"ingredient":v["ingredient"],"unit":v["unit"],"estimated_7_day_need":round(v["estimated_need"],2),"current_stock":s["quantity"],"estimated_purchase_quantity":round(max(0,v["estimated_need"]-s["quantity"]),2)})
    return {"ready":True,"method":"Simple average of owner-entered POS units per recorded sales date; not machine learning.","dates_with_sales":len(distinct_days),"date_range":{"from":distinct_days[0],"to":distinct_days[-1]},"products":products,"purchase_plan":purchase,"blockers":blockers,"warning":"Estimates only. Verify sales completeness, recipes, units and physical stock before purchasing. No live POS integration is connected."}

@app.post("/api/admin/chat")
async def admin_chat(payload: ChatIn, authorization: Optional[str]=Header(default=None)):
    require_admin(authorization)
    if not GEMINI_API_KEY: raise HTTPException(503, "Gemini is not configured. Add GEMINI_API_KEY.")
    c=db(); sales=c.execute("SELECT business_date,product_name,SUM(orders) orders,MAX(stock_on_hand) stock_on_hand FROM daily_inputs GROUP BY business_date,product_name ORDER BY business_date DESC LIMIT 300").fetchall(); stocks=c.execute("SELECT ingredient,quantity,unit FROM stock").fetchall(); recipes=c.execute("SELECT product_name,ingredient,quantity,unit,verified FROM recipes").fetchall(); c.close()
    context={"restaurant":"Nutri × Health Cafe, Mira Road East, Thane, Maharashtra","menu":MENU,"owner_entered_sales":[dict(x) for x in sales],"current_stock_records":[dict(x) for x in stocks],"recipe_records":[dict(x) for x in recipes],"data_limitations":"POS is not integrated. Only owner-entered records are actual. Demonstration/simulated workbook values are not actual sales."}
    system="""You are the private operations assistant for Nutri × Health Cafe. Use only the supplied context. Never invent sales, stock, recipes, quantities, supplier lead times, profits or forecasts. Treat recipe records as usable only when verified=true. Treat owner-entered records as the only actual operating records. Do not claim live POS access. If data is missing, say so and list required inputs. For arithmetic, show inputs and calculation. Do not give purchase quantities unless verified recipe/BOM and current stock with matching units are present. Keep concise and practical in Indian English."""
    try:
        from google import genai
        client=genai.Client(api_key=GEMINI_API_KEY)
        response=client.models.generate_content(model=GEMINI_MODEL,contents=f"{system}\n\nCONTEXT JSON:\n{json.dumps(context,ensure_ascii=False)}\n\nQUESTION:\n{payload.message}")
        return {"reply":response.text or "I couldn't produce a grounded answer. Please try again."}
    except Exception as e:
        log.exception("Gemini request failed")
        raise HTTPException(502, "Gemini is temporarily unavailable or rejected the request. Please retry shortly.")
