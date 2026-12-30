#!/usr/bin/env python3
"""Measure gateway proxy-hop overhead: via-gateway vs direct-to-vLLM latency.

Short non-streaming chat completions against both endpoints; reports
median/p95/mean per endpoint and the delta. Run on the GPU pod (Phase 3);
CPU-sandbox numbers validate the script only, they are NOT production
evidence.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from pathlib import Path

import httpx


def percentile(sorted_vals: list[float], pct: float) -> float:
    idx = max(0, min(len(sorted_vals) - 1, math.ceil(pct / 100 * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def run_set(label: str, url: str, headers: dict, payload: dict, n: int) -> dict:
    latencies: list[float] = []
    codes: list[int] = []
    with httpx.Client(timeout=60.0, trust_env=False) as client:
        for _ in range(n):
            start = time.perf_counter()
            try:
                r = client.post(url, headers=headers, json=payload)
                codes.append(r.status_code)
            except Exception:  # noqa: BLE001 - count as a failed sample
                codes.append(0)
            latencies.append((time.perf_counter() - start) * 1000.0)
    latencies.sort()
    return {
        "endpoint": label,
        "url": url,
        "requests": n,
        "ok": sum(1 for c in codes if c == 200),
        "median_ms": round(statistics.median(latencies), 2),
        "p95_ms": round(percentile(latencies, 95.0), 2),
        "mean_ms": round(statistics.fmean(latencies), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://127.0.0.1:8001")
    parser.add_argument("--direct", default="http://127.0.0.1:8000")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--model", default="qwen2.5-7b-instruct")
    parser.add_argument("--requests", type=int, default=20)
    parser.add_argument("--max-tokens", type=int, default=16)
    parser.add_argument("--out", default="benchmarks/results/phase3-overhead.json")
    args = parser.parse_args()

    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": "Say OK"}],
        "max_tokens": args.max_tokens,
    }
    gateway_headers = {"Authorization": f"Bearer {args.api_key}"} if args.api_key else {}

    gateway = run_set("gateway", args.gateway.rstrip("/") + "/v1/chat/completions", gateway_headers, payload, args.requests)
    direct = run_set("direct-vllm", args.direct.rstrip("/") + "/v1/chat/completions", {}, payload, args.requests)
    delta = round(gateway["median_ms"] - direct["median_ms"], 2)

    print(f"{'endpoint':12} {'n':>4} {'ok':>4} {'median_ms':>10} {'p95_ms':>8} {'mean_ms':>8}")
    for row in (gateway, direct):
        print(f"{row['endpoint']:12} {row['requests']:>4} {row['ok']:>4} {row['median_ms']:>10} {row['p95_ms']:>8} {row['mean_ms']:>8}")
    print(f"\nproxy-hop overhead (median delta): {delta} ms")

    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "requests": args.requests,
        "max_tokens": args.max_tokens,
        "gateway": gateway,
        "direct": direct,
        "overhead_median_ms": delta,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"saved -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
