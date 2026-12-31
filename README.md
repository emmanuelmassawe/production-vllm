# production-vllm
<img width="1360" height="716" alt="image" src="https://github.com/user-attachments/assets/47323872-477b-41a8-b5d7-1632dc84ec10" />

<img width="1366" height="643" alt="image" src="https://github.com/user-attachments/assets/a3d992e8-5271-4d95-bb05-18258082a308" />
<img width="1364" height="718" alt="image" src="https://github.com/user-attachments/assets/1eb7f9a9-46e3-4e37-a222-9db280eb4cd1" />
<img width="1362" height="721" alt="image" src="https://github.com/user-attachments/assets/643bb1ff-bc1c-4efb-beeb-75908be13f33" />
<img width="1359" height="723" alt="image" src="https://github.com/user-attachments/assets/be596898-4487-4357-b9e2-f351e10d06eb" />





A production-oriented LLM inference and serving platform: a secure FastAPI
gateway in front of a pinned [vLLM](https://github.com/vllm-project/vllm)
OpenAI-compatible inference engine, with API-key authentication, rate
limiting, streaming, observability, and reproducible benchmarking.

> **Status: Phases 0–7 COMPLETE with real-GPU evidence (2026-12-31).**
> Phase 8 production-readiness review: [`docs/phase8/README.md`](docs/phase8/README.md)
> (operator sign-off pending). Read [`AGENTS.md`](AGENTS.md) before making changes.

## Live demo

**https://emmanuelelo-qwen-awq-demo.hf.space** — public **DEMO** (labeled,
isolated from production): Hugging Face CPU Space → RunPod Serverless
(vLLM worker, scale-to-zero). Cold start ~78 s, warm ~0.6 s.

## Validated architecture

```
clients ──HTTPS(edge)──► FastAPI gateway (:8002) ──internal HTTP──► vLLM 0.36.0 ──► GPU
            auth (hashed keys), per-key RPM/TPM limits,                    AWQ INT4,
            model allowlist, validation, streaming,                        PagedAttention,
            JSON logs, /metrics                                            KV cache
                  │
            Prometheus ◄── gateway + vLLM /metrics ── Grafana dashboards + 9 alerts
```

Measured on RTX A5000 24 GB (Phases 3/5): smoke 9/9 ×3 sessions, proxy-hop
overhead 5.4–7.7 ms median, TTFT 34–59 ms @ conc 1, aggregate ceiling
~850 tok/s (TPOT 7.8–8.5 ms stable), 0 errors across 528 benchmark
requests; adopted config `gmem 0.94 / max-num-seqs 8 / prefix caching`
(experiment-driven, `docs/phase5/README.md`).

## Quickstart (RunPod pod, validated path)

```bash
curl -fsSL -o /workspace/bootstrap.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/bootstrap_native.sh
bash /workspace/bootstrap.sh          # smoke 9/9 + keys printed once
curl -fsSL -o /workspace/start_monitoring.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/start_monitoring.sh
bash /workspace/start_monitoring.sh   # Prometheus + Grafana live validation
```

Full guide: [`docs/deployment.md`](docs/deployment.md) (pod-native,
serverless demo, Docker compose status).

## Repository map

| Path | Content |
|---|---|
| `apps/gateway/` | gateway source + 38 tests (auth, rate limit, validation, metrics contract) |
| `scripts/runpod/` | bootstrap (v2.3), monitoring startup, smoke, overhead, Phase-6 drills |
| `benchmarks/` | `run_suite.py` (Phase 5 suite) + results (Phase 1/3/5 reports) |
| `monitoring/` | Prometheus configs + 9 alert rules + Grafana dashboards |
| `infrastructure/` | Docker compose (CI-validated), serverless operator guide |
| `space/` | the public-demo Space app |
| `tools/` | fake vLLM (tests), secret scanner (CI) |
| `docs/` | phase reports 0–8, security threat model, ADR-001..007, deployment/runbook/troubleshooting/cost/benchmarking/model-evaluation |

## Documentation index

- Deployment: [`docs/deployment.md`](docs/deployment.md) · Runbook:
  [`docs/operations-runbook.md`](docs/operations-runbook.md) ·
  Troubleshooting: [`docs/troubleshooting.md`](docs/troubleshooting.md)
- Cost: [`docs/cost-analysis.md`](docs/cost-analysis.md) · Benchmarking:
  [`docs/benchmarking.md`](docs/benchmarking.md) · Model evaluation:
  [`docs/model-evaluation.md`](docs/model-evaluation.md)
- Security: [`docs/security.md`](docs/security.md) · Decisions:
  [`docs/adr/`](docs/adr/) · Readiness review:
  [`docs/phase8/README.md`](docs/phase8/README.md)
- Requirements & architecture: [`docs/phase0/`](docs/phase0/README.md)

## Honesty constraints (agent.md §21)

No fabricated benchmarks or screenshots; no GPU claims without GPU runs; no
scalability/HA claims beyond measured evidence; no paid infrastructure
without approval. Known gaps are listed openly in
[`docs/phase8/README.md`](docs/phase8/README.md) §2.
