"""
CobraTrade Worker
Lance le trading engine + l'API en arrière-plan.
"""
import os
import sys
import signal
import logging
import threading
from datetime import datetime

# ============================================================
# LOGGING
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("/freqtrade/user_data/logs/cobratrade_worker.log", mode="a"),
    ],
)
logger = logging.getLogger("CobraTradeWorker")

# ============================================================
# CONFIG
# ============================================================
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("PORT", "8081"))
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
TRADE_INTERVAL = int(os.getenv("TRADE_INTERVAL", "300"))

# ============================================================
# TRADING ENGINE (background thread)
# ============================================================
def start_trading_engine():
    """Lance le trading engine dans un thread séparé"""
    try:
        from trading_engine import TradingEngine
        engine = TradingEngine()
        engine.run()
    except Exception as e:
        logger.error(f"Trading engine error: {e}")

# ============================================================
# API SERVER (main thread)
# ============================================================
def start_api_server():
    """Lance le serveur FastAPI"""
    import uvicorn
    from cobratrade_api.main import app

    logger.info(f"Starting API server on {API_HOST}:{API_PORT}")
    uvicorn.run(
        app,
        host=API_HOST,
        port=API_PORT,
        log_level="info",
    )

# ============================================================
# MAIN
# ============================================================
def main():
    logger.info("=" * 60)
    logger.info("  CobraTrade Worker Starting...")
    logger.info(f"  DRY_RUN: {DRY_RUN}")
    logger.info(f"  Trade Interval: {TRADE_INTERVAL}s")
    logger.info(f"  API Port: {API_PORT}")
    logger.info("=" * 60)

    # Start trading engine in background thread
    engine_thread = threading.Thread(target=start_trading_engine, daemon=True)
    engine_thread.start()
    logger.info("Trading engine started in background")

    # Start API server in main thread
    start_api_server()


if __name__ == "__main__":
    # Handle graceful shutdown
    def signal_handler(sig, frame):
        logger.info("Shutting down CobraTrade Worker...")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    main()
