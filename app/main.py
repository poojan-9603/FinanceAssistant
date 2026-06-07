"""FastAPI entrypoint exposing the multi-agent finance assistant.

Run locally:
    uvicorn app.main:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.orchestrator import Orchestrator
from app.data_sources import market_data
from app.data_sources.market_data import ProviderError
from app.schemas import QueryRequest, QueryResponse, Quote

app = FastAPI(
    title="Multi-Agent AI Finance Assistant",
    version="1.0.0",
    description=(
        "Orchestrator-coordinated agents (scraping, analysis, prediction, Q&A) "
        "over a resilient 3-tier market-data fallback chain."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_orchestrator = Orchestrator()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/quote/{symbol}", response_model=Quote)
def quote(symbol: str) -> Quote:
    return market_data.get_quote(symbol)


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    """Main entrypoint — a natural-language financial query."""
    return _orchestrator.handle(req)
