"""Pure-python / numpy technical indicators.

Kept dependency-light (numpy only) so the analysis agent has no hard dependency
on pandas-ta or TA-Lib, which are awkward to install in serverless envs.
"""
from __future__ import annotations

import numpy as np


def sma(closes: list[float], window: int) -> float | None:
    if len(closes) < window:
        return None
    return float(np.mean(closes[-window:]))


def ema(closes: list[float], window: int) -> np.ndarray:
    closes_arr = np.asarray(closes, dtype=float)
    alpha = 2.0 / (window + 1.0)
    out = np.empty_like(closes_arr)
    out[0] = closes_arr[0]
    for i in range(1, len(closes_arr)):
        out[i] = alpha * closes_arr[i] + (1 - alpha) * out[i - 1]
    return out


def rsi(closes: list[float], window: int = 14) -> float | None:
    if len(closes) < window + 1:
        return None
    deltas = np.diff(np.asarray(closes, dtype=float))
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[-window:])
    avg_loss = np.mean(losses[-window:])
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100.0 - (100.0 / (1.0 + rs)))


def macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[float | None, float | None]:
    if len(closes) < slow + signal:
        return None, None
    macd_line = ema(closes, fast) - ema(closes, slow)
    signal_line = ema(list(macd_line), signal)
    return float(macd_line[-1]), float(signal_line[-1])


def annualized_volatility(closes: list[float], periods_per_year: int = 252) -> float | None:
    if len(closes) < 2:
        return None
    arr = np.asarray(closes, dtype=float)
    log_returns = np.diff(np.log(arr))
    if log_returns.size == 0:
        return None
    return float(np.std(log_returns, ddof=1) * np.sqrt(periods_per_year))


def classify_trend(
    last_price: float,
    sma_short: float | None,
    sma_long: float | None,
    rsi_value: float | None,
) -> str:
    """Coarse trend label from moving-average crossover + RSI confirmation."""
    if sma_short is None or sma_long is None:
        return "neutral"
    if sma_short > sma_long and (rsi_value is None or rsi_value > 50):
        return "bullish"
    if sma_short < sma_long and (rsi_value is None or rsi_value < 50):
        return "bearish"
    return "neutral"
