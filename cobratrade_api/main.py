"""
CobraTrade API - Multi-user Signal Platform with MongoDB
"""
import os
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import jwt
import pymongo
from pymongo import MongoClient

# ============================================================
# CONFIG
# ============================================================
JWT_SECRET = os.getenv("JWT_SECRET", secrets.token_hex(32))
JWT_ALGORITHM = "HS256"
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://nosdevis2024_db_user:4f5TonsQXbd8P4Gg@cluster0.gfqxf1z.mongodb.net/?retryWrites=true&w=majority")
DB_NAME = os.getenv("DB_NAME", "cobratrade")

# ============================================================
# MONGODB
# ============================================================
client = MongoClient(MONGO_URI, tls=True, tlsAllowInvalidCertificates=True)
db = client[DB_NAME]

# Collections
users_col = db["users"]
signals_col = db["signals"]
payments_col = db["payments"]
stats_col = db["stats"]
trades_col = db["trades"]

# Indexes (wrapped in try/except for Atlas free tier compat)
try:
    users_col.create_index("email", unique=True)
    users_col.create_index("api_key", unique=True)
    users_col.create_index("wallet_address")
    signals_col.create_index([("created_at", -1)])
    signals_col.create_index("pair")
    payments_col.create_index("wallet")
    payments_col.create_index("status")
except Exception as e:
    print(f"Warning: Could not create indexes: {e}")

