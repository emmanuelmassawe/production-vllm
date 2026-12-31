# Phase 6 — Security & Reliability Validation

**Status: VALIDATED (2026-12-31, live stack on the adopted config). Two drill runs on the pod; combined: 0 failed expectations. All section-6 ACs PASS.**

## Evidence (operator runs, JSON on the pod)

**Run 1 — destructive (`/workspace/results/phase6-drills.json`, before the drill fix):**
- `auth_missing` 401, `auth_bad_key` 401, `oversized_prompt_rejected` 400 (`prompt is 200000 characters; limit is 30000`), `disallowed_model_rejected` 400, `cors_deny_unknown_origin` no ACAO — all PASS.
- `rate_limit_429_retry_after` PASS (Retry-After: 29); `rate_limit_storm` codes `[200, 200, 429]` PASS.
- `upstream_down_5xx` **PASS: 503 `upstream_unavailable`** (structured error, design behavior); `health_during_outage` 200 `{"status":"ok"}` (gateway liveness; `/ready` is the upstream check).
- `rollback_dry_run_vllm_0350` PASS (exit 0, "Would install vllm-0.35.0").
- `revoked_key_rejected` FAILED — drill-script bug (16-char match vs 12-char KEY_PREFIX_LEN), fixed in PR #33; **not a gateway defect** (gateway correctly rejected the key in run 2).
- `gpu_oom_not_forced` recorded (accepted in writing).

**Run 2 — non-destructive (`/workspace/results/phase6-drills-security2.json`, after PR #33):**
- `summary: {"total": 11, "passed": 9, "failed": 0, "skipped_or_recorded": 2}`.
- `revoked_key_rejected` **PASS: 401 "API key revoked"** (key_id 8dc22f6cf6d6f327) — revocation works end-to-end.
- `upstream_down_5xx` skipped (destructive disabled; run-1 evidence stands).

**Post-drill restore validation:** bootstrap (with `reset --hard` + EngineCore cleanup) → smoke **9/9**, proxy overhead **5.36 ms**, streaming first chunk 0.036 s, GPU 22367 MiB (0.94 config live).

**Session cost (Phases 5+6 combined, operator-reported):** **< $0.39** — recorded in `benchmarks/results/phase5-report.md` with the cost-per-token derivation (38,832 measured output tokens → ≈ $0.010/1k session-real, ≈ $0.10–0.13 per 1M at saturation).

## Scope (per `docs/phase0/08-roadmap.md` Phase 6)

- Execute the security test plan; failure scenarios: upstream down, timeout, GPU OOM, rate-limit storm, key revocation.
- Document unresolved risks and recovery procedures.
- GATE: security report; critical findings closed or accepted in writing.

## Tooling delivered (this commit)

| Asset | Purpose |
|---|---|
| `tools/secret_scan.py` | AC-6.1: pattern scan over tracked files (+ `--history` over full git history); CI job added |
| `scripts/runpod/phase6_drills.py` | Live-stack drills producing `/workspace/results/phase6-drills.json` |
| `docs/security.md` | AC-6.3: living threat-model page (T1–T10, mitigations, accepted risks) |
| CI job "Security scans" | secret scan (with history) on every push |
| `docs/phase3/RUNBOOK.md` §8/§9 | AC-6.5/6.6 recovery + rollback procedures (rolled forward, extended below) |

## Drill matrix (pod, ~4–6 min, ≈ $0.05)

| Drill | Expectation | AC |
|---|---|---|
| auth_missing / auth_bad_key / revoked_key | 401 | AC-6.4 |
| oversized_prompt (40k chars > 30k limit) | 400 | AC-6.4 |
| disallowed_model (`gpt-4`) | 400 model_not_allowed | AC-6.4 |
| cors_deny_unknown_origin | no ACAO header | AC-6.4 |
| rate_limit_storm (rpm=2 key, 6 requests) | ≥1 429 + Retry-After | AC-6.4 |
| upstream_down (vLLM killed) | gateway 5xx + health degraded | AC-6.4 |
| rollback_dry_run (`pip install --dry-run vllm==0.35.0`) | resolves cleanly (rollback path valid) | AC-6.5 |
| gpu_oom | NOT FORCED — accepted in writing (`docs/security.md` T9) | AC-6.4 |

## Operator session (stack already up on adopted config)

```bash
curl -fsSL -o /workspace/production-vllm/scripts/runpod/phase6_drills.py \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/phase6_drills.py
set -a; . /workspace/gateway.env; set +a
DRILL_KEY=$(/root/gateway-venv/bin/gateway-keys create --name phase6-drill --rpm 1200 --tpm 500000 | grep '^vllm_live_' | head -1) \
  /root/gateway-venv/bin/python /workspace/production-vllm/scripts/runpod/phase6_drills.py \
  --base http://127.0.0.1:8002 --allow-destructive
bash /workspace/bootstrap.sh   # restore vLLM after the upstream-down drill (warm)
```

The destructive drill kills vLLM and verifies the gateway's failure behavior;
the final bootstrap restores the stack (and re-validates with smoke 9/9).

## Rollback & recovery procedures (AC-6.5/6.6 — summary)

- **Model/rollback:** `--dry-run` validated; real rollback =
  `/root/vllm-venv/bin/pip install vllm==0.35.0` + restart via bootstrap
  (same flags; pin change is a one-line revert in `bootstrap_native.sh`).
- **Stack recovery:** `bash /workspace/bootstrap.sh` (warm; auto-detects and
  cleans leftovers incl. the EngineCore child); port 8002 conflict → RUNBOOK §8.
- **Keys:** rotation = `RESET_KEYS=1 bash /workspace/bootstrap.sh` (invalidates
  all keys; re-mint and redistribute).
- **Monitoring:** `bash /workspace/start_monitoring.sh` (binaries cached on the
  volume; re-renders scrape config for current ports).
- **Session repo corruption:** bootstrap step 5 now `reset --hard origin/main`.

## Acceptance mapping

- AC-6.1 no secrets in Git — **PASS**: secret scan clean on tracked files at authoring; CI job "Security (secret scan with history)" green on every push since PR #32.
- AC-6.2 no public vLLM exposure — **PASS**: compose review (vllm service publishes no ports; gateway is the only edge) + pod reality (only 8001 exposed, held by RunPod's port agent); documented in `docs/security.md` T5.
- AC-6.3 threat model maintained — **PASS**: `docs/security.md` (T1–T10 + accepted risks, living page).
- AC-6.4 failure scenarios behave as designed — **PASS**: drill runs 1+2 (auth 401 ×3 incl. revocation, oversize 400, model 400, CORS deny, 429 storm + Retry-After, upstream-down 503 structured; OOM accepted in writing).
- AC-6.5 rollback documented + dry-run — **PASS**: `pip install --dry-run vllm==0.35.0` exit 0 on the pod; full procedure in this README + RUNBOOK.
- AC-6.6 recovery procedures documented — **PASS**: RUNBOOK §8/§9 + summary above (stack recovery, key rotation, monitoring restart, repo reset).
