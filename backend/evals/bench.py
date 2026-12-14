"""Speed and energy benchmark for local models (idea from OpenJarvis, approved 9 Dec).

python -m backend --bench [--models qwen3:8b,qwen2.5-coder:7b] [--json bench.json]

For each installed Ollama model: first-token latency, generation speed (tokens/s from Ollama's
own counters) and, on NVIDIA GPUs with pynvml, GPU energy per query (NVML total-energy counter).
Uses only models already installed: it never downloads one. Results go to the eval dashboard
(suite "speed") so the trend shows over time."""
from __future__ import annotations

import json
import statistics
import time
from typing import Any

import httpx

PROMPTS = [
    "In two sentences, what is a balance sheet?",
    "List three tips for focusing while studying.",
    "Write a Python function that returns the n-th Fibonacci number.",
]


class EnergyMeter:
    """GPU energy in joules via NVML; unavailable (None) without an NVIDIA GPU or pynvml."""

    def __init__(self) -> None:
        self.handle = None
        try:
            import pynvml  # type: ignore[import-not-found]
            pynvml.nvmlInit()
            self.nvml = pynvml
            self.handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            self.read()
        except Exception:  # noqa: BLE001
            self.handle = None

    def read(self) -> float | None:
        if self.handle is None:
            return None
        return self.nvml.nvmlDeviceGetTotalEnergyConsumption(self.handle) / 1000.0  # mJ -> J


def run_one(client: httpx.Client, host: str, model: str, prompt: str, meter: EnergyMeter) -> dict[str, Any]:
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": True,
               "think": False, "keep_alive": "5m", "options": {"temperature": 0}}
    e0, t0 = meter.read(), time.perf_counter()
    first = None
    final: dict[str, Any] = {}
    with client.stream("POST", f"{host}/api/chat", json=payload, timeout=300) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            if first is None and (chunk.get("message") or {}).get("content"):
                first = time.perf_counter() - t0
            if chunk.get("done"):
                final = chunk
    total = time.perf_counter() - t0
    e1 = meter.read()
    ev_count, ev_ns = final.get("eval_count") or 0, final.get("eval_duration") or 0
    return {"first_token_ms": round((first if first is not None else total) * 1000, 1),
            "tokens_per_s": round(ev_count / (ev_ns / 1e9), 2) if ev_ns else None,
            "tokens": ev_count, "total_s": round(total, 2),
            "joules": round(e1 - e0, 2) if e0 is not None and e1 is not None else None}


def bench(host: str, models: list[str] | None = None, prompts: list[str] | None = None,
          client: httpx.Client | None = None, meter: EnergyMeter | None = None) -> dict[str, Any]:
    client = client or httpx.Client(trust_env=False)
    meter = meter or EnergyMeter()
    host = host.rstrip("/")
    installed = [m["name"] for m in client.get(f"{host}/api/tags", timeout=5).json().get("models", [])]
    chosen = [m for m in (models or installed) if m in installed]
    out: dict[str, Any] = {"host": host, "installed": installed, "energy": meter.handle is not None, "models": {}}
    for model in chosen:
        run_one(client, host, model, "Say OK.", meter)  # warm-up: loading the model is not the model's speed
        runs = [run_one(client, host, model, p, meter) for p in (prompts or PROMPTS)]
        med = lambda k: (statistics.median(v) if (v := [r[k] for r in runs if r[k] is not None]) else None)  # noqa: E731
        out["models"][model] = {"first_token_ms": med("first_token_ms"), "tokens_per_s": med("tokens_per_s"),
                                "joules_per_query": med("joules"), "runs": runs}
    out["skipped"] = [m for m in (models or []) if m not in installed]
    return out


def record(evals: Any, result: dict[str, Any]) -> int:
    n = 0
    for model, r in result["models"].items():
        for metric, better in (("first_token_ms", False), ("tokens_per_s", True), ("joules_per_query", False)):
            if r.get(metric) is not None:
                evals.record("speed", f"{model} {metric}", r[metric], n=len(r["runs"]), label=model,
                             higher_is_better=better, detail={"host": result["host"]})
                n += 1
    return n


def format_report(result: dict[str, Any]) -> str:
    lines = [f"AURA speed benchmark ({result['host']}); GPU energy: {'yes' if result['energy'] else 'not available'}"]
    if not result["models"]:
        lines.append("No installed models to test. Nothing was downloaded.")
    for model, r in result["models"].items():
        j = f", {r['joules_per_query']} J/query" if r["joules_per_query"] is not None else ""
        lines.append(f"  {model}: first token {r['first_token_ms']} ms, {r['tokens_per_s']} tokens/s{j}")
    for m in result.get("skipped", []):
        lines.append(f"  {m}: not installed, skipped")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    from backend.config.settings import get_settings
    settings = get_settings()
    models = None
    if "--models" in argv:
        i = argv.index("--models")
        models = [m.strip() for m in (argv[i + 1] if i + 1 < len(argv) else "").split(",") if m.strip()]
    try:
        result = bench(settings.ollama_host, models)
    except httpx.HTTPError as exc:
        print(f"Ollama is not reachable at {settings.ollama_host}: {exc}")
        return 1
    print(format_report(result))
    if "--json" in argv:
        i = argv.index("--json")
        path = argv[i + 1] if i + 1 < len(argv) else "aura-bench.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
    from backend.api.deps import build_container
    ct = build_container(settings)
    print(f"Recorded {record(ct.evals, result)} results to the eval dashboard (suite: speed).")
    return 0
