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

## Decision points requiring user input

| ID | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Phase 1 validation model | Qwen2.5-7B-Instruct AWQ / Qwen2.5-3B-Instruct bf16 / Llama-3.2-3B-Instruct bf16 | Qwen2.5-7B-Instruct AWQ on a Colab T4 (16 GB) |
| D2 | Colab tier | Free T4 / paid T4 / paid L4 / paid A100 | Free T4 first; upgrade only if 7B does not fit |
| D3 | Production GPU target | RTX 4090 / A100 40GB / A100 80GB / L40S | RTX 4090 for cost; A100 80GB if context/throughput demands |
| D4 | Quantization for production | FP8 / AWQ INT4 / GPTQ INT4 / bf16 | AWQ INT4 (quality/size balance); FP8 on Hopper if available |
| D5 | Gateway rate-limiter scope | In-memory single replica / Redis-backed | In-memory now; document Redis path for horizontal scale |
| D6 | Approval to spend on Phase 1 Colab compute | none / free tier only / paid tier approved | free tier only, escalate on evidence |

## What happens on approval

Phase 1 begins: a Colab notebook is authored to inspect GPU/CUDA/RAM, install the
pinned vLLM, load the chosen model, run a real inference + streaming check, and
capture a first benchmark. No paid compute and no deployment without approval.
