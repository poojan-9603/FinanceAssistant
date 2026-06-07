"""Unit tests covering indicators, agents, routing, and the fallback chain."""
from __future__ import annotations

import pytest

from app.agents.analysis_agent import AnalysisAgent
from app.agents.orchestrator import Orchestrator
from app.agents.prediction_agent import PredictionAgent
from app.schemas import Intent, QueryRequest
from app.utils import indicators as ta
from tests.mocks import make_history, patch_offline


def test_sma_rsi_macd():
    closes = [float(i) for i in range(1, 61)]  # strictly increasing
    assert ta.sma(closes, 20) == pytest.approx(sum(closes[-20:]) / 20)
    assert ta.rsi(closes, 14) == pytest.approx(100.0)  # only gains
    macd_line, signal = ta.macd(closes)
    assert macd_line is not None and signal is not None


def test_analysis_agent_produces_indicators():
    hist = make_history("AAPL")
    result, trace = AnalysisAgent().run(history=hist)
    assert trace.ok
    assert result.rsi_14 is not None
    assert result.trend in {"bullish", "bearish", "neutral"}


def test_prediction_agent_bounds():
    hist = make_history("AAPL")
    pred, trace = PredictionAgent().run(symbol="AAPL", history=hist)
    assert trace.ok
    assert 0.0 <= pred.confidence <= 1.0
    assert pred.direction in {"up", "down", "flat"}


@pytest.mark.parametrize(
    "message,expected",
    [
        ("What's the price of AAPL?", Intent.PRICE),
        ("Give me a technical analysis of NVDA", Intent.ANALYSIS),
        ("Forecast TSLA for next week", Intent.PREDICTION),
        ("Any news on AMD?", Intent.NEWS),
        ("Tell me about JPM", Intent.GENERAL),
    ],
)
def test_intent_routing(message, expected):
    assert Orchestrator().detect_intent(message) == expected


def test_symbol_extraction_cashtag():
    orch = Orchestrator()
    assert orch.extract_symbol(QueryRequest(message="how is $MSFT doing")) == "MSFT"


def test_end_to_end_offline():
    orch = Orchestrator()
    patch_offline(orch)
    resp = orch.handle(QueryRequest(message="Forecast AAPL and explain technicals"))
    assert resp.intent == Intent.PREDICTION
    assert resp.quote is not None
    assert resp.indicators is not None
    assert resp.prediction is not None
    assert resp.answer  # fallback template guarantees a non-empty answer
    assert any(t.agent == "scraping" for t in resp.trace)
