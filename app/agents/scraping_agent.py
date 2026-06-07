"""Scraping agent — owns all external data acquisition.

It is the only agent that talks to the data-source layer, so quote/history/news
fetching (and their fallback behaviour) is centralised here. The three fetches
are independent, so they are issued concurrently via a thread pool to minimise
wall-clock latency. Other agents work purely on the structured data it returns.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.agents.base import BaseAgent
from app.data_sources import market_data, news


class ScrapingAgent(BaseAgent):
    name = "scraping"

    def _run(
        self,
        symbol: str,
        need_quote: bool = True,
        need_history: bool = False,
        need_news: bool = False,
        history_days: int = 60,
    ) -> dict:
        jobs: dict = {}
        if need_quote:
            jobs["quote"] = lambda: market_data.get_quote(symbol)
        if need_history:
            jobs["history"] = lambda: market_data.get_history(symbol, days=history_days)
        if need_news:
            jobs["news"] = lambda: news.get_news(symbol)

        out: dict = {}
        if not jobs:
            return out

        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = {pool.submit(fn): key for key, fn in jobs.items()}
            for fut in futures:
                key = futures[fut]
                try:
                    out[key] = fut.result()
                except Exception:  # noqa: BLE001 - news/history are non-fatal
                    if key == "quote":
                        raise  # a missing quote is fatal; bubble it up
                    out[key] = []
        return out
