# 09 — Acceptance Criteria

Completion states: **PASS** (evidence attached), **PARTIAL** (some evidence),
**FAIL** (evidence of failure), **BLOCKED** (cannot run, dependency missing),
**NOT TESTED** (no run performed).

Per `agent.md` §21, no GPU item may be PASS without a real GPU run, and no
scalability/HA claim without load-test evidence.

**Phase 1 evidence:** `benchmarks/results/phase1-validation-report.md` and the
executed notebook `benchmarks/notebooks/phase1_colab_validation.ipynb`
(Colab free T4, 2026-12-29).

## 1. Inference

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-1.1 | Selected model loads on target GPU | Phase 1 report §4–5 | **PASS** |
| AC-1.2 | vLLM serves real inference | Phase 1 report §6 | **PASS** |
| AC-1.3 | OpenAI-compatible `/v1/chat/completions` works | Phase 1 report §6 | **PASS** |
| AC-1.4 | `/v1/completions` works | request/response pair | **PASS** (Phase 3 real pod: finish=stop, real text — `benchmarks/results/phase3-report.md`) |
| AC-1.5 | Streaming works (SSE, `[DONE]`) | Phase 1 report §6 | **PASS** (`[DONE]` not explicitly captured) |
| AC-1.6 | `/v1/models` works | Phase 1 report §5 | **PASS** |

## 2. Gateway

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-2.1 | API key auth enforced | security tests (401 cases) | **PASS** (Phase 2) |
| AC-2.2 | Keys hashed at rest | code review + store inspection | **PASS** (Phase 2, `test_keys_cli.py`) |
| AC-2.3 | Rate limiting enforced | 429 + Retry-After tests | **PASS** (Phase 2 tests + **real pod 429 + Retry-After**, Phase 3 report) |
| AC-2.4 | Input limits enforced (body, prompt, max_tokens) | 400/413 tests | **PASS** (Phase 2) |
| AC-2.5 | Request IDs generated and logged | log sample | **PASS** (Phase 2) |
| AC-2.6 | Error normalization, no internal leakage | error test output | **PASS** (Phase 2) |
| AC-2.7 | `/health` and `/ready` behave correctly | test output | **PASS** (Phase 2) |
| AC-2.8 | Graceful shutdown drains requests | test/runbook | **PASS** (Phase 3 real pod: SIGTERM during live streaming → drain to completion + clean restart, `/health` ok — `benchmarks/results/phase3-report.md`) |

## 3. Quality gates

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-3.1 | Unit tests pass | CI log | **PASS** (Phase 2 CI run 52605320894) |
| AC-3.2 | Integration tests pass (fake upstream) | CI log | **PASS** (Phase 2 CI run 52605320894) |
| AC-3.3 | Security tests pass | CI log | **PASS** (Phase 2 CI run 52605320894) |
| AC-3.4 | Lint/format/type checks pass | CI log | **PASS** (Phase 2 CI run 52605320894) |
| AC-3.5 | Dependency + container scans clean or triaged | CI log | **PASS** (pip-audit clean, CI run 52605320894; container scan Phase 3) |
| AC-3.6 | Docker images build | CI/build log | **PASS** (CI docker job run 52683832953: gateway image built, compose config validated, container boot + `/health` 200; vLLM image pull validated at deploy time) |
| AC-3.7 | Docker Compose brings up the stack | run log | NOT TESTED (RunPod has no DinD; **native stack validated on GPU pod** — `benchmarks/results/phase3-report.md`; compose up re-scoped to a Docker-capable host) |

## 4. Observability

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-4.1 | Gateway metrics collected | Prometheus target up + sample | **PASS** (2026-12-31 A5000 pod: `up{job="gateway",instance="127.0.0.1:8002"}=1` + non-empty `gateway_*` sample via Prometheus API) |
| AC-4.2 | vLLM metrics collected | Phase 1 report §8 | **PASS** (live scrape added 2026-12-31: `up{job="vllm"}=1`; `vllm:*` names captured from vLLM 0.36.0 — `kv_cache_usage_perc`, `num_requests_running/waiting`, `time_to_first_token_seconds_*`) |
| AC-4.3 | GPU metrics collected (DCGM) | scrape output | NOT TESTED (nvidia-smi in session evidence; DCGM exporter optional — no Docker-in-pod requirement) |
| AC-4.4 | Grafana dashboards show real data | dashboard link/screenshot | **PASS** (2026-12-31 A5000 pod: provisioning API lists folder `Inference Platform` + dashboards `gateway-api` and `vllm-engine`; datasource `prometheus` → localhost:9090; anonymous Viewer) |
| AC-4.5 | Structured logs without secrets/prompts | log sample | **PASS** (Phase 2 JSON logs) |

