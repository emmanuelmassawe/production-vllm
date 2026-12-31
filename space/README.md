---
title: Qwen 7B AWQ Demo
emoji: 🤖
colorFrom: gray
colorTo: blue
sdk: gradio
app_file: app.py
pinned: false
---

# Qwen2.5-7B-Instruct-AWQ — Public DEMO (RunPod Serverless backend)

**This is a demo, isolated from the production stack** (docs/phase7/README.md).

Visitor → CPU Space (free) → `api.runpod.ai/v2/<endpoint>/runsync` →
vLLM 0.36.0 worker on RunPod Serverless (scale-to-zero) → response.

## Setup (operator)

1. **RunPod Serverless endpoint** — full click-by-click in
   `infrastructure/runpod-serverless/README.md` (repo). Note the **endpoint id**
   (from the endpoint page URL) and create a RunPod **API key**
   (Settings → API Keys).
2. **Space Secrets** — Settings → Variables and secrets:
   - `RUNPOD_ENDPOINT_ID` = endpoint id
   - `RUNPOD_API_KEY` = the API key (demo-scoped; rotate freely)
3. Space restarts and is live. Cold starts (first request after idle) take
   ~1–4 min; warm requests are seconds.

The model is **Qwen/Qwen2.5-7B-Instruct-AWQ** (D1/D4), served by vLLM 0.36.0 —
the same engine + flags measured in Phase 5 (gmem 0.94 / mns 8 / prefix caching).
