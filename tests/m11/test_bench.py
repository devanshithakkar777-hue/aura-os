from __future__ import annotations

import json

import httpx

from backend.evals.bench import bench, format_report, record


class NoMeter:
    handle = None

    def read(self):
        return None


def _transport(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
    body = "\n".join(json.dumps(c) for c in (
        {"message": {"content": "Hi"}, "done": False},
        {"message": {"content": "!"}, "done": False},
        {"message": {"content": ""}, "done": True, "eval_count": 50, "eval_duration": 1_000_000_000}))
    return httpx.Response(200, text=body)


def test_bench_measures_and_records(container):
    client = httpx.Client(transport=httpx.MockTransport(_transport))
    r = bench("http://127.0.0.1:11434", ["qwen3:8b", "llama9:70b"], client=client, meter=NoMeter())
    m = r["models"]["qwen3:8b"]
    assert m["tokens_per_s"] == 50.0 and m["first_token_ms"] >= 0 and m["joules_per_query"] is None
    assert r["skipped"] == ["llama9:70b"] and len(m["runs"]) == 3
    assert record(container.evals, r) == 2  # no energy without NVML
    assert container.evals.series("speed", "qwen3:8b tokens_per_s")[0]["value"] == 50.0
    assert "not installed, skipped" in format_report(r)
