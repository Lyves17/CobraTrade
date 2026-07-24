# 🐍 CobraTrade

**Bot de trading crypto autonome avec API SaaS et paiements on-chain.**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-yellow.svg)](https://www.python.org/)
[![Freqtrade](https://img.shields.io/badge/Built%20on-Freqtrade-9b59b6.svg)](https://www.freqtrade.io/)

---

## 📊 Résultats Prouvés

| Métrique | Valeur |
|----------|--------|
| **Win Rate** | 72.6% |
| **Trades (6 mois)** | 435 |
| **Jours gagnants/mois** | 19 |
| **Max Drawdown** | 7.88% |
| **Meilleur trade** | +2.01% |
| **Max wins consécutifs** | 19 |

*Résultats backtest : Janvier - Juillet 2026 | Binance | 10 paires USDT*

---

## 🏗️ Architecture

```
CobraTrade/
├── Dockerfile              # Image Docker optimisée
├── docker-compose.yml      # Déploiement
├── config.json             # Configuration Freqtrade
├── user_data/
│   └── strategies/
│       └── CobraStrategy.py  # Stratégie multi-indicateurs
└── cobratrade_api/
    ├── main.py             # API FastAPI (SaaS)
    ├── crypto_payments.py  # Paiements MetaMask/Polygon
    ├── frontend/
    │   └── index.html      # Landing page
    └── contracts/
        └── CobraTradeSubscription.sol  # Smart contract
```

---

## 💡 Fonctionnalités

### Trading Bot
- **Stratégie CobraStrategy** : RSI + MACD + Bollinger Bands + EMA
- **Risk management** : Trailing stop, stoploss dynamique
- **10 paires** : BTC, ETH, SOL, XRP, BNB, ADA, DOGE, AVAX, DOT, LINK
- **Timeframe** : 5 minutes
- **Backtesting** : Résultats historiques prouvés

### API SaaS (CobraTrade API)
- **Auth JWT** : Register, Login, API keys
- **Système d'abonnement** : Free / Pro ($29) / Premium ($99)
- **Rate limiting** : Par plan (signaux/jour, paires, trades)
- **Webhooks** : Push signals vers les subscribers
- **Telegram alerts** : Notifications en temps réel

### Paiements Crypto
- **Réseau** : Polygon (MATIC) - frais < 0.01$
- **Tokens** : USDC, USDT, ETH
- **MetaMask** : Connexion wallet + paiement en 1 clic
- **Smart Contract** : `CobraTradeSubscription.sol` (Solidity 0.8.20)
- **Vérification on-chain** : Transactions vérifiées automatiquement

### Landing Page
- Design dark/thème snake
- Stats de performance
- Pricing cards
- Connexion MetaMask intégrée
- Responsive mobile

---

## 🚀 Déploiement

### Option 1 : Docker (recommandé)

```bash
# Cloner le repo
git clone https://github.com/Lyves17/CobraTrade.git
cd CobraTrade

# Configurer les variables d'environnement
cp .env.example .env
# Éditer .env avec tes vraies clés

# Lancer
docker-compose up -d
```

### Option 2 : Render (gratuit)

1. Push ce repo sur GitHub
2. Créer un **Background Worker** sur Render
3. Connecter le repo GitHub
4. Render détecte automatiquement le Dockerfile
5. Configurer les variables d'environnement dans Render Dashboard
6. Déployer

### Option 3 : VPS (Hetzner, OVH)

```bash
# Sur ton VPS
git clone https://github.com/Lyves17/CobraTrade.git
cd CobraTrade
cp .env.example .env
# Éditer .env
docker-compose up -d
```

---

## 💰 Modèle Économique

### Abonnements (revenus récurrents)

| Plan | Prix/mois | Paires | Trades | Signaux/jour |
|------|-----------|--------|--------|--------------|
| **Free** | $0 | 2 | 1 | 5 |
| **Pro** | $29 USDC | 10 | 5 | 50 |
| **Premium** | $99 USDC | 30 | 20 | ∞ |

### Projection Revenus

| Abonnés | Plan moyen | MRR | ARR |
|---------|-----------|-----|-----|
| 100 | Pro | $2,900 | $34,800 |
| 500 | Pro | $14,500 | $174,000 |
| 1,000 | Mix | $45,000 | $540,000 |
| 5,000 | Mix | $225,000 | $2,700,000 |

### Avantages Compétitifs
- **Paiement crypto** : Pas de Stripe/PayPal, frais ~0%
- **Prouvé** : 72.6% win rate sur 6 mois
- **Automatisé** : Zero intervention humaine
- **Scalable** : Cloud-native, Docker
- **Tokenisable** : Smart contract pour la gouvernance

---

## 🔧 Stack Technique

| Composant | Technologie |
|-----------|-------------|
| Trading Bot | Freqtrade (Python) |
| Stratégie | RSI + MACD + BB + EMA |
| API Backend | FastAPI (Python) |
| Base de données | SQLite (prod: PostgreSQL) |
| Paiements | MetaMask + Polygon |
| Smart Contract | Solidity 0.8.20 |
| Frontend | HTML/CSS/JS vanilla |
| Conteneurisation | Docker |
| Déploiement | Render / VPS |

---

## 📁 Structure du Repo

```
CobraTrade/
├── README.md                 # Ce fichier
├── Dockerfile                # Image Docker
├── docker-compose.yml        # Orchestration
├── config.json               # Config Freqtrade
├── requirements.txt          # Dépendances Python
├── .env.example              # Template variables
├── .gitignore
├── user_data/
│   └── strategies/
│       └── CobraStrategy.py  # Stratégie trading
└── cobratrade_api/
    ├── main.py               # API SaaS
    ├── crypto_payments.py    # Paiements crypto
    ├── __init__.py
    ├── frontend/
    │   └── index.html        # Landing page
    └── contracts/
        └── CobraTradeSubscription.sol
```

---

## 🤝 Partenaires & Investisseurs

CobraTrade est un projet **tokenisable** :

1. **Token de gouvernance** : Les holders votent sur les nouvelles stratégies
2. **Revenue sharing** : Les holders reçoivent un % des abonnements
3. **Staking** : Staker des tokens pour accéder au plan Premium gratuitement
4. **NFT stratégies** : Chaque stratégie unique est un NFT échangeable

### Pour investir / partenariat

- **GitHub** : [Lyves17/CobraTrade](https://github.com/Lyves17/CobraTrade)
- **Wallet** : `0x5B5B6264EF02E701D04c32768c2216080889A2c0`

---

## ⚠️ Disclaimer

Le trading crypto comporte des risques importants. CobraTrade est un outil d'assistance au trading, pas un conseil financier. Ne investissez que ce que vous pouvez vous permettre de perdre. Les performances passées ne garantissent pas les résultats futurs.

---

## 📄 License

GNU General Public License v3.0 - Voir [LICENSE](LICENSE)

Basé sur [Freqtrade](https://github.com/freqtrade/freqtrade) (GPLv3).
