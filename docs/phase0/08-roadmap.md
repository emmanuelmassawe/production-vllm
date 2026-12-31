# 08 — Implementation Roadmap

Gated phases per `agent.md` §19. Each phase ends with a STOP and approval request.
Phases 0–2 are CPU-only (except Phase 1 GPU validation). Phases 3+ involve real
GPU infrastructure and require explicit approval.

## Phase 0 — Discovery & Architecture ✅ APPROVED (2026-12-29)

- Inspect environment and repository. ✅ (see 01)
- Produce requirements, HLD/LLD, technology decisions, risk assessment, threat
  model, cost estimate, acceptance criteria, roadmap. ✅
- Create `AGENTS.md` and repository skeleton. ✅
- **GATE:** approved. Decisions D1–D6 fixed as recorded in the Phase 0 README.

## Phase 1 — GPU & Model Validation ✅ PASS (2026-12-29)

- Notebook: `benchmarks/notebooks/phase1_colab_validation.ipynb` (executed in
  Colab, free T4; committed as `5cdcf65` / `549d828`).
- Report: `benchmarks/results/phase1-validation-report.md`.
- **Measured:** T4 sm_75, CUDA 13.0, vLLM 0.36.0 install (193 s),
  Qwen2.5-7B-Instruct-AWQ load (`ready_s` 140), real inference + streaming,
  TTFT 50–96 ms, TPOT 21–24 ms, ~42 output tok/s, GPU 11865/15360 MiB,
  vLLM metrics exposed.
- **Constraint honoured:** free tier only; $0 spent.
- **GATE:** **approved by execution**; model + quantization confirmed
  (AWQ INT4 on 16 GB T4 with ~3.4 GB headroom). Phase 2 may proceed.

## Phase 2 — Core Inference Platform (CPU-testable + config authored) — DONE (2026-12-29)

- Gateway: config, auth (hashed keys), validation, rate limiting, concurrency,
  proxy (stream + non-stream), error normalization, health/ready, metrics,
  structured logging, request IDs.
- vLLM serving config (args, env) reflecting Phase 1 evidence.
- Unit + integration tests against a fake upstream; security tests.
- Dockerfiles (gateway, vLLM), Compose skeleton, `.env.example`.
- **Tests:** `pytest` green; lint/format/type checks green.
- **GATE:** report changed files, test results, limitations. GPU items remain
  `NOT TESTED`.

## Phase 3 — Infrastructure & Deployment (RunPod, approval required) — VALIDATION PASS (2026-12-30)

> **Executed:** RunPod Community pod, RTX A5000 24 GB, vLLM 0.36.0 + gateway
> (native, separate venvs, gateway on :8002). Smoke **9/9** on the real pod
> (incl. `/v1/completions` — AC-1.4 — and live 429+Retry-After), proxy-hop
> overhead **7.72 ms** median (n=20), GPU 19.7/24.6 GiB. **AC-2.8 PASS:**
> SIGTERM during live streaming → drained to `[DONE]` + clean restart.
> Report: `benchmarks/results/phase3-report.md`. **Cost: $0.41** of the $10
> cap. Optional leftover: external proxy-URL test.

- RunPod deployment assets, secure networking, persistent volumes, restart
  policies, deployment + rollback runbook.
- **No deployment or spend without explicit approval.**
- **GATE:** user approves deployment plan and budget.

## Phase 4 — Observability (approval required for GPU host)

- Prometheus scrape config, Grafana dashboards (API, LLM, GPU, infra), alert
  rules, log pipeline.
- Validate with real scrapes; screenshot real dashboards only.
- **GATE:** report observed metrics; mark uncollected series as missing.

> **DONE (2026-12-31).** Report: `docs/phase4/README.md`. **Cost: $0.51**
> of the $10 cap (A5000 validation session incl. two failed probe pods:
> V100 rejected AWQ at cc 7.0, RTX 4000 Ada stalled on network-volume I/O).
> AC-4.3 (DCGM) remains NOT TESTED — optional exporter.

## Phase 5 — Performance Engineering (approval required for GPU host)

- Benchmark suite + datasets; run workloads (short/medium/long prompts, short/long
  outputs, concurrency ramp, streaming).
- Analyze TTFT, TPOT, P50/P95/P99, throughput, GPU util/memory, error rate.
- Tune `gpu-memory-utilization`, `max-num-seqs`, chunked prefill, prefix caching
  based on evidence; document each change.
- Cost per request / per 1k output tokens from real runs.
- **GATE:** benchmark report with reproducible commands and metadata.

> **DONE (2026-12-31).** Report: `benchmarks/results/phase5-report.md`
> (suite: `benchmarks/run_suite.py`; commands: `docs/phase5/README.md`).
> Baseline + 2 experiments measured on the A5000: seqs16 REJECTED
> (compute-bound), gmem094 ADOPTED (s4 long-prompt p95 −51.4%, aggregate
> +70.5%) → bootstrap default updated. All section-5 ACs PASS. Cost:
> **< $0.39** for the combined Phase 5+6 session (operator-reported) →
> ≈ $0.010 per 1k output tokens session-real, ≈ $0.10–0.13 per 1M at
> saturation (38,832 output tokens measured).

## Phase 6 — Security & Reliability Validation

- Execute the security test plan; run failure scenarios (upstream down, timeout,
  GPU OOM, rate-limit storm, key revocation).
- Document unresolved risks and recovery procedures.
- **GATE:** security report; all critical findings closed or accepted in writing.

> **DONE (2026-12-31).** Report: `docs/phase6/README.md` (evidence: two drill
> runs on the live stack; JSON on the pod volume). Secret scan clean + CI
> history job; revocation, oversize, model allowlist, CORS, 429 storm,
> upstream-down 503 all as designed; rollback dry-run exit 0; OOM accepted in
> writing (`docs/security.md` T9). Drill-script revocation bug fixed (PR #33)
> — not a gateway defect.

## Phase 7 — Public Demo (Hugging Face ZeroGPU, isolated)

- Evaluate ZeroGPU constraints; build a demo Space separate from production
  infrastructure; label clearly as a demo.
- **GATE:** demo link + explicit separation statement.

> **DONE (2026-12-31).** Link: https://emmanuelelo-qwen-awq-demo.hf.space
> (user-confirmed working). Architecture per user approval: CPU-tier Space →
> RunPod Serverless (scale-to-zero) instead of ZeroGPU — no in-Space GPU,
> no visitor quota; cold start ~78 s / warm ~0.6 s measured; demo-scoped
> API key limited to the demo endpoint; isolation statement in
> `docs/phase7/README.md`.

## Phase 8 — Production Readiness Review

- Final report with PASS / FAIL / BLOCKED / NOT TESTED classification for every
  acceptance criterion in [09](09-acceptance-criteria.md).
- Do not mark production-ready while critical items are unresolved.
- **GATE:** user sign-off.

> **REVIEW AUTHORED (2026-12-31).** Report: `docs/phase8/README.md` —
> 35 PASS / 3 NOT TESTED (DCGM, compose-on-GPU-host, —) / 1 PENDING SIGN-OFF
> (AC-8.3); critical unresolved items + production-launch checklist listed.
> Section-7 docs closed in the same change (AC-7.1–7.7). Awaiting the
> operator's explicit sign-off to close the program.

## Parallel / continuous

- CI workflows from Phase 2 onward.
- Documentation updated in the same change as code.
- ADRs added when decisions are implemented.

## Definition of done per phase

Tests run → outputs inspected → changed files reported → test results reported →
known limitations reported → approval requested. No phase skipped.