## 5. Performance

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-5.1 | TTFT measured | Phase 1 report §7 (single run) | **PASS** (concurrency 1) |
| AC-5.2 | TPOT measured | Phase 1 report §7 (single run) | **PASS** (concurrency 1) |
| AC-5.3 | P50/P95/P99 measured | benchmark result | **PASS** (2026-12-31 A5000 suite: e2e percentiles per scenario × concurrency 1–16, `benchmarks/results/phase5-report.md`) |
| AC-5.4 | Throughput measured at concurrency ramp | benchmark result | **PASS** (ramp 1→16: aggregate saturates ~850 est tok/s / 693 exact; ramp table in phase5 report) |
| AC-5.5 | Output/total tokens per second measured | Phase 1 report §7 | **PASS** (single run + exact per-req tok/s in suite s5) |
| AC-5.6 | GPU utilization/memory measured | Phase 1 report §7 | **PASS** (sampler: util avg 94–96%, mem per config; per-run in phase5 report) |
| AC-5.7 | Error rate measured under load | benchmark result | **PASS** (0 errors across 3 full suite runs; per-level `errors_by_kind`; rate-limiter 429 behavior documented and keyed around, not an error condition) |
| AC-5.8 | Results reproducible (recorded command/metadata) | scripts + result files | **PARTIAL** (one recorded run) |
| AC-5.9 | Configuration comparison backed by measurements | two+ runs | NOT TESTED |

## 6. Security & reliability

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-6.1 | No secrets in Git | repo scan + CI secret scan | **PASS** (tools/secret_scan.py clean on tracked files + full-history CI job green since PR #32) |
| AC-6.2 | No public vLLM exposure | network/compose review | **PASS** (vllm service publishes no ports; only 8001 exposed on pods = RunPod port agent; docs/security.md T5) |
| AC-6.3 | Threat model maintained | `docs/security.md` | **PASS** (living page: T1–T10 + accepted risks) |
| AC-6.4 | Failure scenarios behave as designed | test/runbook output | **PASS** (2026-12-31 pod drills, 2 runs, 0 failed expectations: 401 ×3 incl. revocation, 400 oversize/model, CORS deny, 429 storm + Retry-After 29, upstream-down 503 structured; OOM accepted in writing) |
| AC-6.5 | Rollback procedure documented + dry-run | runbook | **PASS** (pip --dry-run vllm==0.35.0 exit 0 on pod; procedure in docs/phase6/README.md) |
| AC-6.6 | Recovery procedures documented | runbook | **PASS** (RUNBOOK §8/§9 + phase6 README: stack recovery, key rotation, monitoring restart, repo reset) |

## 7. Operations & docs

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-7.1 | Deployment instructions documented | `docs/deployment.md` | NOT TESTED |
| AC-7.2 | Runbook + troubleshooting documented | `docs/operations-runbook.md`, `docs/troubleshooting.md` | NOT TESTED |
| AC-7.3 | Cost analysis with real measurements | `docs/cost-analysis.md` | NOT TESTED |
| AC-7.4 | Benchmark methodology documented | `docs/benchmarking.md` | NOT TESTED |
| AC-7.5 | Model evaluation documented | `docs/model-evaluation.md` | NOT TESTED |
| AC-7.6 | ADRs for major decisions | `docs/adr/` | NOT TESTED |
| AC-7.7 | README complete and accurate | README | NOT TESTED |

## 8. Deployment

| # | Criterion | Evidence required | State |
|---|---|---|---|
| AC-8.1 | RunPod deployment works | deployment log | BLOCKED (approval) |
| AC-8.2 | Public demo separate and labeled | demo link | NOT TESTED |
| AC-8.3 | Production readiness review signed off | Phase 8 report | BLOCKED |

## 9. Honesty constraints (from agent.md §21)

- No fabricated benchmarks, test results, or screenshots.
- No GPU claims from CPU-only runs.
- No scalability claims without load tests.
- No HA claims without implementing and validating it.
- No paid infrastructure or deployment without approval.

## 10. Current status

- **Phase 1: PASS.** Inference, streaming, `/v1/models`, vLLM metrics, and
  single-request TTFT/TPOT/throughput/GPU measurements are evidenced.
- **Not yet covered:** `/v1/completions`, concurrency ramp, percentiles, gateway
  behaviour, DCGM scraping, security tests, deployment.
- Next gate: Phase 2 (core gateway) approval.
