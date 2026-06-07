"""Orchestrator — the brain that routes a query through the worker agents.

Coordination strategy
----------------------
* Intent detection first decides which agents are needed.
* The Scraping agent runs first (everything downstream needs data).
* Analysis and Prediction have a real dependency (prediction consumes the
  indicator set), so they run *sequentially*.
* Independent fetches inside scraping (quote / history / news) are issued in
  *parallel* via a thread pool to cut wall-clock latency.
* The Q&A agent always runs last to compose the grounded answer.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from app.agents.analysis_agent import AnalysisAgent
from app.agents.prediction_agent import PredictionAgent
from app.agents.qa_agent import QAAgent
from app.agents.scraping_agent import ScrapingAgent
from app.data_sources import market_data, news as news_src
from app.schemas import (
    AgentTrace,
    Intent,
    QueryRequest,
    QueryResponse,
)

_TICKER_RE = re.compile(r"\b([A-Z]{1,5})\b")
_COMMON_WORDS = {
    "I", "A", "THE", "IS", "IT", "TO", "OF", "AND", "OR", "MY", "DO", "ME",
    "WHAT", "HOW", "WHY", "BUY", "SELL", "NOW", "USD", "AI",
}

_INTENT_KEYWORDS = {
    Intent.PREDICTION: ("predict", "forecast", "will it", "outlook", "next week", "expect"),
    Intent.ANALYSIS: ("analy", "rsi", "macd", "trend", "indicator", "technical", "moving average"),
    Intent.NEWS: ("news", "headline", "happening", "why did", "announce"),
    Intent.PRICE: ("price", "quote", "trading at", "how much", "worth"),
}


class Orchestrator:
    def __init__(self) -> None:
        self.scraping = ScrapingAgent()
        self.analysis = AnalysisAgent()
        self.prediction = PredictionAgent()
        self.qa = QAAgent()

    # ------------------------------------------------------------------ #
    def detect_intent(self, message: str) -> Intent:
        low = message.lower()
        for intent, kws in _INTENT_KEYWORDS.items():
            if any(k in low for k in kws):
                return intent
        return Intent.GENERAL

    def extract_symbol(self, req: QueryRequest) -> str | None:
        if req.symbol:
            return req.symbol.upper().strip()
        # Cashtag style ($AAPL) wins outright.
        cashtag = re.search(r"\$([A-Za-z]{1,5})", req.message)
        if cashtag:
            return cashtag.group(1).upper()
        for token in _TICKER_RE.findall(req.message):
            if token not in _COMMON_WORDS:
                return token
        return None

    # ------------------------------------------------------------------ #
    def handle(self, req: QueryRequest) -> QueryResponse:
        intent = self.detect_intent(req.message)
        symbol = self.extract_symbol(req)
        trace: list[AgentTrace] = []
        sources: set[str] = set()

        if symbol is None:
            # No ticker -> answer generally with the Q&A agent, no data fetch.
            answer, qa_trace = self.qa.run(
                message=req.message, grounding={}, history=req.history
            )
            trace.append(qa_trace)
            return QueryResponse(
                answer=answer or "Please specify a ticker symbol (e.g. AAPL).",
                intent=intent,
                trace=trace,
            )

        need_history = intent in (Intent.ANALYSIS, Intent.PREDICTION)
        need_news = intent in (Intent.NEWS, Intent.GENERAL)

        # --- Scraping (parallel internal fetches) --- #
        scraped, scrape_trace = self.scraping.run(
            symbol=symbol,
            need_quote=True,
            need_history=need_history,
            need_news=need_news,
        )
        trace.append(scrape_trace)
        scraped = scraped or {}

        quote = scraped.get("quote")
        history = scraped.get("history") or []
        news = scraped.get("news") or []
        if quote:
            sources.add(quote.source)
        if news:
            sources.update({n.source for n in news})

        grounding: dict = {}
        if quote:
            grounding["quote"] = quote
        if news:
            grounding["news"] = news

        indicators = None
        prediction = None

        # --- Analysis then Prediction (sequential dependency) --- #
        if need_history and history:
            indicators, an_trace = self.analysis.run(history=history)
            trace.append(an_trace)
            if indicators:
                grounding["indicators"] = indicators
                sources.add("computed_indicators")

            if intent == Intent.PREDICTION:
                prediction, pr_trace = self.prediction.run(
                    symbol=symbol, history=history, indicators=indicators
                )
                trace.append(pr_trace)
                if prediction:
                    grounding["prediction"] = prediction

        # --- Q&A composition (always last) --- #
        answer, qa_trace = self.qa.run(
            message=req.message, grounding=grounding, history=req.history
        )
        trace.append(qa_trace)

        return QueryResponse(
            answer=answer or "I wasn't able to compose an answer.",
            intent=intent,
            symbol=symbol,
            quote=quote,
            indicators=indicators,
            prediction=prediction,
            news=news,
            sources=sorted(sources),
            trace=trace,
        )
