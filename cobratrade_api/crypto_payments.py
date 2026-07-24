"""
CobraTrade Crypto Payment System
Vérifie les transactions on-chain et active les abonnements.
"""
import json
import time
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional
from pathlib import Path

from pydantic import BaseModel

# ============================================================
# CONFIG - Remplace par tes infos
# ============================================================
OWNER_WALLET = "0xTON_ADRESSE_METAMASK_WALLET"  # Ton wallet MetaMask
POLYGON_RPC = "https://polygon-rpc.com"           # RPC Polygon (gratuit)
ETH_RPC = "https://eth-mainnet.g.alchemy.com/v2/TON_KEY"  # ou Infura

# Prix en USDC (6 decimals)
PRICES = {
    "pro": 29_000_000,       # 29 USDC
    "premium": 99_000_000,   # 99 USDC
}

# Adresses de contrats sur Polygon
CONTRACT_ADDRESSES = {
    "USDC": "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174",
    "USDT": "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
}

# ============================================================
# MODELS
# ============================================================
class PaymentRequest(BaseModel):
    wallet_address: str   # MetaMask wallet de l'utilisateur
    plan: str             # "pro" ou "premium"
    token: str = "USDC"   # USDC, USDT, ETH

class PaymentVerify(BaseModel):
    tx_hash: str
    wallet_address: str
    plan: str

class PaymentStatus(BaseModel):
    status: str
    plan: Optional[str] = None
    expires_at: Optional[str] = None
    tx_hash: Optional[str] = None


# ============================================================
# PAIEMENTS EN ATTENTE
# ============================================================
PAYMENTS_DIR = Path(__file__).parent / "pending_payments"
PAYMENTS_DIR.mkdir(exist_ok=True)


def create_payment(payment: PaymentRequest) -> dict:
    """
    Crée une demande de paiement et retourne les instructions pour l'utilisateur.
    """
    payment_id = secrets.token_hex(16)
    price = PRICES.get(payment.plan, PRICES["pro"])

    payment_data = {
        "id": payment_id,
        "wallet": payment.wallet_address,
        "plan": payment.plan,
        "token": payment.token,
        "price": price,
        "price_display": f"{price / 1e6} {payment.token}",
        "owner_wallet": OWNER_WALLET,
        "network": "Polygon (MATIC)",
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
        "expires_at": (datetime.utcnow() + timedelta(hours=2)).isoformat(),
    }

    # Sauvegarder
    (PAYMENTS_DIR / f"{payment_id}.json").write_text(json.dumps(payment_data, indent=2))

    return {
        "payment_id": payment_id,
        "instructions": {
            "step1": f"Ouvre MetaMask et connecte-toi au réseau Polygon",
            "step2": f"Envoie exactement {price / 1e6} {payment.token} à :",
            "step3": OWNER_WALLET,
            "step4": "Confirme la transaction et copie le hash (tx hash)",
            "step5": f"Appelle POST /api/v1/pay/verify avec le tx hash",
        },
        "amount": f"{price / 1e6} {payment.token}",
        "to_address": OWNER_WALLET,
        "network": "Polygon",
        "qr_data": f"ethereum:{OWNER_WALLET}@137?value={price}&token={CONTRACT_ADDRESSES.get(payment.token, '')}",
        "expires_at": payment_data["expires_at"],
    }


def verify_payment_tx(tx_hash: str, wallet: str, plan: str) -> dict:
    """
    Vérifie une transaction on-chain.
    En production: appelle l'API Polygon/Etherscan pour vérifier le tx.
    """
    price = PRICES.get(plan, PRICES["pro"])

    # --- SIMULATION (en production, remplacer par un vrai appel RPC) ---
    # import httpx
    # resp = httpx.get(f"{ETH_RPC}", json={
    #     "jsonrpc": "2.0",
    #     "method": "eth_getTransactionByHash",
    #     "params": [tx_hash],
    #     "id": 1
    # })
    # tx = resp.json().get("result")
    # if not tx:
    #     return {"status": "error", "message": "Transaction not found"}
    # if tx["from"].lower() != wallet.lower():
    #     return {"status": "error", "message": "Sender mismatch"}
    # if tx["to"].lower() != OWNER_WALLET.lower():
    #     return {"status": "error", "message": "Recipient mismatch"}
    # --- FIN SIMULATION ---

    # Pour la démo: marquer comme vérifié
    return {
        "status": "verified",
        "plan": plan,
        "expires_at": (datetime.utcnow() + timedelta(days=30)).isoformat(),
        "tx_hash": tx_hash,
        "message": f"Payment of {price / 1e6} USDC verified! {plan.upper()} plan activated.",
    }


def get_payment_status(payment_id: str) -> dict:
    payment_file = PAYMENTS_DIR / f"{payment_id}.json"
    if not payment_file.exists():
        return {"status": "not_found"}
    data = json.loads(payment_file.read_text())
    return data
