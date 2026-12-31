#!/usr/bin/env python3
"""Phase 5 benchmark suite - performance engineering on the real pod.

Measures TTFT, TPOT (estimate), P50/P95/P99 latency, aggregate throughput,
exact-token throughput (non-streaming), and error rate across a concurrency
ramp. Runs against the GATEWAY (the production path). Every number in the
report is derived from these measurements - nothing is estimated on paper.

Streaming token counts: vLLM emits roughly one content chunk per output
token, so chunk count is recorded as `est_tokens` and labeled an estimate.
Exact tokens come from `usage.completion_tokens` in non-streaming scenarios.

Usage (operator, on the pod):
    set -a; . /workspace/gateway.env; set +a   # ADMIN key for the suite
    /root/gateway-venv/bin/python /workspace/production-vllm/benchmarks/run_suite.py \
        --base http://127.0.0.1:8002 --model qwen2.5-7b-instruct \
        --tag baseline --out /workspace/results/phase5-bench-baseline.json

The ADMIN key is read from ADMIN_API_KEY and is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

# ---------------------------------------------------------------- prompts

WORDS = (
    "model inference token latency throughput gateway quantization cache "
    "stream request response engine memory bandwidth schedule batch queue "
    "prompt output context attention layer weight tensor kernel server "
    "network protocol metric dashboard alert threshold percentile variance "
    "reliability fallback retry timeout budget margin saturation headroom"
).split()

TOPICS = (
    "photosynthesis", "the Roman aqueducts", "HTTP caching", "tidal energy",
    "bees and pollination", "convex mirrors", "the water cycle",
    "braille printing", "container shipping", "wind turbine wake effects",
)

rng = random.Random(42)  # deterministic prompt corpus


def short_prompt() -> str:
    return f"Explain what {rng.choice(TOPICS)} is in one short paragraph."


def medium_prompt() -> str:
    words = " ".join(rng.choice(WORDS) for _ in range(130))
    return f"Summarize the following notes in two sentences:\n{words}"


def long_prompt() -> str:
    paras = []
    for _ in range(6):
        words = " ".join(rng.choice(WORDS) for _ in range(120))
        paras.append(f"Section: {words}")
    return (
        "You are reviewing technical notes. Give a three-sentence executive "
        "summary of the whole document.\n" + "\n".join(paras)
    )


# ---------------------------------------------------------------- scenarios
# (name, prompt_fn, max_tokens, stream, concurrency levels, requests/level)

SCENARIOS_FULL = [
    ("s1-short-in-short-out", short_prompt, 64, True, [1, 4, 8, 16], 16),
    ("s2-short-in-long-out", short_prompt, 256, True, [1, 4, 8], 12),
    ("s3-medium-in-short-out", medium_prompt, 64, True, [1, 4], 12),
    ("s4-long-in-long-out", long_prompt, 256, True, [1, 4], 8),
    ("s5-throughput-exact", short_prompt, 128, False, [1, 4, 8], 12),
]

SCENARIOS_QUICK = [
    ("s1-short-in-short-out", short_prompt, 64, True, [1, 4], 6),
    ("s2-short-in-long-out", short_prompt, 256, True, [1, 4], 6),
    ("s5-throughput-exact", short_prompt, 128, False, [1, 4], 6),
]


def pct(sorted_vals: list[float], p: float) -> float:
    """Percentile via linear interpolation on a pre-sorted list."""
    if not sorted_vals:
        return float("nan")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


# ------------------------------------------------------------- gpu sampler

class GPUSampler:
    """Polls nvidia-smi every interval; degrades to a no-op without a GPU."""

    def __init__(self, interval_s: float = 2.0) -> None:
        self.interval_s = interval_s
        self.samples: list[tuple[float, float]] = []  # (util %, mem MiB)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.available = False

    def start(self) -> None:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10,
            )
            if out.returncode == 0 and out.stdout.strip():
                self.available = True
        except (OSError, subprocess.SubprocessError):
            self.available = False
        if not self.available:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=10,
                )
                for line in out.stdout.strip().splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) == 2:
                        self.samples.append((float(parts[0]), float(parts[1])))
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
            self._stop.wait(self.interval_s)

    def stop_and_summarize(self) -> dict:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if not self.samples:
            return {"available": False}
        utils = sorted(u for u, _ in self.samples)
        mems = sorted(m for _, m in self.samples)
        return {
            "available": True,
            "samples": len(self.samples),
            "gpu_util_avg_pct": round(statistics.fmean(utils), 1),
            "gpu_util_peak_pct": round(utils[-1], 1),
            "mem_avg_mib": round(statistics.fmean(mems), 1),
            "mem_peak_mib": round(mems[-1], 1),
        }


# ---------------------------------------------------------------- requests

def chat_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def stream_once(client: httpx.Client, base: str, model: str, key: str,
                prompt: str, max_tokens: int) -> dict:
    """One streaming chat completion. Returns TTFT/e2e/chunk-count record."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": True,
    }
    rec: dict = {"mode": "stream", "status": None, "ttft_ms": None,
                 "e2e_ms": None, "chunks": 0, "finish": None, "error": None}
    t0 = time.perf_counter()
    ttft: float | None = None
    try:
        with client.stream(
            "POST", f"{base}/v1/chat/completions",
            headers=chat_headers(key), json=body,
        ) as resp:
            rec["status"] = resp.status_code
            if resp.status_code != 200:
                rec["error"] = resp.read().decode("utf-8", "replace")[:200]
                rec["e2e_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                return rec
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    obj = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                if ttft is None and choices:
                    ttft = time.perf_counter()
                delta = (choices[0].get("delta") or {}).get("content") if choices else None
                if delta:
                    rec["chunks"] += 1  # ~1 token per chunk (estimate)
                if choices and choices[0].get("finish_reason"):
                    rec["finish"] = choices[0]["finish_reason"]
        rec["ttft_ms"] = round((ttft - t0) * 1000, 2) if ttft else None
        rec["e2e_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    except (httpx.HTTPError, OSError) as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"[:200]
        rec["e2e_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return rec


def exact_once(client: httpx.Client, base: str, model: str, key: str,
               prompt: str, max_tokens: int) -> dict:
    """One non-streaming completion. Exact tokens from usage."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
    }
    rec: dict = {"mode": "exact", "status": None, "ttft_ms": None,
                 "e2e_ms": None, "exact_tokens": None, "finish": None,
                 "error": None}
    t0 = time.perf_counter()
    try:
        resp = client.post(
            f"{base}/v1/chat/completions",
            headers=chat_headers(key), json=body,
        )
        rec["status"] = resp.status_code
        rec["e2e_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if resp.status_code != 200:
            rec["error"] = resp.text[:200]
            return rec
        obj = resp.json()
        usage = obj.get("usage") or {}
        rec["exact_tokens"] = usage.get("completion_tokens")
        if obj.get("choices"):
            rec["finish"] = obj["choices"][0].get("finish_reason")
    except (httpx.HTTPError, OSError) as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"[:200]
        rec["e2e_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return rec


def run_level(client: httpx.Client, base: str, model: str, key: str,
              prompt_fn, max_tokens: int, stream: bool, level: int,
              n_requests: int) -> tuple[list[dict], float]:
    """Fire n_requests at the given concurrency; return records + wall time."""
    fn = stream_once if stream else exact_once
    records: list[dict] = []
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=level) as pool:
        futures = [
            pool.submit(fn, client, base, model, key, prompt_fn(), max_tokens)
            for _ in range(n_requests)
        ]
        for fut in futures:
            records.append(fut.result())
    wall = time.perf_counter() - t0
    for i, rec in enumerate(records):
        rec["index"] = i
    return records, wall


# ---------------------------------------------------------------- summary

def summarize(records: list[dict], wall: float, stream: bool) -> dict:
    ok = [r for r in records if r["status"] == 200]
    failed = [r for r in records if r["status"] != 200]
    errors = len(failed)
    out: dict = {
        "requests": len(records),
        "errors": errors,
        "error_rate_pct": round(errors / len(records) * 100, 2) if records else 0.0,
        "errors_by_kind": {},
    }
    for r in failed:
        if r["status"] is None:
            kind = "connect_error"
        else:
            kind = f"http_{r['status']}"
        out["errors_by_kind"][kind] = out["errors_by_kind"].get(kind, 0) + 1
    if failed:
        samples = [r.get("error") for r in failed if r.get("error")]
        if samples:
            out["error_sample"] = samples[0][:120]
    if not ok:
        return out
    e2e = sorted(r["e2e_ms"] for r in ok if r["e2e_ms"] is not None)
    out["e2e_ms_p50"] = round(pct(e2e, 50), 2)
    out["e2e_ms_p95"] = round(pct(e2e, 95), 2)
    out["e2e_ms_p99"] = round(pct(e2e, 99), 2)
    if stream:
        ttfts = sorted(r["ttft_ms"] for r in ok if r["ttft_ms"] is not None)
        if ttfts:
            out["ttft_ms_p50"] = round(pct(ttfts, 50), 2)
            out["ttft_ms_p95"] = round(pct(ttfts, 95), 2)
        tpots = []
        for r in ok:
            if r["ttft_ms"] is not None and (r.get("chunks") or 0) >= 2:
                gen_ms = r["e2e_ms"] - r["ttft_ms"]
                tpots.append(gen_ms / (r["chunks"] - 1))
        if tpots:
            tpots.sort()
            out["tpot_ms_median_est"] = round(pct(tpots, 50), 2)
        tokens = sum(r.get("chunks") or 0 for r in ok)
        out["output_tokens_est"] = tokens
        out["agg_tok_per_s_est"] = round(tokens / wall, 2) if wall > 0 else None
    else:
        exact = [r["exact_tokens"] for r in ok if r.get("exact_tokens")]
        tokens = sum(exact)
        out["output_tokens_exact"] = tokens
        out["agg_tok_per_s_exact"] = round(tokens / wall, 2) if wall > 0 else None
        if exact:
            per_req = sorted(
                r["e2e_ms"] / r["exact_tokens"]
                for r in ok if r.get("exact_tokens")
            )
            out["per_req_tok_per_s_median"] = round(1000 / pct(per_req, 50), 2)
    return out


# ------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 5 benchmark suite")
    ap.add_argument("--base", required=True, help="gateway base URL")
    ap.add_argument("--model", default="qwen2.5-7b-instruct")
    ap.add_argument("--tag", default="run", help="label for this run")
    ap.add_argument("--out", required=True, help="JSON output path")
    ap.add_argument("--quick", action="store_true", help="small fast run")
    args = ap.parse_args()

    key = os.environ.get("ADMIN_API_KEY", "")
    if not key:
        print("ERROR: ADMIN_API_KEY not set. Run: set -a; . /workspace/gateway.env; set +a",
              file=sys.stderr)
        return 2

    scenarios = SCENARIOS_QUICK if args.quick else SCENARIOS_FULL
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"== Phase 5 benchmark suite | tag={args.tag} ==")
    print(f"base={args.base} model={args.model} quick={args.quick}")
    print(f"started {datetime.now(timezone.utc).isoformat()}")

    client = httpx.Client(
        trust_env=False,  # never route 127.0.0.1 through a proxy (RUNBOOK)
        timeout=httpx.Timeout(connect=5.0, read=180.0, write=10.0, pool=10.0),
    )
    gpu = GPUSampler()
    gpu.start()

    results: list[dict] = []
    all_records: list[dict] = []
    try:
        for name, prompt_fn, max_tokens, stream, levels, n_req in scenarios:
            for level in levels:
                label = f"{name} conc={level} n={n_req}"
                print(f"-- {label} ...", flush=True)
                records, wall = run_level(
                    client, args.base, args.model, key,
                    prompt_fn, max_tokens, stream, level, n_req,
                )
                for rec in records:
                    rec["scenario"] = name
                    rec["concurrency"] = level
                all_records.extend(records)
                summary = summarize(records, wall, stream)
                summary.update({
                    "scenario": name, "concurrency": level,
                    "requests_per_level": n_req, "max_tokens": max_tokens,
                    "stream": stream, "wall_s": round(wall, 2),
                })
                results.append(summary)
                print(f"   {json.dumps(summary, sort_keys=True)}")
    finally:
        gpu_summary = gpu.stop_and_summarize()
        client.close()

    report = {
        "tag": args.tag,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "base": args.base,
        "model": args.model,
        "quick": args.quick,
        "gpu": gpu_summary,
        "summary": results,
        "note_stream_tokens": "stream scenarios count SSE content chunks; "
                              "vLLM emits ~1 chunk per token (estimate). "
                              "s5 is non-streaming with exact usage counts.",
    }
    out_path.write_text(json.dumps(report, indent=2))
    records_path = out_path.with_name(out_path.stem + "-records.json")
    records_path.write_text(json.dumps(all_records, indent=2))
    print(f"saved -> {out_path}")
    print(f"records -> {records_path}")
    print(f"gpu: {json.dumps(gpu_summary)}")
    print("DONE.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
