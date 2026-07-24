"""
CobraTrade API - Monetization Layer
Multi-user subscription system with tier-based access to trading signals.
"""
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum
from dataclasses import dataclass, field, asdict
import json
import hashlib
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import jwt

# ============================================================
# CONFIG
# ============================================================
JWT_SECRET = secrets.token_hex(32)
JWT_ALGORITHM = "HS256"
DB_PATH = Path(__file__).parent / "users.json"

app = FastAPI(
    title="CobraTrade API",
    description="Trading Bot as a Service - API for subscribers",
    version="1.0.0",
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
class PlanTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    PREMIUM = "premium"

PLAN_LIMITS = {
    PlanTier.FREE: {
        "max_pairs": 2,
        "max_open_trades": 1,
        "signals_per_day": 5,
        "timeframe": "1h",
        "backtest": False,
        "webhooks": False,
        "telegram": False,
        "custom_strategy": False,
        "priority": 0,
        "monthly_price_usd": 0,
    },
    PlanTier.PRO: {
        "max_pairs": 10,
        "max_open_trades": 5,
        "signals_per_day": 50,
        "timeframe": "5m",
        "backtest": True,
        "webhooks": True,
        "telegram": True,
        "custom_strategy": False,
        "priority": 1,
        "monthly_price_usd": 29,
    },
    PlanTier.PREMIUM: {
        "max_pairs": 30,
        "max_open_trades": 20,
        "signals_per_day": -1,  # unlimited
        "timeframe": "1m",
        "backtest": True,
        "webhooks": True,
        "telegram": True,
        "custom_strategy": True,
        "priority": 2,
        "monthly_price_usd": 99,
    },
}


class UserRegister(BaseModel):
    email: str
    password: str
    plan: PlanTier = PlanTier.FREE


class UserLogin(BaseModel):
    email: str
    password: str


class Signal(BaseModel):
    pair: str
    action: str  # "buy" or "sell"
    price: float
    timestamp: str
    strategy: str
    confidence: float = 0.0


class WebhookConfig(BaseModel):
    url: str
    secret: Optional[str] = None


class UserUpdate(BaseModel):
    plan: Optional[PlanTier] = None
    webhook_url: Optional[str] = None
    telegram_chat_id: Optional[str] = None


# ============================================================
# DATABASE (JSON file - production: use PostgreSQL)
# ============================================================
@dataclass
class User:
    id: str
    email: str
    password_hash: str
    plan: str
    created_at: str
    expires_at: Optional[str] = None
    webhook_url: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    signals_today: int = 0
    signals_reset_date: str = ""
    api_key: str = ""
    is_active: bool = True


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text())
    return {"users": {}, "signals_history": []}


def save_db(db: dict):
    DB_PATH.write_text(json.dumps(db, indent=2))


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def create_user(user_data: UserRegister) -> dict:
    db = load_db()
    if user_data.email in db["users"]:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_id = secrets.token_hex(16)
    api_key = f"ct_live_{secrets.token_hex(24)}"
    now = datetime.utcnow().isoformat()

    user = {
        "id": user_id,
        "email": user_data.email,
        "password_hash": hash_password(user_data.password),
        "plan": user_data.plan.value,
        "created_at": now,
        "expires_at": (datetime.utcnow() + timedelta(days=30)).isoformat(),
        "signals_today": 0,
        "signals_reset_date": datetime.utcnow().strftime("%Y-%m-%d"),
        "api_key": api_key,
        "is_active": True,
    }
    db["users"][user_data.email] = user
    save_db(db)
    return {"user_id": user_id, "api_key": api_key, "plan": user_data.plan}


# ============================================================
# AUTH
# ============================================================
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
        db = load_db()
        user = db["users"].get(payload["email"])
        if not user or not user["is_active"]:
            raise HTTPException(status_code=401, detail="User not found or inactive")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def verify_api_key(x_api_key: str = Header(...)) -> dict:
    db = load_db()
    for user in db["users"].values():
        if user["api_key"] == x_api_key and user["is_active"]:
            return user
    raise HTTPException(status_code=401, detail="Invalid API key")


# ============================================================
# ROUTES - AUTH
# ============================================================
@app.post("/api/v1/auth/register")
def register(user_data: UserRegister):
    result = create_user(user_data)
    token = generate_token(user_data.email)
    return {"access_token": token, **result}


@app.post("/api/v1/auth/login")
def login(credentials: UserLogin):
    db = load_db()
    user = db["users"].get(credentials.email)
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
    plan_limits = PLAN_LIMITS[PlanTier(user["plan"])]
    return {
        "id": user["id"],
        "email": user["email"],
        "plan": user["plan"],
        "limits": plan_limits,
        "api_key": user["api_key"],
        "created_at": user["created_at"],
        "expires_at": user.get("expires_at"),
    }


@app.put("/api/v1/user/update")
def update_user(update: UserUpdate, user: dict = Depends(verify_token)):
    db = load_db()
    if update.plan:
        db["users"][user["email"]]["plan"] = update.plan.value
        db["users"][user["email"]]["expires_at"] = (
            datetime.utcnow() + timedelta(days=30)
        ).isoformat()
    if update.webhook_url:
        db["users"][user["email"]]["webhook_url"] = update.webhook_url
    if update.telegram_chat_id:
        db["users"][user["email"]]["telegram_chat_id"] = update.telegram_chat_id
    save_db(db)
    return {"status": "updated"}


