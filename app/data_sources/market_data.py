"""Market-data access layer implementing a resilient 3-tier fallback chain.

Provider order (highest priority first):
    1. Alpha Vantage   (REST, requires API key)
    2. Yahoo Finance   (public query endpoint, no key)
    3. yfinance        (library wrapper, last-resort)

Each tier raises ``ProviderError`` on failure; the public functions walk the
chain until one succeeds, guaranteeing the agent layer sees zero downtime as
long as *any* provider is reachable. A tiny in-process TTL cache reduces
duplicate upstream calls within a request burst.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable

import httpx

from app.config import get_settings
from app.schemas import Candle, Quote

settings = get_settings()


class ProviderError(RuntimeError):
    """Raised when a single provider cannot satisfy a request."""


# --------------------------------------------------------------------------- #
# Tiny TTL cache
# --------------------------------------------------------------------------- #
_CACHE: dict[str, tuple[float, object]] = {}


def _cache_get(key: str):
    hit = _CACHE.get(key)
    if hit and (time.time() - hit[0]) < settings.cache_ttl_s:
        return hit[1]
    return None


def _cache_set(key: str, value: object) -> None:
    _CACHE[key] = (time.time(), value)


# --------------------------------------------------------------------------- #
# Tier 1 — Alpha Vantage
# --------------------------------------------------------------------------- #
def _alpha_vantage_quote(symbol: str) -> Quote:
    if not settings.alpha_vantage_api_key:
        raise ProviderError("Alpha Vantage API key not configured")
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "GLOBAL_QUOTE",
        "symbol": symbol,
        "apikey": settings.alpha_vantage_api_key,
    }
    with httpx.Client(timeout=settings.request_timeout_s) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        payload = resp.json()
    q = payload.get("Global Quote") or {}
    # Alpha Vantage signals throttling with a "Note" / "Information" field.
    if not q or "05. price" not in q:
        raise ProviderError(f"Alpha Vantage returned no quote ({list(payload)[:1]})")
    price = float(q["05. price"])
    change = float(q.get("09. change", 0) or 0)
    change_pct = q.get("10. change percent", "0%").rstrip("%")
    return Quote(
        symbol=symbol,
        price=price,
        change=change,
        change_pct=float(change_pct) if change_pct else None,
        source="alpha_vantage",
        as_of=datetime.now(timezone.utc),
    )


# --------------------------------------------------------------------------- #
# Tier 2 — Yahoo Finance public endpoint
# --------------------------------------------------------------------------- #
def _yahoo_quote(symbol: str) -> Quote:
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol
    headers = {"User-Agent": settings.news_user_agent}
    with httpx.Client(timeout=settings.request_timeout_s, headers=headers) as client:
        resp = client.get(url, params={"range": "1d", "interval": "1m"})
        resp.raise_for_status()
        payload = resp.json()
    try:
        result = payload["chart"]["result"][0]
        meta = result["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose", price))
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"Yahoo Finance parse error: {exc}") from exc
    change = price - prev
    return Quote(
        symbol=symbol,
        price=price,
        currency=meta.get("currency", "USD"),
        change=change,
        change_pct=(change / prev * 100) if prev else None,
        source="yahoo_finance",
        as_of=datetime.now(timezone.utc),
    )


def _yahoo_history(symbol: str, days: int) -> list[Candle]:
    rng = "1mo" if days <= 30 else ("3mo" if days <= 90 else "1y")
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol
    headers = {"User-Agent": settings.news_user_agent}
    with httpx.Client(timeout=settings.request_timeout_s, headers=headers) as client:
        resp = client.get(url, params={"range": rng, "interval": "1d"})
        resp.raise_for_status()
        payload = resp.json()
    try:
        result = payload["chart"]["result"][0]
        ts = result["timestamp"]
        ind = result["indicators"]["quote"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"Yahoo Finance history parse error: {exc}") from exc
    candles: list[Candle] = []
    for i, t in enumerate(ts):
        if ind["close"][i] is None:
            continue
        candles.append(
            Candle(
                ts=datetime.fromtimestamp(t, tz=timezone.utc),
                open=ind["open"][i],
                high=ind["high"][i],
                low=ind["low"][i],
                close=ind["close"][i],
                volume=ind["volume"][i] or 0,
            )
        )
    if not candles:
        raise ProviderError("Yahoo Finance returned empty history")
    return candles


# --------------------------------------------------------------------------- #
# Tier 3 — yfinance library
# --------------------------------------------------------------------------- #
def _yfinance_quote(symbol: str) -> Quote:
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance not installed") from exc
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period="2d")
    if hist.empty:
        raise ProviderError("yfinance returned empty history")
    price = float(hist["Close"].iloc[-1])
    prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else price
    change = price - prev
    return Quote(
        symbol=symbol,
        price=price,
        change=change,
        change_pct=(change / prev * 100) if prev else None,
        source="yfinance",
        as_of=datetime.now(timezone.utc),
    )


def _yfinance_history(symbol: str, days: int) -> list[Candle]:
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance not installed") from exc
    period = "1mo" if days <= 30 else ("3mo" if days <= 90 else "1y")
    hist = yf.Ticker(symbol).history(period=period, interval="1d")
    if hist.empty:
        raise ProviderError("yfinance returned empty history")
    candles: list[Candle] = []
    for ts, row in hist.iterrows():
        candles.append(
            Candle(
                ts=ts.to_pydatetime(),
                open=float(row["Open"]),
                high=float(row["High"]),
                low=float(row["Low"]),
                close=float(row["Close"]),
                volume=float(row["Volume"]),
            )
        )
    return candles


# --------------------------------------------------------------------------- #
# Public fallback walkers
# --------------------------------------------------------------------------- #
def _walk(chain: list[tuple[str, Callable]], cache_key: str):
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    errors: list[str] = []
    for name, fn in chain:
        try:
            value = fn()
            _cache_set(cache_key, value)
            return value
        except Exception as exc:  # noqa: BLE001 - we deliberately keep walking
            errors.append(f"{name}: {exc}")
            continue
    raise ProviderError("All providers failed -> " + " | ".join(errors))


def get_quote(symbol: str) -> Quote:
    symbol = symbol.upper().strip()
    chain = [
        ("alpha_vantage", lambda: _alpha_vantage_quote(symbol)),
        ("yahoo_finance", lambda: _yahoo_quote(symbol)),
        ("yfinance", lambda: _yfinance_quote(symbol)),
    ]
    return _walk(chain, f"quote::{symbol}")  # type: ignore[return-value]


def get_history(symbol: str, days: int = 60) -> list[Candle]:
    symbol = symbol.upper().strip()
    # Alpha Vantage daily history needs a separate endpoint; for brevity the
    # history chain starts at Yahoo, then yfinance. Quotes still prefer AV.
    chain = [
        ("yahoo_finance", lambda: _yahoo_history(symbol, days)),
        ("yfinance", lambda: _yfinance_history(symbol, days)),
    ]
    return _walk(chain, f"hist::{symbol}::{days}")  # type: ignore[return-value]
