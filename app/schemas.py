"""Pydantic request/response models shared across the API and agents."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Intent(str, Enum):
    PRICE = "price"
    ANALYSIS = "analysis"
    PREDICTION = "prediction"
    NEWS = "news"
    GENERAL = "general"


class QueryRequest(BaseModel):
    """Top-level user request hitting the orchestrator."""

    message: str = Field(..., description="Natural-language user query.")
    symbol: Optional[str] = Field(
        default=None,
        description="Optional explicit ticker. If omitted the orchestrator "
        "attempts to extract one from `message`.",
    )
    history: list[dict[str, str]] = Field(
        default_factory=list,
        description="Prior turns: [{'role': 'user'|'assistant', 'content': ...}]",
    )


class Quote(BaseModel):
    symbol: str
    price: float
    currency: str = "USD"
    change: Optional[float] = None
    change_pct: Optional[float] = None
    source: str
    as_of: datetime


class Candle(BaseModel):
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class NewsItem(BaseModel):
    title: str
    url: str
    source: str
    published: Optional[datetime] = None
    summary: Optional[str] = None


class IndicatorSet(BaseModel):
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    volatility_annualized: Optional[float] = None
    trend: Optional[str] = None  # "bullish" | "bearish" | "neutral"


class Prediction(BaseModel):
    symbol: str
    horizon_days: int
    expected_return_pct: float
    direction: str  # "up" | "down" | "flat"
    confidence: float  # 0..1
    method: str
    disclaimer: str = (
        "Not investment advice. Forecasts are illustrative and derived from "
        "historical price behaviour only."
    )


class AgentTrace(BaseModel):
    """Records which agents ran and what they returned, for observability."""

    agent: str
    ok: bool
    latency_ms: float
    detail: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    intent: Intent
    symbol: Optional[str] = None
    quote: Optional[Quote] = None
    indicators: Optional[IndicatorSet] = None
    prediction: Optional[Prediction] = None
    news: list[NewsItem] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    trace: list[AgentTrace] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
