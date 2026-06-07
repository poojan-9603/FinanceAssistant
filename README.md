# Multi-Agent AI Finance Assistant

A FastAPI backend where an **Orchestrator** coordinates four specialist agents —
**Scraping, Analysis, Prediction, and Q&A** — over a resilient **3-tier
market-data fallback chain**. A natural-language query is routed to the right
agents, grounded in real market data + scraped news, and answered by a
Gemini-powered conversational layer (with a deterministic fallback so the API
never hard-fails).

## Architecture

```
                         ┌──────────────────┐
   POST /query  ───────► │   Orchestrator   │  intent detection + symbol extraction
                         └────────┬─────────┘
            ┌─────────────────────┼──────────────────────────┐
            ▼ (parallel fetches)  ▼ (sequential)              ▼ (last)
      ┌───────────┐        ┌────────────┐  ┌────────────┐  ┌──────────┐
      │ Scraping  │        │  Analysis  │─►│ Prediction │  │   Q&A    │
      │  agent    │        │   agent    │  │   agent    │  │  agent   │
      └─────┬─────┘        └────────────┘  └────────────┘  └────┬─────┘
            │ 3-tier fallback                                    │ Gemini +
            ▼                                                    ▼ fallback
   Alpha Vantage → Yahoo Finance → yfinance        grounded natural-language answer
```

* **Scraping agent** — the only agent that touches the network. Quote / history /
  news are fetched **concurrently** via a thread pool.
* **Analysis agent** — computes SMA(20/50), RSI(14), MACD, annualized volatility,
  and a trend label (numpy-only, no TA-Lib).
* **Prediction agent** — transparent drift+momentum short-horizon forecast with a
  signal-to-noise confidence score (no black box). Explicitly *not advice*.
* **Q&A agent** — composes the final answer from a JSON grounding block; Gemini is
  instructed to never invent numbers, and there's a deterministic fallback.

## Resilience: the 3-tier fallback

`app/data_sources/market_data.py` walks providers in priority order and only
fails if **all** are unreachable, so throttling on any single upstream causes
zero downtime:

1. **Alpha Vantage** (REST, API key)
2. **Yahoo Finance** (public chart endpoint, no key)
3. **yfinance** (library, last resort)

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # optional: add GEMINI_API_KEY / ALPHA_VANTAGE_API_KEY
uvicorn app.main:app --reload
```

Then:

```bash
curl localhost:8000/quote/AAPL
curl -X POST localhost:8000/query \
  -H 'content-type: application/json' \
  -d '{"message": "Forecast NVDA for next week and explain the technicals"}'
```

Interactive docs at `http://localhost:8000/docs`.

## Evaluation

A 20-scenario rubric checks routing accuracy, data accuracy, indicator
agreement, and stress-case (no-symbol / fallback) handling:

```bash
python -m eval.rubric            # live (network + optional keys)
python -m eval.rubric --offline  # routing pipeline with mocked data, no network
```

## Tests

```bash
pytest -q                        # runs fully offline via tests/mocks.py
```

## Notes

* No API key is required to get running — Yahoo/yfinance need none, and the Q&A
  layer falls back to a structured template without a Gemini key.
* Forecasts are illustrative and **not investment advice**.
