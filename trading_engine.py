"""
CobraTrade Trading Engine
Analyse le marché, génère des signaux, exécute les trades (dry run ou réel).
Tourne en arrière-plan via le worker.
"""
import os
import time
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List

import ccxt
import numpy as np
import pandas as pd
import pymongo
from pymongo import MongoClient

# ============================================================
# CONFIG
# ============================================================
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://nosdevis2024_db_user:4f5TonsQXbd8P4Gg@cluster0.gfqxf1z.mongodb.net/?retryWrites=true&w=majority")
DB_NAME = os.getenv("DB_NAME", "cobratrade")
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
TRADE_INTERVAL = int(os.getenv("TRADE_INTERVAL", "300"))  # 5 minutes default
STAKE_AMOUNT = float(os.getenv("STAKE_AMOUNT", "30"))  # USDT per trade
MAX_OPEN_TRADES = int(os.getenv("MAX_OPEN_TRADES", "3"))

# Paires surveillées
WATCHED_PAIRS = [
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BNB/USDT",
    "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
]

# ============================================================
# LOGGING
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("CobraTrade")

# ============================================================
# MONGODB
# ============================================================
client = MongoClient(MONGO_URI, tls=True, tlsAllowInvalidCertificates=True)
db = client[DB_NAME]
signals_col = db["signals"]
trades_col = db["trades"]
users_col = db["users"]
stats_col = db["stats"]

# ============================================================
# EXCHANGE
# ============================================================
EXCHANGE_ID = os.getenv("EXCHANGE", "kucoin")

def get_exchange():
    """Initialise l'exchange pour les données publiques"""
    exchange_class = getattr(ccxt, EXCHANGE_ID)
    return exchange_class({
        "enableRateLimit": True,
        "options": {"defaultType": "spot"},
    })


def get_user_exchange(user: dict) -> Optional[ccxt.Exchange]:
    """Crée un exchange pour un utilisateur spécifique (avec ses clés API)"""
    api_key = user.get("exchange_api_key") or user.get("binance_api_key")
    secret = user.get("exchange_secret") or user.get("binance_secret")
    if not api_key or not secret:
        return None

    exchange_class = getattr(ccxt, EXCHANGE_ID)
    exchange = exchange_class({
        "apiKey": api_key,
        "secret": secret,
        "enableRateLimit": True,
        "options": {"defaultType": "spot"},
    })

    if DRY_RUN:
        exchange.set_sandbox_mode(True)

    return exchange


# ============================================================
# INDICATEURS TECHNIQUES
# ============================================================
def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calcule les indicateurs techniques"""
    # RSI
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df["rsi"] = 100 - (100 / (1 + rs))

    # MACD
    ema12 = df["close"].ewm(span=12).mean()
    ema26 = df["close"].ewm(span=26).mean()
    df["macd"] = ema12 - ema26
    df["macdsignal"] = df["macd"].ewm(span=9).mean()
    df["macdhist"] = df["macd"] - df["macdsignal"]

    # Bollinger Bands
    df["bb_middle"] = df["close"].rolling(window=20).mean()
    bb_std = df["close"].rolling(window=20).std()
    df["bb_upper"] = df["bb_middle"] + 2 * bb_std
    df["bb_lower"] = df["bb_middle"] - 2 * bb_std
    df["bb_percent"] = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])

    # EMA
    df["ema_fast"] = df["close"].ewm(span=9).mean()
    df["ema_slow"] = df["close"].ewm(span=21).mean()
    df["ema_50"] = df["close"].ewm(span=50).mean()
    df["ema_200"] = df["close"].ewm(span=200).mean()

    # Volume
    df["volume_sma"] = df["volume"].rolling(window=20).mean()

    return df


def analyze_signal(df: pd.DataFrame) -> Optional[Dict]:
    """Analyse un signal d'achat/vente basé sur CobraStrategy"""
    if len(df) < 200:
        return None

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    # === SIGNAL D'ACHAT ===
    buy_conditions = (
        latest["rsi"] < 40 and
        latest["macd"] > latest["macdsignal"] and
        latest["bb_percent"] < 0.4 and
        latest["volume"] > latest["volume_sma"] and
        latest["ema_fast"] > latest["ema_slow"]
    )

    # === SIGNAL DE VENTE ===
    sell_conditions = (
        latest["rsi"] > 65 and
        latest["macd"] < latest["macdsignal"] and
        latest["bb_percent"] > 0.7 and
        latest["volume"] > 0
    )

    if buy_conditions:
        return {
            "action": "buy",
            "price": float(latest["close"]),
            "rsi": float(latest["rsi"]),
            "confidence": round(min(1.0, (40 - latest["rsi"]) / 40 + 0.3), 2),
            "stop_loss": float(latest["close"] * 0.92),
            "take_profit": float(latest["close"] * 1.04),
        }
    elif sell_conditions:
        return {
            "action": "sell",
            "price": float(latest["close"]),
            "rsi": float(latest["rsi"]),
            "confidence": round(min(1.0, (latest["rsi"] - 65) / 35 + 0.3), 2),
            "stop_loss": float(latest["close"] * 1.08),
            "take_profit": float(latest["close"] * 0.96),
        }

    return None


