"""Q&A agent — composes the final natural-language answer with Gemini.

All quantitative facts (price, indicators, prediction, news) are passed in as a
*grounding block*; the model is instructed to answer only from that context and
to refuse to invent numbers. If the Gemini key is absent or the call fails, the
agent falls back to a deterministic template so the API never hard-fails.
"""
from __future__ import annotations

import json
from typing import Any

from app.agents.base import BaseAgent
from app.config import get_settings

settings = get_settings()

_SYSTEM = (
    "You are a careful financial-data assistant. Answer ONLY using the JSON "
    "grounding context provided. Never fabricate prices, indicators, or news. "
    "If a needed value is missing from the context, say so plainly. Always "
    "include the one-line disclaimer that this is informational, not advice. "
    "Be concise (2-5 sentences) and quantitative."
)


class QAAgent(BaseAgent):
    name = "qa"

    def _run(self, message: str, grounding: dict[str, Any], history: list[dict]) -> str:
        context_json = json.dumps(_jsonable(grounding), default=str, indent=2)
        try:
            return self._gemini_answer(message, context_json, history)
        except Exception:  # noqa: BLE001 - never hard-fail the user request
            return self._fallback_answer(message, grounding)

    # ------------------------------------------------------------------ #
    def _gemini_answer(self, message: str, context_json: str, history: list[dict]) -> str:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY not configured")
        # Imported lazily so the package isn't required when running offline.
        import google.generativeai as genai

        genai.configure(api_key=settings.gemini_api_key)
        model = genai.GenerativeModel(
            settings.gemini_model, system_instruction=_SYSTEM
        )
        convo = []
        for turn in history[-6:]:
            role = "user" if turn.get("role") == "user" else "model"
            convo.append({"role": role, "parts": [turn.get("content", "")]})
        prompt = (
            f"GROUNDING CONTEXT (authoritative, JSON):\n{context_json}\n\n"
            f"USER QUESTION:\n{message}"
        )
        convo.append({"role": "user", "parts": [prompt]})
        resp = model.generate_content(convo)
        text = (resp.text or "").strip()
        if not text:
            raise RuntimeError("Gemini returned empty text")
        return text

    # ------------------------------------------------------------------ #
    @staticmethod
    def _fallback_answer(message: str, grounding: dict[str, Any]) -> str:
        parts: list[str] = []
        quote = grounding.get("quote")
        if quote is not None:
            parts.append(
                f"{quote.symbol} is trading around ${quote.price:,.2f} "
                f"(source: {quote.source})."
            )
        ind = grounding.get("indicators")
        if ind is not None:
            parts.append(
                f"Technicals: RSI(14)={_fmt(ind.rsi_14)}, "
                f"SMA20={_fmt(ind.sma_20)}, SMA50={_fmt(ind.sma_50)}, "
                f"trend looks {ind.trend}."
            )
        pred = grounding.get("prediction")
        if pred is not None:
            parts.append(
                f"A {pred.horizon_days}-day drift+momentum estimate points "
                f"{pred.direction} ({pred.expected_return_pct:+.2f}%, "
                f"confidence {pred.confidence:.0%})."
            )
        news = grounding.get("news") or []
        if news:
            parts.append(f"Recent headline: \"{news[0].title}\".")
        if not parts:
            parts.append("I couldn't retrieve enough data to answer that right now.")
        parts.append("This is informational only, not investment advice.")
        return " ".join(parts)


def _fmt(v) -> str:
    return f"{v:.2f}" if isinstance(v, (int, float)) else "n/a"


def _jsonable(grounding: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in grounding.items():
        if hasattr(v, "model_dump"):
            out[k] = v.model_dump()
        elif isinstance(v, list):
            out[k] = [i.model_dump() if hasattr(i, "model_dump") else i for i in v]
        else:
            out[k] = v
    return out
