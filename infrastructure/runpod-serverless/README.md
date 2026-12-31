# RunPod Serverless — public-demo backend (operator guide)

**Goal:** a public demo whose GPU cost is ~$0 until someone uses it, and
per-second pricing when they do. Two deliverables:

1. **RunPod Serverless endpoint** — vLLM worker, scale-to-zero.
2. **Hugging Face Space (CPU, free)** — the demo UI calling that endpoint.

Region rule: the endpoint must be in the **same region as your existing
network volume** (the 60 GB one with `hf-cache`) so cold starts load the
already-downloaded model (~1–2 min) instead of re-downloading 5.6 GB.

All secrets (RunPod API key, HF token) are typed **only** into RunPod/Space
config — never into chat, never into git.

---

## Part A — RunPod Serverless endpoint (~10 min)

1. RunPod console → **Serverless → Endpoints → New Endpoint**.
2. Name: `vllm-awq-demo`.
3. **Template:** pick the community vLLM worker template
   (`runpod/worker-v1-vllm` — if listed under community/public templates).
   If asked for a Docker image, use `runpod/worker-v1-vllm:<latest>`.
4. **Region:** same as your network volume. **Attach the network volume**
   (mount path `/runpod-volume`).
5. **GPU:** RTX 4090 or A5000 (Flex). Workers: **min 0, max 1** (scale to
   zero; one worker is plenty for a demo). Idle timeout: smallest option.
6. **Environment variables** (template page → Env):
   - `MODEL_NAME=Qwen/Qwen2.5-7B-Instruct-AWQ`
   - `HUGGING_FACE_HUB_TOKEN=<hf token>` (the same one used on the pods;
     if the template expects `HF_TOKEN` instead, set that name — check the
     template's README field list)
   - `HF_HOME=/runpod-volume/hf-cache` (reuse the downloaded model)
   - `MAX_MODEL_LEN=8192`
   - `GPU_MEMORY_UTILIZATION=0.94`, `MAX_NUM_SEQS=8`, `ENABLE_PREFIX_CACHING=true`
     (the Phase 5-adopted flags — apply the ones the template supports)
7. **Deploy / Save.** Note the **Endpoint ID** shown on the endpoint page.
8. RunPod → **Settings → API Keys** → create/copy an API key (this is the
   demo-scoped key; never paste it in chat).

## Part B — Smoke test the endpoint (terminal anywhere; e.g. Jupyter pod)

```bash
read -s RUNPOD_API_KEY && export RUNPOD_API_KEY   # paste key when asked (hidden)
read -s ENDPOINT_ID && export ENDPOINT_ID
curl -s -X POST "https://api.runpod.ai/v2/${ENDPOINT_ID}/runsync" \
  -H "Authorization: Bearer ${RUNPOD_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"input":{"openai_route":"/v1/chat/completions","openai_input":{"model":"Qwen/Qwen2.5-7B-Instruct-AWQ","messages":[{"role":"user","content":"Say OK"}],"max_tokens":16,"temperature":0}}}' | head -c 800; echo
```

**CONFIRMED live (2026-12-31, endpoint `x23pb1evvkmxrg`, 24 GB tier):**
`{"status":"COMPLETED", "delayTime":77710, "executionTime":590,
"output":[ { "choices":[{"message":{"content":"OK",...}}],
"model":"Qwen/Qwen2.5-7B-Instruct-AWQ", "usage":{...} } ] }`
- The response shape is `output` as an **array** of OpenAI chat.completion
  objects — `space/app.py` handles both shapes.
- Cold start ≈ **78 s** delay (worker boot + volume-cached model load);
  warm execution ≈ **0.6 s**. First call after idle returns `IN_QUEUE`
  quickly if the hold window passes — simply retry.
- The template ships **vLLM 0.35.0** (fingerprint confirmed) — acceptable
  for the demo; it is also our pinned rollback version.

## Part C — Hugging Face Space (~5 min)

1. huggingface.co → **New Space** → name `qwen-awq-demo` → **SDK: Gradio** →
   **CPU basic (free)** → Create.
2. Files tab → **+ Add file** → create these three from the repo `space/`
   folder (paste contents in the browser editor):
   `app.py`, `requirements.txt`, `README.md`.
3. Settings → **Variables and secrets** → add
   `RUNPOD_ENDPOINT_ID` and `RUNPOD_API_KEY` as **secrets**.
4. The Space rebuilds (~1 min). Open it and chat.

## Costs (measured inputs + serverless pricing model)

- Space: **$0** (CPU basic free tier).
- Endpoint idle (no requests): **$0** (0 workers).
- Warm request: ~1–3 s GPU → **~$0.0003–0.001** per request (A5000/4090 flex
  per-second billing).
- Cold start (volume cache): model load ~1–2 min billed once after each idle
  gap → **~$0.01–0.02** per cold start.
- Hard kill switch: delete the endpoint (Workers drop to 0 by themselves).

## Isolation (Phase 7 gate statement)

The demo path shares **no credentials** with the production gateway: the
Space uses a demo-scoped RunPod API key; the platform's `vllm_live_*` keys,
key store, and gateway are untouched. The Space is explicitly labeled
"DEMO" in its UI. See `docs/phase7/README.md`.