# ============================================================
# TRADING ENGINE
# ============================================================
class TradingEngine:
    def __init__(self):
        self.exchange = get_exchange()
        self.running = False
        self.last_prices = {}

    def fetch_ohlcv(self, pair: str, timeframe: str = "5m", limit: int = 250) -> Optional[pd.DataFrame]:
        """Récupère les données OHLCV"""
        try:
            ohlcv = self.exchange.fetch_ohlcv(pair, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            return df
        except Exception as e:
            logger.error(f"Error fetching {pair}: {e}")
            return None

    def scan_market(self) -> List[Dict]:
        """Scanne toutes les paires et génère des signaux"""
        signals = []

        for pair in WATCHED_PAIRS:
            try:
                df = self.fetch_ohlcv(pair)
                if df is None or len(df) < 200:
                    continue

                df = compute_indicators(df)
                signal = analyze_signal(df)

                if signal:
                    signal["pair"] = pair
                    signal["timeframe"] = "5m"
                    signal["strategy"] = "CobraStrategy"
                    signal["timestamp"] = datetime.utcnow()
                    signals.append(signal)
                    logger.info(f"Signal: {signal['action'].upper()} {pair} @ {signal['price']:.2f} (confidence: {signal['confidence']})")

            except Exception as e:
                logger.error(f"Error analyzing {pair}: {e}")
                continue

        return signals

    def save_signals(self, signals: List[Dict]):
        """Sauvegarde les signaux dans MongoDB"""
        if signals:
            signals_col.insert_many(signals)
            logger.info(f"Saved {len(signals)} signals to MongoDB")

    def execute_trades(self, signals: List[Dict]):
        """Exécute les trades pour tous les abonnés Pro/Premium"""
        if DRY_RUN:
            logger.info("DRY RUN mode - simulating trades")
            for signal in signals:
                trade = {
                    "pair": signal["pair"],
                    "action": signal["action"],
                    "price": signal["price"],
                    "amount": STAKE_AMOUNT / signal["price"],
                    "cost": STAKE_AMOUNT,
                    "status": "simulated",
                    "user_id": "dry_run",
                    "timestamp": datetime.utcnow(),
                    "strategy": signal.get("strategy", "CobraStrategy"),
                    "pnl_percent": 0,
                }
                trades_col.insert_one(trade)
            return

        # Mode réel: exécuter sur chaque compte utilisateur
        active_users = users_col.find({
            "plan": {"$in": ["pro", "premium"]},
            "is_active": True,
            "binance_api_key": {"$exists": True, "$ne": None},
        })

        for user in active_users:
            exchange = get_user_exchange(user)
            if not exchange:
                continue

            for signal in signals:
                try:
                    if signal["action"] == "buy":
                        order = exchange.create_market_buy_order(
                            signal["pair"],
                            STAKE_AMOUNT / signal["price"],
                        )
                        logger.info(f"BUY executed for {user['email']}: {signal['pair']}")

                        trade = {
                            "pair": signal["pair"],
                            "action": "buy",
                            "price": signal["price"],
                            "amount": order.get("amount", STAKE_AMOUNT / signal["price"]),
                            "cost": order.get("cost", STAKE_AMOUNT),
                            "status": "filled",
                            "user_id": user["user_id"],
                            "order_id": order.get("id"),
                            "timestamp": datetime.utcnow(),
                            "strategy": signal.get("strategy", "CobraStrategy"),
                        }
                        trades_col.insert_one(trade)

                except Exception as e:
                    logger.error(f"Trade error for {user['email']}: {e}")

    def update_stats(self):
        """Met à jour les statistiques globales"""
        total_signals = signals_col.count_documents({})
        total_trades = trades_col.count_documents({})
        winning_trades = trades_col.count_documents({"pnl_percent": {"$gt": 0}})

        stats_col.update_one(
            {"type": "global"},
            {"$set": {
                "total_signals": total_signals,
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "win_rate": round(winning_trades / total_trades * 100, 1) if total_trades > 0 else 0,
                "last_updated": datetime.utcnow(),
            }},
            upsert=True,
        )

    def run_cycle(self):
        """Exécute un cycle complet: scan → signaux → trades → stats"""
        logger.info("=" * 50)
        logger.info("Starting scan cycle...")

        signals = self.scan_market()
        logger.info(f"Found {len(signals)} signals")

        if signals:
            self.save_signals(signals)
            self.execute_trades(signals)

        self.update_stats()
        logger.info("Cycle complete")

    def run(self):
        """Boucle principale du trading engine"""
        self.running = True
        logger.info(f"CobraTrade Engine starting (DRY_RUN={DRY_RUN})")
        logger.info(f"Watching {len(WATCHED_PAIRS)} pairs")
        logger.info(f"Trade interval: {TRADE_INTERVAL}s")
        logger.info(f"Stake amount: {STAKE_AMOUNT} USDT")

        while self.running:
            try:
                self.run_cycle()
            except Exception as e:
                logger.error(f"Cycle error: {e}")

            logger.info(f"Next cycle in {TRADE_INTERVAL}s...")
            time.sleep(TRADE_INTERVAL)

    def stop(self):
        self.running = False
        logger.info("CobraTrade Engine stopped")


# ============================================================
# ENTRY POINT
# ============================================================
if __name__ == "__main__":
    engine = TradingEngine()
    try:
        engine.run()
    except KeyboardInterrupt:
        engine.stop()
