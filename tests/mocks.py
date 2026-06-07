"""Deterministic mocks so tests and the eval harness run with no network.

`patch_offline` swaps the orchestrator's data fetchers for synthetic but
realistically-shaped data, exercising the full routing + analysis +
prediction + Q&A pipeline offline.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from app.schemas import Candle, NewsItem, Quote


def make_history(symbol: str, n: int = 60, base: float = 100.0) -> list[Candle]:
    """Synthetic gently-trending series with mild noise."""
    out: list[Candle] = []
    start = datetime.now(timezone.utc) - timedelta(days=n)
    price = base
    for i in range(n):
        drift = 0.002 * price
        noise = math.sin(i / 3.0) * 0.5
        price = max(1.0, price + drift + noise)
        out.append(
            Candle(
                ts=start + timedelta(days=i),
                open=price - 0.3,
                high=price + 0.6,
                low=price - 0.7,
                close=price,
                volume=1_000_000 + i * 1000,
            )
        )
    return out


def make_quote(symbol: str) -> Quote:
    hist = make_history(symbol)
    return Quote(
        symbol=symbol,
        price=hist[-1].close,
        change=hist[-1].close - hist[-2].close,
        change_pct=(hist[-1].close - hist[-2].close) / hist[-2].close * 100,
        source="mock",
        as_of=datetime.now(timezone.utc),
    )


def make_news(symbol: str) -> list[NewsItem]:
    return [
        NewsItem(
            title=f"{symbol} posts steady quarter amid sector rotation",
            url="https://example.com/news",
            source="MockWire",
            published=datetime.now(timezone.utc),
        )
    ]


def patch_offline(orchestrator) -> None:
    """Monkeypatch the orchestrator's worker agents to use mock data."""
    orchestrator.scraping._run = lambda symbol, need_quote=True, need_history=False, need_news=False, history_days=60: {
        **({"quote": make_quote(symbol)} if need_quote else {}),
        **({"history": make_history(symbol)} if need_history else {}),
        **({"news": make_news(symbol)} if need_news else {}),
    }
