"""Prediction agent — a transparent, explainable short-horizon forecast.

This intentionally avoids opaque black-box models. It blends two interpretable
signals into an expected return:

    1. Historical drift  : mean of recent daily log-returns (annual-ish bias).
    2. Momentum tilt     : SMA(short) vs SMA(long) crossover direction.

Confidence is derived from the signal-to-noise ratio (drift / volatility), so a
choppy, directionless series yields low confidence rather than a false signal.
The output is explicitly labelled "not investment advice".
"""
from __future__ import annotations

import numpy as np

from app.agents.base import BaseAgent
from app.schemas import Candle, IndicatorSet, Prediction


class PredictionAgent(BaseAgent):
    name = "prediction"

    def _run(
        self,
        symbol: str,
        history: list[Candle],
        indicators: IndicatorSet | None = None,
        horizon_days: int = 5,
    ) -> Prediction:
        if len(history) < 5:
            raise ValueError("PredictionAgent requires >=5 candles")
        closes = np.asarray([c.close for c in history], dtype=float)
        log_returns = np.diff(np.log(closes))
        daily_drift = float(np.mean(log_returns[-20:])) if log_returns.size else 0.0
        daily_vol = float(np.std(log_returns[-20:], ddof=1)) if log_returns.size > 1 else 0.0

        # Momentum tilt nudges the drift in the direction of the MA crossover.
        tilt = 0.0
        if indicators and indicators.sma_20 and indicators.sma_50:
            spread = (indicators.sma_20 - indicators.sma_50) / indicators.sma_50
            tilt = float(np.clip(spread, -0.02, 0.02)) / horizon_days

        expected_daily = daily_drift + tilt
        expected_return = (np.exp(expected_daily * horizon_days) - 1.0) * 100.0

        if abs(daily_vol) < 1e-9:
            confidence = 0.5
        else:
            snr = abs(expected_daily) / daily_vol
            confidence = float(np.clip(snr, 0.0, 1.0))

        if expected_return > 0.25:
            direction = "up"
        elif expected_return < -0.25:
            direction = "down"
        else:
            direction = "flat"

        return Prediction(
            symbol=symbol,
            horizon_days=horizon_days,
            expected_return_pct=round(expected_return, 2),
            direction=direction,
            confidence=round(confidence, 2),
            method="drift+momentum (20d log-return mean blended with SMA crossover tilt)",
        )
