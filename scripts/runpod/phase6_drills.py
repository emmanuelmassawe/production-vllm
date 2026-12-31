#!/usr/bin/env python3
"""Phase 6 security & reliability drills - run ON the pod against the live stack.

Produces JSON evidence at /workspace/results/phase6-drills-<tag>.json (default
tag: UTC timestamp, so re-runs never overwrite earlier evidence). Every probe
records the observed behavior; nothing is assumed. Designed for the Phase 3
runbook layout (gateway :8002, vLLM :8000, venvs in /root).

Drills:
  security:  missing auth, bad key, revoked key, oversized prompt, disallowed
             model, CORS deny
  reliability: rate-limit storm (rpm=2 probe key), upstream-down behavior
             (vLLM killed -> gateway 5xx), rollback dry-run (pip --dry-run
             vllm==0.35.0), GPU-OOM accepted-in-writing (not forced)

Upstream-down drill KILLS the vLLM process. Restore afterwards with
`bash /workspace/bootstrap.sh` (warm, ~2-3 min). The script refuses to run
the destructive drill unless --allow-destructive is passed.

Key-revocation mechanics (verified 2026-12-31): `gateway-keys create` prints
the secret plus an `id=<key_id>` metadata line; `gateway-keys revoke <key_id>`
takes that id. The list output only shows a 12-char prefix (KEY_PREFIX_LEN),
so the id must be captured at mint time - matching on longer strings fails
silently (the original drill bug).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

GATEWAY_VENV = "/root/gateway-venv/bin"


def headers(key: str | None) -> dict:
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


def chat_body(model="qwen2.5-7b-instruct", prompt="Say OK.", max_tokens=8,
              stream=False) -> dict:
    return {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": stream,
    }


def mint_key(name: str, rpm: int | None = None) -> tuple[str | None, str | None]:
    """Create a key; return (secret, key_id) parsed from the CLI output."""
    cmd = [f"{GATEWAY_VENV}/gateway-keys", "create", "--name", name]
    if rpm:
        cmd += ["--rpm", str(rpm)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        secret = None
        key_id = None
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.startswith("vllm_live_"):
                secret = line
            elif line.startswith("id="):
                key_id = line.split()[0][len("id="):]
        return secret, key_id
    except (OSError, subprocess.SubprocessError):
        return None, None


def revoke_key_by_id(key_id: str) -> bool:
    try:
        out = subprocess.run(
            [f"{GATEWAY_VENV}/gateway-keys", "revoke", key_id],
            capture_output=True, text=True, timeout=30,
        )
        return out.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def record(name: str, **fields) -> dict:
    rec = {"name": name, **fields}
    print(f"  {json.dumps(rec, sort_keys=True)}")
    return rec


def security_drills(client: httpx.Client, base: str) -> list[dict]:
    out = []
    print("== security drills ==")

    r = client.post(f"{base}/v1/chat/completions", json=chat_body())
    out.append(record("auth_missing", expect=401, status=r.status_code,
                      pass_=r.status_code == 401,
                      body=r.text[:120]))

    r = client.post(f"{base}/v1/chat/completions",
                    headers=headers("vllm_live_notarealkey0000000000000000"),
                    json=chat_body())
    out.append(record("auth_bad_key", expect=401, status=r.status_code,
                      pass_=r.status_code == 401, body=r.text[:120]))

    key, key_id = mint_key("phase6-revoke-me")
    if key and key_id and revoke_key_by_id(key_id):
        r = client.post(f"{base}/v1/chat/completions",
                        headers=headers(key), json=chat_body())
        out.append(record("revoked_key_rejected", expect=401, key_id=key_id,
                          status=r.status_code, pass_=r.status_code == 401,
                          body=r.text[:120]))
    else:
        out.append(record("revoked_key_rejected", pass_=False,
                          error="could not mint/revoke a key via CLI",
                          got_key=bool(key), got_id=bool(key_id)))

    big = "word " * 40_000  # 40k chars > 30k limit, ~10k est tokens > 8k
    r = client.post(f"{base}/v1/chat/completions",
                    headers=headers(os.environ["DRILL_KEY"]),
                    json=chat_body(prompt=big))
    out.append(record("oversized_prompt_rejected", expect=400, status=r.status_code,
                      pass_=r.status_code == 400, body=r.text[:160]))

    r = client.post(f"{base}/v1/chat/completions",
                    headers=headers(os.environ["DRILL_KEY"]),
                    json=chat_body(model="gpt-4"))
    out.append(record("disallowed_model_rejected", expect=400, status=r.status_code,
                      pass_=r.status_code == 400, body=r.text[:120]))

    r = client.get(f"{base}/health", headers={"Origin": "https://evil.example"})
    acao = r.headers.get("access-control-allow-origin")
    out.append(record("cors_deny_unknown_origin", expect="no ACAO header",
                      acao=acao, pass_=acao is None))

    return out


def reliability_drills(client: httpx.Client, base: str,
                       allow_destructive: bool) -> list[dict]:
    out = []
    print("== reliability drills ==")

    probe, _ = mint_key("phase6-probe-rpm2", rpm=2)
    codes = []
    if probe:
        for _ in range(6):
            r = client.post(f"{base}/v1/chat/completions",
                            headers=headers(probe), json=chat_body())
            codes.append(r.status_code)
            if r.status_code == 429:
                out.append(record("rate_limit_429_retry_after",
                                  retry_after=r.headers.get("retry-after"),
                                  pass_=r.headers.get("retry-after") is not None))
                break
        n_ok = codes.count(200)
        out.append(record("rate_limit_storm", codes=codes,
                          pass_=429 in codes and n_ok < 6))

    if allow_destructive:
        print("  killing vLLM (destructive drill; restore with bootstrap afterwards)")
        subprocess.run(["pkill", "-9", "-f", "vllm serve"], capture_output=True)
        subprocess.run(["pkill", "-9", "-f", "EngineCore"], capture_output=True)
        time.sleep(5)
        r = client.post(f"{base}/v1/chat/completions",
                        headers=headers(os.environ["DRILL_KEY"]), json=chat_body())
        out.append(record("upstream_down_5xx", expect_5xx=True,
                          status=r.status_code, pass_=500 <= r.status_code < 600,
                          body=r.text[:160]))
        h = client.get(f"{base}/health")
        out.append(record("health_during_outage", status=h.status_code,
                          note="/health is gateway liveness; /ready checks upstream",
                          body=h.text[:160]))
    else:
        out.append(record("upstream_down_5xx", skipped=True,
                          reason="destructive drills disabled - run with "
                                 "--allow-destructive to include"))

    try:
        dry = subprocess.run(
            ["/root/vllm-venv/bin/pip", "install", "--dry-run", "--no-deps",
             "vllm==0.35.0"],
            capture_output=True, text=True, timeout=120,
        )
        tail = (dry.stdout + dry.stderr).strip().splitlines()
        out.append(record("rollback_dry_run_vllm_0350", exit=dry.returncode,
                          pass_=dry.returncode == 0,
                          summary=(tail[-1] if tail else "")[:160]))
    except (OSError, subprocess.SubprocessError) as exc:
        out.append(record("rollback_dry_run_vllm_0350", pass_=False,
                          error=str(exc)[:160]))

    out.append(record("gpu_oom_not_forced", accepted_in_writing=True,
                      mitigation="gmem 0.94 cap + max-num-seqs 8 + "
                                 "max-model-len 8192 bound KV memory; forcing "
                                 "OOM on a shared card is unsafe and deferred"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8002")
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument("--tag", default=None,
                    help="evidence filename tag (default: UTC timestamp)")
    args = ap.parse_args()

    key = os.environ.get("DRILL_KEY", "")
    if not key:
        # self-contained: mint our own admin key (like the Phase 5 pattern)
        key, _ = mint_key("phase6-drill-admin")
        if not key:
            print("ERROR: could not mint a drill key via gateway-keys",
                  file=sys.stderr)
            return 2
    os.environ["DRILL_KEY"] = key

    tag = args.tag or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results = Path(f"/workspace/results/phase6-drills-{tag}.json")

    print(f"== Phase 6 drills | base={args.base} | "
          f"destructive={args.allow_destructive} | tag={tag} ==")
    client = httpx.Client(trust_env=False,
                          timeout=httpx.Timeout(connect=5.0, read=60.0,
                                                write=10.0, pool=10.0))
    security = security_drills(client, args.base)
    reliability = reliability_drills(client, args.base, args.allow_destructive)
    client.close()

    all_recs = security + reliability
    failed = [r for r in all_recs if r.get("pass_") is False]
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "base": args.base,
        "destructive": args.allow_destructive,
        "drills": all_recs,
        "summary": {
            "total": len(all_recs),
            "passed": sum(1 for r in all_recs if r.get("pass_") is True),
            "failed": len(failed),
            "skipped_or_recorded": sum(1 for r in all_recs
                                       if "pass_" not in r or r["pass_"] is None),
        },
    }
    results.parent.mkdir(parents=True, exist_ok=True)
    results.write_text(json.dumps(report, indent=2))
    print(f"saved -> {results}")
    print(f"summary: {json.dumps(report['summary'])}")
    if failed:
        print(f"FAILED drills: {[r['name'] for r in failed]}")
    print("NOTE: if the upstream-down drill ran, restore the stack with "
          "`bash /workspace/bootstrap.sh` (warm) before any other work.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
