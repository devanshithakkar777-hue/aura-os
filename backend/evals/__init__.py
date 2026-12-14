"""Eval history for the dashboard: every eval run records metrics here, so "better" is measured over time.

    from backend.evals import EvalStore
    ev = container.evals
    ev.record("research", "citation_precision", 1.0, n=20, label="laptop live")
    ev.register_provider("market_forecast", fn)   # fn() -> list[dict(metric, value, n, higher_is_better)]
    ev.dashboard()                                 # latest value, previous value and trend per suite/metric

Built-in suites: answer_quality (scripts/eval_answers.py), research (scripts/eval_research.py), missions
(mission outcomes from the engine). Market's forecast calibration plugs in as a provider."""
from backend.evals.store import EvalStore

__all__ = ["EvalStore"]
