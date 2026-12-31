# Phase 0 — Discovery & Architecture

**Status: proposal for approval. No implementation beyond documentation has been
done. No GPU validation has been performed.**

This directory is the Phase 0 deliverable required by `agent.md` §19. It defines
requirements, architecture, technology decisions, risks, security threat model,
cost estimate, acceptance criteria, and the implementation roadmap. Work stops
here until the user approves the proposal.

## Documents

| # | Document | Contents |
|---|---|---|
| 01 | [Environment & Constraints](01-environment-and-constraints.md) | Measured sandbox facts, what they imply, decision points |
| 02 | [Requirements](02-requirements.md) | Functional / non-functional requirements and acceptance mapping |
| 03 | [Architecture](03-architecture.md) | HLD, LLD, sequence and failure diagrams, deployment and network design |
| 04 | [Technology Decisions](04-technology-decisions.md) | ADRs: engine, gateway, packaging, monitoring, model, quantization, demo |
| 05 | [Threat Model](05-threat-model.md) | Assets, attack surfaces, threats, mitigations, residual risk |
| 06 | [Risk Assessment](06-risk-assessment.md) | Technical, operational, cost, schedule risks and mitigations |
| 07 | [Cost Estimate](07-cost-estimate.md) | Indicative GPU costs, cost-per-token math, optimization levers |
| 08 | [Roadmap](08-roadmap.md) | Phased plan with hard STOP gates |
| 09 | [Acceptance Criteria](09-acceptance-criteria.md) | Verifiable completion criteria and evidence required |
| 10 | [Phase 1 Colab Guide](10-phase1-colab-guide.md) | How to run the GPU validation notebook and report results |

## Environment summary (measured 2026-12-29)

| Item | Value |
|---|---|
| OS | Debian GNU/Linux 12 (bookworm), x86_64 |
| CPU | 2 vCPU (Intel Xeon, 2 threads) |
| RAM | 3.8 GiB |
| Disk | 21 GiB total, 20 GiB free |
| GPU | **none** (`nvidia-smi` not found) |
| CUDA | **not installed** |
| Docker | **not installed** |
| Python | 3.11.2 (`venv` available) |
| Network | `pypi.org`, `github.com`, `api.github.com` reachable; `huggingface.co`, `colab.research.google.com`, `www.runpod.io` **not reachable** |

## Immediate implications

1. **This sandbox cannot validate vLLM or GPU behavior.** Gateway logic can be
   built and tested against a fake upstream; all GPU claims are `NOT TESTED` until
   Phase 1 runs in a real GPU environment.
2. **Model downloads cannot be tested here.** Hugging Face is unreachable. Phase 1
   must be executed where HF is reachable (Colab) and results reported back.
3. **Docker builds cannot run here.** Images are authored and linted in the repo;
   first build/verify happens on a GPU host or CI runner with Docker.
4. **vLLM is pinned to `0.36.0`** (PyPI, released 2026-12-25), which requires
   Python `>=3.11,<3.15` and `torch==2.14.0`. This is very new; a fallback pin to
   `0.35.0` is pre-approved if Phase 1 finds incompatibilities.

## Decisions (approved 2026-12-29)

| ID | Decision | Approved value |
|---|---|---|
| D1 | Phase 1 validation model | **Qwen2.5-7B-Instruct AWQ** (AWQ INT4) |
| D2 | Colab tier | **Free T4 only** — no paid compute |
| D3 | Production GPU target | **RTX 4090 24 GB** (revisit after Phase 5 measurements) |
| D4 | Quantization for production | AWQ INT4 (FP8 considered if hardware supports it) |
| D5 | Gateway rate-limiter scope | In-memory single replica; Redis path documented for horizontal scale |
| D6 | Phase 1 approval | **Approved — free tier only** |

## Current status

**Phase 0: approved.** **Phase 1: PASS (2026-12-29).**

