"""Base class giving every agent uniform timing + structured tracing."""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from app.schemas import AgentTrace


class BaseAgent(ABC):
    name: str = "base"

    @abstractmethod
    def _run(self, **kwargs: Any) -> Any:  # implemented by subclasses
        ...

    def run(self, **kwargs: Any) -> tuple[Any, AgentTrace]:
        """Execute the agent, returning (result, trace).

        Exceptions are caught and surfaced in the trace so the orchestrator can
        degrade gracefully instead of failing the whole request.
        """
        start = time.perf_counter()
        try:
            result = self._run(**kwargs)
            trace = AgentTrace(
                agent=self.name,
                ok=True,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
            )
            return result, trace
        except Exception as exc:  # noqa: BLE001
            trace = AgentTrace(
                agent=self.name,
                ok=False,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                detail=str(exc),
            )
            return None, trace