@app.post("/api/v1/user/upgrade")
def upgrade_plan(target_plan: PlanTier, user: dict = Depends(verify_token)):
    current = PlanTier(user["plan"])
    if target_plan.value == PlanTier.FREE:
        raise HTTPException(status_code=400, detail="Cannot downgrade to free")
    prices = {PlanTier.PRO: 29, PlanTier.PREMIUM: 99}
    # In production: integrate Stripe/PayPal here
    db = load_db()
    db["users"][user["email"]]["plan"] = target_plan.value
    db["users"][user["email"]]["expires_at"] = (
        datetime.utcnow() + timedelta(days=30)
    ).isoformat()
    save_db(db)
    return {
        "status": "upgraded",
        "plan": target_plan.value,
        "price_usd": prices[target_plan],
        "payment_url": f"https://cobratrade.io/pay?plan={target_plan.value}",
    }


# ============================================================
# ROUTES - SIGNALS
# ============================================================
@app.get("/api/v1/signals")
def get_signals(user: dict = Depends(verify_token)):
    db = load_db()
    user_email = user["email"]
    # Check daily limit
    today = datetime.utcnow().strftime("%Y-%m-%d")
    if db["users"][user_email].get("signals_reset_date") != today:
        db["users"][user_email]["signals_today"] = 0
        db["users"][user_email]["signals_reset_date"] = today
        save_db(db)

    plan = PlanTier(user["plan"])
    limits = PLAN_LIMITS[plan]

    if limits["signals_per_day"] > 0 and db["users"][user_email]["signals_today"] >= limits["signals_per_day"]:
        raise HTTPException(
            status_code=429,
            detail=f"Daily signal limit reached for {plan.value} plan. Upgrade for more."
        )

    # Get recent signals (from strategy output)
    signals = db.get("signals_history", [])[-20:]  # last 20 signals
    db["users"][user_email]["signals_today"] += 1
    save_db(db)

    return {
        "signals": signals,
        "remaining_today": max(0, limits["signals_per_day"] - db["users"][user_email]["signals_today"]),
        "plan": plan.value,
    }


@app.post("/api/v1/signals/webhook")
def signal_webhook(signal: Signal, user: dict = Depends(verify_token)):
    """Push a signal to user's webhook"""
    plan = PlanTier(user["plan"])
    if not PLAN_LIMITS[plan]["webhooks"]:
        raise HTTPException(status_code=403, detail="Webhooks require Pro plan or higher")
    # In production: POST signal to user's webhook_url
    return {"status": "sent", "signal": signal.dict()}


# ============================================================
# ROUTES - STRATEGIES
# ============================================================
@app.get("/api/v1/strategies")
def list_strategies(user: dict = Depends(verify_token)):
    plan = PlanTier(user["plan"])
    strategies = ["CobraStrategy"]  # available to all
    if PLAN_LIMITS[plan]["custom_strategy"]:
        strategies.append("CustomStrategy (upload your own)")
    return {"strategies": strategies, "plan": plan.value}


# ============================================================
# ROUTES - PUBLIC (landing page info)
# ============================================================
@app.get("/api/v1/plans")
def list_plans():
    return {
        "plans": {
            tier.value: {
                "name": tier.value.title(),
                "price_usd": info["monthly_price_usd"],
                "features": {
                    "max_pairs": info["max_pairs"],
                    "max_open_trades": info["max_open_trades"],
                    "signals_per_day": info["signals_per_day"],
                    "timeframe": info["timeframe"],
                    "backtest": info["backtest"],
                    "webhooks": info["webhooks"],
                    "telegram": info["telegram"],
                    "custom_strategy": info["custom_strategy"],
                },
            }
            for tier, info in PLAN_LIMITS.items()
        }
    }


@app.get("/")
def root():
    return {
        "name": "CobraTrade API",
        "version": "1.0.0",
        "docs": "/docs",
        "plans": "/api/v1/plans",
        "payment": "Crypto (USDC/USDT/ETH via MetaMask on Polygon)",
    }


# ============================================================
# ROUTES - CRYPTO PAYMENTS (MetaMask)
# ============================================================
from .crypto_payments import create_payment, verify_payment_tx, PaymentRequest, PaymentVerify

@app.post("/api/v1/pay/create")
def create_crypto_payment(payment: PaymentRequest):
    """Crée une demande de paiement crypto. L'utilisateur paie via MetaMask."""
    result = create_payment(payment)
    return result


@app.post("/api/v1/pay/verify")
def verify_crypto_payment(verification: PaymentVerify):
    """Vérifie une transaction on-chain et active l'abonnement."""
    result = verify_payment_tx(
        tx_hash=verification.tx_hash,
        wallet=verification.wallet_address,
        plan=verification.plan,
    )
    if result["status"] == "verified":
        # Activer l'abonnement dans la DB
        db = load_db()
        email = verification.wallet_address  # utilise le wallet comme ID
        expires = result["expires_at"]

        # Chercher ou créer l'utilisateur
        found = False
        for uemail, user_data in db["users"].items():
            if user_data.get("id") == verification.wallet_address:
                user_data["plan"] = result["plan"]
                user_data["expires_at"] = expires
                user_data["is_active"] = True
                found = True
                break

        if not found:
            user_id = verification.wallet_address
            api_key = f"ct_live_{secrets.token_hex(24)}"
            db["users"][user_id] = {
                "id": user_id,
                "email": f"{user_id[:10]}@cobratrade.wallet",
                "password_hash": "",
                "plan": result["plan"],
                "created_at": datetime.utcnow().isoformat(),
                "expires_at": expires,
                "signals_today": 0,
                "signals_reset_date": "",
                "api_key": api_key,
                "is_active": True,
                "wallet_address": verification.wallet_address,
            }

        save_db(db)
        return result
    return result


@app.get("/api/v1/pay/status/{payment_id}")
def payment_status(payment_id: str):
    """Vérifie le statut d'un paiement en attente."""
    from .crypto_payments import get_payment_status
    return get_payment_status(payment_id)
