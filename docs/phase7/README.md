# Phase 7 — Public Demo (HF Space + RunPod Serverless, isolated)

**Status: approved by user (2026-12-31) with a modified architecture: the Space runs on the free CPU tier and the GPU inference is served by RunPod Serverless (scale-to-zero, per-second billing). ZeroGPU is NOT used — see the decision note below. Gate (demo link + separation statement): PENDING operator deployment; everything else in this phase is authored.**

## Architecture

```
Visitor (browser)
   → Hugging Face Space — Gradio UI, CPU basic tier, $0 (space/app.py)
      → POST api.runpod.ai/v2/<endpoint>/runsync  (demo-scoped API key)
         → RunPod Serverless worker: vLLM 0.36.0 + Qwen2.5-7B-Instruct-AWQ
           (min workers 0 / max 1 → scale-to-zero; network volume reuses the
            already-cached model for fast cold starts)
      ← OpenAI-shaped JSON ← same engine + Phase-5-adopted flags (gmem 0.94)
```

## Decision: CPU Space instead of ZeroGPU (documented per gate requirement)

ZeroGPU hosts the model *inside* the Space and meters visitor GPU-seconds
against quotas. Here the GPU compute already lives on RunPod Serverless, so
ZeroGPU would add quota limits without removing any cost (CPU basic is free
anyway). Serverless also has no per-visitor GPU quota. ZeroGPU remains a
fallback if RunPod serverless is ever dropped.

## Isolation (gate statement — explicitly recorded)

- The demo path shares **no credentials** with the production stack: the
  Space holds only a demo-scoped RunPod API key (Space Secret); the
  platform's `vllm_live_*` keys, gateway key store, and the production
  gateway on :8002 are untouched by the demo.
- The Space UI is labeled **DEMO** on every screen; its system prompt marks
  it a public demo.
- The demo worker runs the same model/flags but a separate endpoint
  (`vllm-awq-demo`), deletable at any time without touching production.

## Assets (this phase)

| Asset | Purpose |
|---|---|
| `space/app.py` | Gradio chat UI → RunPod `/runsync`; cold-start and error messaging; no secrets in code |
| `space/requirements.txt`, `space/README.md` | Space card (sdk: gradio, CPU) + setup |
| `infrastructure/runpod-serverless/README.md` | Operator click-by-click (endpoint, env vars, volume reuse, smoke curl, costs) |
| `docs/phase7/README.md` | This page — gate evidence |

## Cost model (for the operator)

| Situation | Cost |
|---|---|
| Space idle/running | $0 (CPU free tier) |
| Endpoint idle (0 workers) | $0 |
| Warm request | ~$0.0003–0.001 (1–3 s GPU) |
| Cold start (volume-cached model) | ~$0.01–0.02 once after idle gap |
| Kill switch | delete endpoint; workers auto-drop to 0 |

## Operator deployment (summary — full guide in the infrastructure README)

1. Create the serverless endpoint (template `runpod/worker-v1-vllm`, region =
   volume region, attach volume, env: MODEL_NAME / HF token / HF_HOME=
   /runpod-volume/hf-cache / MAX_MODEL_LEN=8192, workers 0–1).
2. Smoke-test with the curl from the guide (self-contained; key typed hidden).
3. Create the CPU Space, paste `space/` files, add the two secrets.
4. Send the demo link back → gate closed with the separation statement above.

## Gate status

- Demo link: **PENDING** (operator creates endpoint + Space).
- Separation statement: **DONE** (this page).
- Section-7 documentation ACs (7.1–7.7: deployment/runbook/cost/benchmarking/
  model-evaluation/ADR/README): delivered in a companion PR of this phase.
