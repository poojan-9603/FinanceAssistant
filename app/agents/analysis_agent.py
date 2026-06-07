"""Analysis agent — turns price history into a structured indicator set."""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.schemas import Candle, IndicatorSet
from app.utils import indicators as ta


class AnalysisAgent(BaseAgent):
    name = "analysis"

    def _run(self, history: list[Candle]) -> IndicatorSet:
        if not history:
            raise ValueError("AnalysisAgent requires non-empty price history")
        closes = [c.close for c in history]
        sma20 = ta.sma(closes, 20)
        sma50 = ta.sma(closes, 50)
        rsi14 = ta.rsi(closes, 14)
        macd_line, macd_signal = ta.macd(closes)
        vol = ta.annualized_volatility(closes)
        trend = ta.classify_trend(closes[-1], sma20, sma50, rsi14)
        return IndicatorSet(
            sma_20=sma20,
            sma_50=sma50,
            rsi_14=rsi14,
            macd=macd_line,
            macd_signal=macd_signal,
            volatility_annualized=vol,
            trend=trend,
        )
