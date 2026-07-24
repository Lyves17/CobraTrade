# pragma pylint: disable=missing-docstring, invalid-name, pointless-string-statement
# flake8: noqa: F401
# isort: skip_file
# --- Do not remove these imports ---
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from pandas import DataFrame
from typing import Optional, Union

from freqtrade.strategy import (
    IStrategy,
    Trade,
    Order,
    PairLocks,
    informative,
    BooleanParameter,
    CategoricalParameter,
    DecimalParameter,
    IntParameter,
    RealParameter,
    timeframe_to_minutes,
    timeframe_to_next_date,
    timeframe_to_prev_date,
    merge_informative_pair,
    stoploss_from_absolute,
    stoploss_from_open,
)

import talib.abstract as ta
from technical import qtpylib


class CobraStrategy(IStrategy):
    """
    CobraTrade - Stratégie agressive multi-indicateurs.
    Combine RSI + MACD + Bollinger Bands + EMA pour des entrées précises.
    Risk management : trailing stop + stoploss dynamique.
    """

    INTERFACE_VERSION = 3

    can_short: bool = False

    minimal_roi = {
        "60": 0.01,
        "30": 0.02,
        "0": 0.04,
    }

    stoploss = -0.08

    trailing_stop = True
    trailing_stop_positive = 0.01
    trailing_stop_positive_offset = 0.02
    trailing_only_offset_is_reached = True

    timeframe = "5m"

    process_only_new_candles = True

    use_exit_signal = True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False

    # Hyperoptable parameters
    buy_rsi = IntParameter(low=20, high=50, default=40, space="buy", optimize=True, load=True)
    sell_rsi = IntParameter(low=55, high=85, default=65, space="sell", optimize=True, load=True)
    buy_ema_fast = IntParameter(low=5, high=15, default=9, space="buy", optimize=True, load=True)
    buy_ema_slow = IntParameter(low=18, high=30, default=21, space="buy", optimize=True, load=True)

    startup_candle_count: int = 200

    order_types = {
        "entry": "limit",
        "exit": "limit",
        "stoploss": "market",
        "stoploss_on_exchange": False,
    }

    order_time_in_force = {"entry": "GTC", "exit": "GTC"}

    plot_config = {
        "main_plot": {
            "ema_fast": {"color": "#00ff88"},
            "ema_slow": {"color": "#ff4444"},
            "bb_upperband": {"color": "#3399ff"},
            "bb_lowerband": {"color": "#3399ff"},
            "bb_middleband": {"color": "#ffffff"},
        },
        "subplots": {
            "MACD": {
                "macd": {"color": "#00ff88"},
                "macdsignal": {"color": "#ff4444"},
                "macdhist": {"color": "#666666", "type": "bar"},
            },
            "RSI": {
                "rsi": {"color": "#ffaa00"},
                "rsi_overbought": {"color": "#ff0000", "type": "line"},
                "rsi_oversold": {"color": "#00ff00", "type": "line"},
            },
            "Volume": {
                "volume": {"color": "#3366ff", "type": "bar"},
            },
        },
    }

    def informative_pairs(self):
        pairs = self.dp.current_whitelist()
        informative_pairs = [(pair, "15m") for pair in pairs]
        return informative_pairs

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # RSI
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["rsi_overbought"] = 70
        dataframe["rsi_oversold"] = 30

        # MACD
        macd = ta.MACD(dataframe, fastperiod=12, slowperiod=26, signalperiod=9)
        dataframe["macd"] = macd["macd"]
        dataframe["macdsignal"] = macd["macdsignal"]
        dataframe["macdhist"] = macd["macdhist"]

        # Bollinger Bands
        bollinger = qtpylib.bollinger_bands(qtpylib.typical_price(dataframe), window=20, stds=2)
        dataframe["bb_lowerband"] = bollinger["lower"]
        dataframe["bb_middleband"] = bollinger["mid"]
        dataframe["bb_upperband"] = bollinger["upper"]
        dataframe["bb_percent"] = (dataframe["close"] - dataframe["bb_lowerband"]) / (
            dataframe["bb_upperband"] - dataframe["bb_lowerband"]
        )
        dataframe["bb_width"] = (dataframe["bb_upperband"] - dataframe["bb_lowerband"]) / dataframe[
            "bb_middleband"
        ]

        # EMA - Exponential Moving Averages
        dataframe["ema_fast"] = ta.EMA(dataframe, timeperiod=9)
        dataframe["ema_slow"] = ta.EMA(dataframe, timeperiod=21)
        dataframe["ema_50"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["ema_100"] = ta.EMA(dataframe, timeperiod=100)
        dataframe["ema_200"] = ta.EMA(dataframe, timeperiod=200)

        # ADX - Trend strength
        dataframe["adx"] = ta.ADX(dataframe, timeperiod=14)

        # Volume
        dataframe["volume_sma"] = ta.SMA(dataframe["volume"], timeperiod=20)

        # ATR - Volatility
        dataframe["atr"] = ta.ATR(dataframe, timeperiod=14)

        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                # RSI oversold bounce (prix bas = opportunité d'achat)
                (dataframe["rsi"] < self.buy_rsi.value)
                # MACD bullish signal
                & (dataframe["macd"] > dataframe["macdsignal"])
                # Price near lower Bollinger Band (survendu)
                & (dataframe["bb_percent"] < 0.4)
                # Volume above average
                & (dataframe["volume"] > dataframe["volume_sma"])
                & (dataframe["volume"] > 0)
            ),
            "enter_long",
        ] = 1

        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                # RSI overbought exit
                (dataframe["rsi"] > self.sell_rsi.value)
                # MACD bearish
                & (dataframe["macd"] < dataframe["macdsignal"])
                # Price above upper Bollinger Band
                & (dataframe["bb_percent"] > 0.7)
                & (dataframe["volume"] > 0)
            ),
            "exit_long",
        ] = 1

        return dataframe
