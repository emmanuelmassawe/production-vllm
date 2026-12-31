# Phase 6 — Security & Reliability Validation

**Status: tooling authored + CI-validated; pod drills run on the live adopted-config stack (2026-12-31, same session as Phase 5 — no extra bootstrap needed). Gate: security report with all critical findings closed or accepted in writing.**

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

- AC-6.1 no secrets in Git — secret scan clean on tracked files (run at authoring) + CI job with `--history`.
- AC-6.2 no public vLLM exposure — compose review (vllm: no published ports) + pod template reality (only 8001 exposed) → documented in `docs/security.md` T5.
- AC-6.3 threat model maintained — `docs/security.md` (this commit).
- AC-6.4 failure scenarios behave as designed — pod drills JSON (pending run).
- AC-6.5 rollback documented + dry-run — dry-run in drills; procedure above.
- AC-6.6 recovery procedures documented — RUNBOOK §8/§9 + summary above.
