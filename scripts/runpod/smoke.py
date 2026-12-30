#!/usr/bin/env python3
"""Phase 3 acceptance smoke suite. Runs against a live gateway.

Collects evidence for AC-2.1/2.7 (health, ready, auth), AC-1.4
(/v1/completions), streaming pass-through and error normalization on a real
deployment. Writes JSON results (gitignored) for transcription into the
Phase 3 report.

All HTTP clients use ``trust_env=False`` so ambient proxy variables (RunPod
sets HTTP(S)_PROXY in pods) can never intercept localhost traffic.

Usage:
  python scripts/runpod/smoke.py --base-url http://127.0.0.1:8001 \
      --api-key vllm_live_... [--probe-key vllm_live_... --rate-limit-probe 4]
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import httpx


def _json(response: httpx.Response) -> dict:
    """Parse a response body as JSON defensively (proxy pages return HTML)."""

    try:
        data = response.json()
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 - any non-JSON body becomes {}
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.environ.get("GATEWAY_BASE_URL", "http://127.0.0.1:8001"))
    parser.add_argument("--api-key", default=os.environ.get("GATEWAY_API_KEY", ""))
    parser.add_argument("--model", default="qwen2.5-7b-instruct")
    parser.add_argument("--probe-key", default=None, help="low-RPM key used by the 429 probe")
    parser.add_argument("--rate-limit-probe", type=int, default=0, help="fire N rapid requests, expect a 429")
    parser.add_argument("--out", default="benchmarks/results/phase3-smoke.json")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {args.api_key}"} if args.api_key else {}
    results: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append({"check": name, "pass": bool(ok), "detail": detail[:300]})
        marker = "PASS" if ok else "FAIL"
        print(f"{marker:4} {name}" + (f" - {detail[:120]}" if detail else ""))

    with httpx.Client(timeout=60.0, trust_env=False) as client:
        # 1. /health (AC-2.7)
        try:
            r = client.get(f"{base}/health")
            check("health", r.status_code == 200 and _json(r).get("status") == "ok", f"status={r.status_code}")
        except Exception as exc:  # noqa: BLE001 - report any failure
            check("health", False, repr(exc))

        # 2. /ready reflects the upstream (AC-2.7)
        try:
            r = client.get(f"{base}/ready")
            check("ready_upstream", r.status_code == 200 and _json(r).get("status") == "ready", f"status={r.status_code} body={r.text[:80]}")
        except Exception as exc:  # noqa: BLE001
            check("ready_upstream", False, repr(exc))

        # 3. /v1/models with key
        try:
            r = client.get(f"{base}/v1/models", headers=headers)
            ids = [m.get("id") for m in _json(r).get("data", [])] if r.status_code == 200 else []
            check("models_allowlist", args.model in ids, f"status={r.status_code} ids={ids}")
        except Exception as exc:  # noqa: BLE001
            check("models_allowlist", False, repr(exc))

        # 4. chat completion, non-streaming
        try:
            r = client.post(
                f"{base}/v1/chat/completions",
                headers=headers,
                json={"model": args.model, "messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 16},
            )
            body = _json(r)
            finish = (body.get("choices") or [{}])[0].get("finish_reason")
            total_tokens = (body.get("usage") or {}).get("total_tokens", 0)
            check(
                "chat_non_streaming",
                r.status_code == 200 and finish == "stop" and total_tokens > 0,
                f"status={r.status_code} finish={finish} total_tokens={total_tokens}",
            )
        except Exception as exc:  # noqa: BLE001
            check("chat_non_streaming", False, repr(exc))

        # 5. /v1/completions (AC-1.4 - not exercised in Phase 1)
        try:
            r = client.post(
                f"{base}/v1/completions",
                headers=headers,
                json={"model": args.model, "prompt": "Say OK", "max_tokens": 8},
            )
            text = (_json(r).get("choices") or [{}])[0].get("text") if r.status_code == 200 else ""
            check("text_completions_ac14", r.status_code == 200 and bool(text), f"status={r.status_code} text={text!r}")
        except Exception as exc:  # noqa: BLE001
            check("text_completions_ac14", False, repr(exc))

        # 6. streaming pass-through (SSE + [DONE])
        start = time.perf_counter()
        first_chunk_s = None
        done = False
        ctype = ""
        try:
            with client.stream(
                "POST",
                f"{base}/v1/chat/completions",
                headers=headers,
                json={
                    "model": args.model,
                    "messages": [{"role": "user", "content": "Count to three"}],
                    "max_tokens": 32,
                    "stream": True,
                },
            ) as r:
                ctype = r.headers.get("content-type", "")
                for line in r.iter_lines():
                    if first_chunk_s is None and line.startswith("data:"):
                        first_chunk_s = round(time.perf_counter() - start, 3)
                    if line.strip() == "data: [DONE]":
                        done = True
            check("chat_streaming", ctype.startswith("text/event-stream") and done, f"ctype={ctype} done={done} first_chunk_s={first_chunk_s}")
        except Exception as exc:  # noqa: BLE001
            check("chat_streaming", False, repr(exc))

        # 7. unauthorized request -> 401 (AC-2.1)
        try:
            r = client.post(
                f"{base}/v1/chat/completions",
                json={"model": args.model, "messages": [{"role": "user", "content": "hi"}]},
            )
            code = _json(r).get("error", {}).get("code") if r.status_code != 200 else None
            check("auth_401", r.status_code == 401 and code == "unauthorized", f"status={r.status_code} code={code}")
        except Exception as exc:  # noqa: BLE001
            check("auth_401", False, repr(exc))

        # 8. model outside allowlist -> 400
        try:
            r = client.post(
                f"{base}/v1/chat/completions",
                headers=headers,
                json={"model": "gpt-4", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 8},
            )
            code = _json(r).get("error", {}).get("code") if r.status_code != 200 else None
            check("model_not_allowed_400", r.status_code == 400 and code == "model_not_allowed", f"status={r.status_code} code={code}")
        except Exception as exc:  # noqa: BLE001
            check("model_not_allowed_400", False, repr(exc))

        # 9. optional rate-limit probe -> 429 + Retry-After (AC-2.3)
        if args.rate_limit_probe > 0:
            try:
                probe_headers = {"Authorization": f"Bearer {args.probe_key or args.api_key}"}
                got429 = None
                for _ in range(args.rate_limit_probe):
                    rr = client.post(
                        f"{base}/v1/chat/completions",
                        headers=probe_headers,
                        json={"model": args.model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 8},
                    )
                    if rr.status_code == 429:
                        got429 = rr
                        break
                ok = got429 is not None and "Retry-After" in got429.headers
                check("rate_limit_429", ok, "429 + Retry-After" if got429 else f"no 429 within {args.rate_limit_probe} requests")
            except Exception as exc:  # noqa: BLE001
                check("rate_limit_429", False, repr(exc))

    passed = sum(1 for item in results if item["pass"])
    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "base_url": base,
        "model": args.model,
        "passed": passed,
        "failed": len(results) - passed,
        "total": len(results),
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\n{passed}/{len(results)} checks passed -> {out}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