- Notebook (executed): `benchmarks/notebooks/phase1_colab_validation.ipynb`
- Phase 1 report: `benchmarks/results/phase1-validation-report.md`
- Guide: [10-phase1-colab-guide.md](10-phase1-colab-guide.md)

Phase 1 measured a real Colab T4: vLLM 0.36.0, Qwen2.5-7B-Instruct-AWQ,
TTFT 50–96 ms, TPOT 21–24 ms, ~42 output tok/s, GPU 11865/15360 MiB, vLLM
metrics exposed. $0 spent.

**Phase 2: COMPLETE (2026-12-29).** Gateway implemented in `apps/gateway/`
with 36 passing tests, CI green (incl. Docker image build — AC-3.6).
Report: `docs/phase2/README.md`.

**Phase 3: DEPLOYMENT VALIDATION PASS (2026-12-30).** RunPod Community pod
(RTX A5000 24 GB): vLLM 0.36.0 + gateway (native stack, separate venvs,
gateway on :8002). Smoke **9/9 on the real pod** (AC-1.4 closed), 429 +
Retry-After live, proxy-hop overhead **7.72 ms** median, GPU 19.7/24.6 GiB.
Report: `benchmarks/results/phase3-report.md` (session fixes in
`docs/phase3/RUNBOOK.md` §8). **AC-2.8 PASS** (graceful shutdown drained a
live stream to completion). Optional: external URL test, cost note.
**Cost: $0.41** of the approved $10 cap.

**Phase 4: OBSERVABILITY VALIDATED (2026-12-31).** Prometheus 3.17.0 +
Grafana 13.4.1 pod-native on the real stack (A5000, gateway :8002): all
three scrape targets up=1, the 9 alert rules loaded (health ok), gateway
metrics sampled through the Prometheus API, and both dashboards
(`gateway-api`, `vllm-engine`) provisioned under folder "Inference
Platform" (anonymous Viewer). Live `vllm:*` names captured
(`kv_cache_usage_perc` correction merged). Report: `docs/phase4/README.md`
(fix trail: PRs #14–#22, RUNBOOK §8).
**Cost: $0.51** of the approved $10 cap (incl. the V100 and RTX 4000 Ada
probe sessions that could not run AWQ / stalled on network-volume I/O).

**Phase 5: PERFORMANCE ENGINEERING COMPLETE (2026-12-31, same pod).**
Benchmark suite (`benchmarks/run_suite.py`): concurrency ramp 1→16 across
5 scenarios, 0 errors in the adopted-config runs. Saturation ≈ 850 est tok/s
(693 exact); TPOT 7.8–8.5 ms stable. Experiments: `seqs16` REJECTED
(compute-bound — TTFT regressed); `gmem094` ADOPTED (long-prompt s4 p95
1647→800 ms, −51.4%; aggregate +70.5%) → production flags now
`gmem 0.94 / mns 8 / prefix-caching` (bootstrap default updated). Report:
`benchmarks/results/phase5-report.md`. Session cost (Phase 5+6 combined):
**< $0.39** operator-reported → ≈ $0.010 per 1k output tokens incl. all
session overhead; ≈ $0.10–0.13 per 1M output tokens at saturation.

**Phase 6: SECURITY & RELIABILITY VALIDATION COMPLETE (2026-12-31, same pod).**
Drills on the live stack (2 runs, 0 failed expectations): auth 401 ×3 incl.
key revocation end-to-end, oversize/model 400, CORS deny, 429 storm with
Retry-After, upstream-down → structured 503, rollback dry-run exit 0, GPU-OOM
accepted in writing. Secret scan clean + CI history job (PR #32). Reports:
`docs/phase6/README.md`, `docs/security.md`. Post-drill restore: smoke 9/9,
overhead 5.36 ms, streaming first chunk 0.036 s.
**Next: Phase 7 (public demo on Hugging Face ZeroGPU), pending approval.**
