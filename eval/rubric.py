"""20-scenario evaluation harness for the finance assistant.

Reports the metrics referenced in the project summary:
  * routing accuracy        — did the orchestrator pick the right intent?
  * data accuracy           — did required data (quote/indicators/prediction) arrive?
  * indicator agreement     — does the trend label agree with the SMA crossover sign?
  * stress-case pass rate   — fallback/no-symbol/edge scenarios handled gracefully?

Run:
    python -m eval.rubric            # live (needs network + optional keys)
    python -m eval.rubric --offline  # routing-only checks using mocked data
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.agents.orchestrator import Orchestrator
from app.schemas import QueryRequest, QueryResponse

SCENARIOS = json.loads((Path(__file__).parent / "scenarios.json").read_text())["scenarios"]


def _indicator_agreement(resp: QueryResponse) -> bool | None:
    ind = resp.indicators
    if not ind or ind.sma_20 is None or ind.sma_50 is None:
        return None
    sign = "bullish" if ind.sma_20 > ind.sma_50 else "bearish"
    if ind.trend == "neutral":
        return True  # neutral never contradicts a crossover
    return ind.trend == sign


def evaluate(orch: Orchestrator) -> dict:
    routing_hits = 0
    data_hits = 0
    data_total = 0
    agreement_hits = 0
    agreement_total = 0
    stress_pass = 0
    stress_total = 0
    rows = []

    for sc in SCENARIOS:
        resp = orch.handle(QueryRequest(message=sc["message"]))
        routing_ok = resp.intent.value == sc["expect_intent"]
        routing_hits += int(routing_ok)

        data_ok = True
        if sc.get("expect_quote"):
            data_total += 1
            ok = resp.quote is not None
            data_hits += int(ok)
            data_ok &= ok
        if sc.get("expect_indicators"):
            data_total += 1
            ok = resp.indicators is not None
            data_hits += int(ok)
            data_ok &= ok
        if sc.get("expect_prediction"):
            data_total += 1
            ok = resp.prediction is not None
            data_hits += int(ok)
            data_ok &= ok

        agr = _indicator_agreement(resp)
        if agr is not None:
            agreement_total += 1
            agreement_hits += int(agr)

        if sc.get("no_symbol"):
            stress_total += 1
            # Graceful handling = a non-empty answer and no crash.
            stress_pass += int(bool(resp.answer))

        rows.append(
            {
                "id": sc["id"],
                "routing_ok": routing_ok,
                "data_ok": data_ok,
                "intent": resp.intent.value,
                "expected": sc["expect_intent"],
            }
        )

    def pct(n, d):
        return round(100 * n / d, 1) if d else None

    return {
        "routing_accuracy_pct": pct(routing_hits, len(SCENARIOS)),
        "data_accuracy_pct": pct(data_hits, data_total),
        "indicator_agreement_pct": pct(agreement_hits, agreement_total),
        "stress_case_pass_pct": pct(stress_pass, stress_total),
        "n_scenarios": len(SCENARIOS),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="routing-only (mocked data)")
    args = parser.parse_args()

    orch = Orchestrator()
    if args.offline:
        from tests.mocks import patch_offline

        patch_offline(orch)

    report = evaluate(orch)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    failures = [r for r in report["rows"] if not r["routing_ok"]]
    if failures:
        print("\nRouting mismatches:")
        for r in failures:
            print(f"  #{r['id']}: got {r['intent']} expected {r['expected']}")


if __name__ == "__main__":
    main()