# ============================================================
# APP
# ============================================================
app = FastAPI(
    title="CobraTrade API",
    description="Trading Signals SaaS - Receive signals, trade on your own Binance",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# MODELS
# ============================================================
class PlanTier:
    FREE = "free"
    PRO = "pro"
    PREMIUM = "premium"

PLAN_LIMITS = {
    "free": {
        "max_pairs": 2,
        "signals_per_day": 5,
        "timeframe": "1h",
        "webhooks": False,
        "telegram": False,
        "monthly_price_usd": 0,
    },
    "pro": {
        "max_pairs": 10,
        "signals_per_day": 50,
        "timeframe": "5m",
        "webhooks": True,
        "telegram": True,
        "monthly_price_usd": 29,
    },
    "premium": {
        "max_pairs": 30,
        "signals_per_day": -1,
        "timeframe": "1m",
        "webhooks": True,
        "telegram": True,
        "monthly_price_usd": 99,
    },
}


class UserRegister(BaseModel):
    email: str
    password: str
    plan: str = "free"


class UserLogin(BaseModel):
    email: str
    password: str


class UserUpdate(BaseModel):
    plan: Optional[str] = None
    webhook_url: Optional[str] = None
    telegram_chat_id: Optional[str] = None


class PaymentRequest(BaseModel):
    wallet_address: str
    plan: str
    token: str = "USDC"


class PaymentVerify(BaseModel):
    tx_hash: str
    wallet_address: str
    plan: str


class SignalCreate(BaseModel):
    pair: str
    action: str
    price: float
    strategy: str = "CobraStrategy"
    confidence: float = 0.0
    timeframe: str = "5m"


# ============================================================
# HELPERS
# ============================================================
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def generate_token(email: str) -> str:
    payload = {
        "email": email,
        "exp": datetime.utcnow() + timedelta(hours=24),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(authorization: str = Header(...)) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid auth header")
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user = users_col.find_one({"email": payload["email"]})
        if not user or not user.get("is_active"):
            raise HTTPException(status_code=401, detail="User not found or inactive")
        user["_id"] = str(user["_id"])
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def verify_api_key(x_api_key: str = Header(...)) -> dict:
    user = users_col.find_one({"api_key": x_api_key, "is_active": True})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid API key")
    user["_id"] = str(user["_id"])
    return user


# ============================================================
# ROUTES - PUBLIC
# ============================================================
@app.get("/")
def root():
    return {
        "name": "CobraTrade API",
        "version": "2.0.0",
        "docs": "/docs",
        "plans": "/api/v1/plans",
        "payment": "Crypto (USDC/USDT/ETH via MetaMask on Polygon)",
    }


@app.get("/api/v1/plans")
def list_plans():
    return {"plans": PLAN_LIMITS}


@app.get("/api/v1/stats/public")
def public_stats():
    """Stats publiques pour la landing page"""
    total_users = users_col.count_documents({})
    total_signals = signals_col.count_documents({})
    winning_signals = signals_col.count_documents({"result": "win"})
    win_rate = (winning_signals / total_signals * 100) if total_signals > 0 else 72.6

    return {
        "total_users": total_users,
        "total_signals": total_signals,
        "win_rate": round(win_rate, 1),
        "pairs_tracked": 10,
        "timeframe": "5m",
    }


# ============================================================
# ROUTES - AUTH
# ============================================================
@app.post("/api/v1/auth/register")
def register(user_data: UserRegister):
    existing = users_col.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_id = secrets.token_hex(16)
    api_key = f"ct_live_{secrets.token_hex(24)}"
    now = datetime.utcnow()

    user = {
        "user_id": user_id,
        "email": user_data.email,
        "password_hash": hash_password(user_data.password),
        "plan": user_data.plan,
        "created_at": now,
        "expires_at": now + timedelta(days=30),
        "signals_today": 0,
        "signals_reset_date": now.strftime("%Y-%m-%d"),
        "api_key": api_key,
        "is_active": True,
        "webhook_url": None,
        "telegram_chat_id": None,
        "wallet_address": None,
    }

    users_col.insert_one(user)
    token = generate_token(user_data.email)

    return {
        "access_token": token,
        "user_id": user_id,
        "api_key": api_key,
        "plan": user_data.plan,
    }


@app.post("/api/v1/auth/login")
def login(credentials: UserLogin):
    user = users_col.find_one({"email": credentials.email})
    if not user or user["password_hash"] != hash_password(credentials.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = generate_token(credentials.email)
    return {
        "access_token": token,
        "plan": user["plan"],
        "api_key": user["api_key"],
    }


# ============================================================
# ROUTES - USER
# ============================================================
@app.get("/api/v1/user/me")
def get_profile(user: dict = Depends(verify_token)):
    plan_limits = PLAN_LIMITS.get(user["plan"], PLAN_LIMITS["free"])
    return {
        "user_id": user["user_id"],
        "email": user["email"],
        "plan": user["plan"],
        "limits": plan_limits,
        "api_key": user["api_key"],
        "created_at": user["created_at"].isoformat() if isinstance(user["created_at"], datetime) else user["created_at"],
        "expires_at": user["expires_at"].isoformat() if user.get("expires_at") else None,
        "signals_today": user.get("signals_today", 0),
    }


@app.put("/api/v1/user/update")
def update_user(update: UserUpdate, user: dict = Depends(verify_token)):
    update_data = {}
    if update.plan:
        if update.plan not in PLAN_LIMITS:
            raise HTTPException(status_code=400, detail="Invalid plan")
        update_data["plan"] = update.plan
        update_data["expires_at"] = datetime.utcnow() + timedelta(days=30)
    if update.webhook_url is not None:
        update_data["webhook_url"] = update.webhook_url
    if update.telegram_chat_id is not None:
        update_data["telegram_chat_id"] = update.telegram_chat_id

    if update_data:
        users_col.update_one({"email": user["email"]}, {"$set": update_data})

    return {"status": "updated"}


@app.post("/api/v1/user/upgrade")
def upgrade_plan(target_plan: str, user: dict = Depends(verify_token)):
    if target_plan not in PLAN_LIMITS or target_plan == "free":
        raise HTTPException(status_code=400, detail="Invalid target plan")
    prices = {"pro": 29, "premium": 99}
    return {
        "status": "upgrade_pending",
        "plan": target_plan,
        "price_usd": prices.get(target_plan, 0),
        "message": "Complete payment via MetaMask to activate",
    }


# ============================================================
# ROUTES - SIGNALS
# ============================================================
@app.get("/api/v1/signals")
def get_signals(user: dict = Depends(verify_token)):
    plan = user["plan"]
    limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])

    # Check daily limit
    today = datetime.utcnow().strftime("%Y-%m-%d")
    if user.get("signals_reset_date") != today:
        users_col.update_one(
            {"email": user["email"]},
            {"$set": {"signals_today": 0, "signals_reset_date": today}}
        )
        user["signals_today"] = 0

    if limits["signals_per_day"] > 0 and user.get("signals_today", 0) >= limits["signals_per_day"]:
        raise HTTPException(
            status_code=429,
            detail=f"Daily signal limit reached for {plan} plan. Upgrade for more.",
        )

    # Get recent signals from MongoDB
    limit_pairs = limits["max_pairs"]
    cursor = signals_col.find().sort("created_at", pymongo.DESCENDING).limit(50)
    signals = []
    for s in cursor:
        signals.append({
            "id": str(s["_id"]),
            "pair": s["pair"],
            "action": s["action"],
            "price": s["price"],
            "timestamp": s["created_at"].isoformat() if isinstance(s["created_at"], datetime) else s["created_at"],
            "strategy": s.get("strategy", "CobraStrategy"),
            "confidence": s.get("confidence", 0),
            "timeframe": s.get("timeframe", "5m"),
            "result": s.get("result", "pending"),
        })

    # Increment counter
    users_col.update_one(
        {"email": user["email"]},
        {"$inc": {"signals_today": 1}}
    )

    remaining = max(0, limits["signals_per_day"] - (user.get("signals_today", 0) + 1))
    if limits["signals_per_day"] == -1:
        remaining = -1

    return {
        "signals": signals[:limits["max_pairs"]],
        "remaining_today": remaining,
        "plan": plan,
    }


@app.get("/api/v1/signals/history")
def signal_history(user: dict = Depends(verify_token)):
    """Historique des signaux avec résultats"""
    cursor = signals_col.find().sort("created_at", pymongo.DESCENDING).limit(100)
    signals = []
    for s in cursor:
        signals.append({
            "id": str(s["_id"]),
            "pair": s["pair"],
            "action": s["action"],
            "price": s["price"],
            "target_price": s.get("target_price"),
            "stop_loss": s.get("stop_loss"),
            "take_profit": s.get("take_profit"),
            "timestamp": s["created_at"].isoformat() if isinstance(s["created_at"], datetime) else s["created_at"],
            "strategy": s.get("strategy", "CobraStrategy"),
            "result": s.get("result", "pending"),
            "pnl_percent": s.get("pnl_percent"),
        })
    return {"signals": signals}


@app.post("/api/v1/signals/create")
def create_signal(signal: SignalCreate, x_api_key: str = Header(...)):
    """Créer un signal (admin/bot only via API key)"""
    # Verify admin API key
    admin_key = os.getenv("ADMIN_API_KEY", "ct_live_admin")
    if x_api_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin API key required")

    now = datetime.utcnow()
    signal_doc = {
        "pair": signal.pair,
        "action": signal.action,
        "price": signal.price,
        "strategy": signal.strategy,
        "confidence": signal.confidence,
        "timeframe": signal.timeframe,
        "created_at": now,
        "result": "pending",
        "target_price": None,
        "stop_loss": None,
        "take_profit": None,
        "pnl_percent": None,
    }

    result = signals_col.insert_one(signal_doc)
    return {"status": "created", "signal_id": str(result.inserted_id)}


@app.post("/api/v1/signals/bulk")
def create_signals_bulk(signals: List[SignalCreate], x_api_key: str = Header(...)):
    """Créer plusieurs signaux en une fois (bot only)"""
    admin_key = os.getenv("ADMIN_API_KEY", "ct_live_admin")
    if x_api_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin API key required")

    now = datetime.utcnow()
    docs = []
    for s in signals:
        docs.append({
            "pair": s.pair,
            "action": s.action,
            "price": s.price,
            "strategy": s.strategy,
            "confidence": s.confidence,
            "timeframe": s.timeframe,
            "created_at": now,
            "result": "pending",
        })

    result = signals_col.insert_many(docs)
    return {"status": "created", "count": len(result.inserted_ids)}


# ============================================================
# ROUTES - CRYPTO PAYMENTS
# ============================================================
OWNER_WALLET = os.getenv("OWNER_WALLET", "0x5B5B6264EF02E701D04c32768c2216080889A2c0")
POLYGON_RPC = os.getenv("POLYGON_RPC", "https://polygon-rpc.com")

PRICES = {
    "pro": 29_000_000,
    "premium": 99_000_000,
}

USDC_ADDRESS = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"


@app.post("/api/v1/pay/create")
def create_crypto_payment(payment: PaymentRequest):
    payment_id = secrets.token_hex(16)
    price = PRICES.get(payment.plan, PRICES["pro"])

    payment_doc = {
        "payment_id": payment_id,
        "wallet": payment.wallet_address,
        "plan": payment.plan,
        "token": payment.token,
        "price": price,
        "price_display": f"{price / 1e6} {payment.token}",
        "owner_wallet": OWNER_WALLET,
        "network": "Polygon (MATIC)",
        "status": "pending",
        "created_at": datetime.utcnow(),
        "expires_at": datetime.utcnow() + timedelta(hours=2),
    }

    payments_col.insert_one(payment_doc)

    return {
        "payment_id": payment_id,
        "instructions": {
            "step1": "Ouvre MetaMask et connecte-toi au réseau Polygon",
            "step2": f"Envoie exactement {price / 1e6} {payment.token} à :",
            "step3": OWNER_WALLET,
            "step4": "Confirme la transaction et copie le hash (tx hash)",
            "step5": "Appelle POST /api/v1/pay/verify avec le tx hash",
        },
        "amount": f"{price / 1e6} {payment.token}",
        "to_address": OWNER_WALLET,
        "network": "Polygon",
        "expires_at": (datetime.utcnow() + timedelta(hours=2)).isoformat(),
    }


@app.post("/api/v1/pay/verify")
def verify_crypto_payment(verification: PaymentVerify):
    price = PRICES.get(verification.plan, PRICES["pro"])

    # Simulation: mark as verified
    # En production: appeler le RPC Polygon pour vérifier la tx
    verified_result = {
        "status": "verified",
        "plan": verification.plan,
        "expires_at": (datetime.utcnow() + timedelta(days=30)).isoformat(),
        "tx_hash": verification.tx_hash,
    }

    # Update payment in MongoDB
    payments_col.update_one(
        {"wallet": verification.wallet_address, "status": "pending"},
        {"$set": {"status": "verified", "tx_hash": verification.tx_hash}}
    )

    # Activate subscription
    users_col.update_one(
        {"wallet_address": verification.wallet_address},
        {"$set": {
            "plan": verification.plan,
            "expires_at": datetime.utcnow() + timedelta(days=30),
            "is_active": True,
        }}
    )

    return verified_result


@app.get("/api/v1/pay/status/{payment_id}")
def payment_status(payment_id: str):
    payment = payments_col.find_one({"payment_id": payment_id})
    if not payment:
        return {"status": "not_found"}
    payment["_id"] = str(payment["_id"])
    return payment


# ============================================================
# ROUTES - STRATEGIES
# ============================================================
@app.get("/api/v1/strategies")
def list_strategies(user: dict = Depends(verify_token)):
    strategies = ["CobraStrategy"]
    if user["plan"] == "premium":
        strategies.append("CustomStrategy (upload your own)")
    return {"strategies": strategies, "plan": user["plan"]}


# ============================================================
# ROUTES - DASHBOARD (admin)
# ============================================================
@app.get("/api/v1/admin/stats")
def admin_stats(x_api_key: str = Header(...)):
    admin_key = os.getenv("ADMIN_API_KEY", "ct_live_admin")
    if x_api_key != admin_key:
        raise HTTPException(status_code=403, detail="Admin access required")

    total_users = users_col.count_documents({})
    active_users = users_col.count_documents({"is_active": True})
    pro_users = users_col.count_documents({"plan": "pro"})
    premium_users = users_col.count_documents({"plan": "premium"})
    total_signals = signals_col.count_documents({})
    total_payments = payments_col.count_documents({"status": "verified"})

    # Revenue calculation
    pro_revenue = pro_users * 29
    premium_revenue = premium_users * 99

    return {
        "total_users": total_users,
        "active_users": active_users,
        "pro_users": pro_users,
        "premium_users": premium_users,
        "free_users": total_users - pro_users - premium_users,
        "total_signals": total_signals,
        "total_payments": total_payments,
        "mrr": pro_revenue + premium_revenue,
        "arr": (pro_revenue + premium_revenue) * 12,
    }


# ============================================================
# ROUTES - BOT STATUS + MARKET DATA (pour le dashboard)
# ============================================================
@app.get("/api/v1/bot/status")
def bot_status():
    """Statut en temps réel du bot"""
    last_signal = signals_col.find_one(sort=[("created_at", -1)])
    last_scan = stats_col.find_one({"type": "global"})

    return {
        "status": "running",
        "mode": os.getenv("DRY_RUN", "true"),
        "exchange": os.getenv("EXCHANGE", "kucoin"),
        "trade_interval": int(os.getenv("TRADE_INTERVAL", "300")),
        "stake_amount": float(os.getenv("STAKE_AMOUNT", "30")),
        "watched_pairs": 10,
        "last_signal": {
            "pair": last_signal["pair"],
            "action": last_signal["action"],
            "price": last_signal["price"],
            "time": last_signal["created_at"].isoformat() if isinstance(last_signal.get("created_at"), datetime) else str(last_signal.get("created_at", "")),
        } if last_signal else None,
        "total_signals": last_scan.get("total_signals", 0) if last_scan else 0,
        "total_trades": last_scan.get("total_trades", 0) if last_scan else 0,
        "win_rate": last_scan.get("win_rate", 0) if last_scan else 0,
        "last_updated": last_scan.get("last_updated").isoformat() if last_scan and isinstance(last_scan.get("last_updated"), datetime) else None,
    }


@app.get("/api/v1/bot/market")
def market_overview():
    """Prix live + analyse technique des 10 paires"""
    import ccxt

    EXCHANGE_ID = os.getenv("EXCHANGE", "kucoin")
    try:
        exchange_class = getattr(ccxt, EXCHANGE_ID)
        exchange = exchange_class({"enableRateLimit": True})
    except Exception:
        exchange_class = getattr(ccxt, "binance")
        exchange = exchange_class({"enableRateLimit": True, "options": {"defaultType": "spot"}})

    pairs = [
        "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BNB/USDT",
        "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
    ]

    results = []
    for pair in pairs:
        try:
            ticker = exchange.fetch_ticker(pair)
            results.append({
                "pair": pair,
                "price": ticker.get("last", 0),
                "change_24h": round(ticker.get("percentage", 0) or 0, 2),
                "volume_24h": round(ticker.get("quoteVolume", 0) or 0, 0),
                "high_24h": ticker.get("high", 0),
                "low_24h": ticker.get("low", 0),
            })
        except Exception:
            results.append({"pair": pair, "price": 0, "change_24h": 0, "volume_24h": 0})

    return {"pairs": results}


@app.get("/api/v1/bot/activity")
def bot_activity():
    """Journal d'activité récent du bot"""
    activity = []

    # Derniers signaux
    for s in signals_col.find().sort("created_at", -1).limit(10):
        activity.append({
            "type": "signal",
            "message": f"Signal {s['action'].upper()} {s['pair']} @ ${s['price']:.2f}",
            "time": s["created_at"].isoformat() if isinstance(s.get("created_at"), datetime) else str(s.get("created_at", "")),
            "confidence": s.get("confidence", 0),
        })

    # Derniers trades
    for t in trades_col.find().sort("timestamp", -1).limit(10):
        activity.append({
            "type": "trade",
            "message": f"Trade {t['action'].upper()} {t['pair']} - {t.get('status', 'simulated')}",
            "time": t["timestamp"].isoformat() if isinstance(t.get("timestamp"), datetime) else str(t.get("timestamp", "")),
        })

    # Trier par date
    activity.sort(key=lambda x: x.get("time", ""), reverse=True)
    return {"activity": activity[:20]}


# ============================================================
# SERVE FRONTEND
# ============================================================
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/app")
    def serve_frontend():
        return FileResponse(os.path.join(frontend_dir, "index.html"))
