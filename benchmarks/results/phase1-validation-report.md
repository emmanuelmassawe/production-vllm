# Phase 1 Validation Report — GPU & Model

- **Date:** 2026-12-29
- **Source of evidence:** `benchmarks/notebooks/phase1_colab_validation.ipynb`
  (executed in Google Colab, committed as `5cdcf65` / `549d828` on `main`)
- **Runtime:** Colab **free tier**, T4 GPU, $0 spent
- **Verdict:** **PASS** — model loads, real inference works, streaming works,
  vLLM metrics exposed, first benchmark captured.

## 1. Environment (measured, not assumed)

| Item | Value |
|---|---|
| GPU | Tesla T4, 15360 MiB, compute capability **7.5 (Turing, sm_75)** |
| Driver | 580.82.07 |
| CUDA (driver / toolkit) | 13.0 / 13.0.88 (V13.0.88) |
| Python | 3.13.18 |
| CPU / RAM | 2 vCPU / 13.61 GB (11.65 GB available) |
| Disk | 120.9 GB total, 109 GB free before download |
| huggingface.co | reachable |

## 2. vLLM install (pinned)

- `pip install vllm==0.36.0` → `returncode 0`, **193.4 s**
- Installed: `vllm-0.36.0`, `torch-2.14.0` (+cu130), `flashinfer-python-0.7.6.post1`
- Pre-installed `torch 2.14.1+cu130` was replaced by the pinned `2.14.0` (expected;
  vLLM pins torch).
- `pip` reported dependency conflicts with pre-existing Colab packages
  (`ipython`, `google-adk`, `numba-cuda`, `cuml-cu13`, `cudf-cu13`, `bigframes`,
  `datasets`). These are **Colab environment noise**, not platform defects; none
  blocked install or inference.

## 3. Compatibility check

- `torch.cuda.is_available() == True`
- `torch 2.14.0+cu130`, `vllm 0.36.0`
- compute capability `(7, 5)` → the notebook flagged the pre-Ampere warning
  (FlashInfer may be unavailable). **Despite the warning, the server started and
  served correctly.** The actual attention backend used was not captured (vLLM
  logs were not inspected) — recorded as a limitation and a Phase 2/5 task.

## 4. Model

- Primary `Qwen/Qwen2.5-7B-Instruct-AWQ` downloaded successfully (no fallback).
- Size: **5.58 GB**, 12 files, snapshot `b25037543e9394b818fdfca67ab2a00ecc7dd641`.
- Quantization: **AWQ (INT4)**.
- Disk after download: 11.84 GB used / 109.09 GB free.

## 5. Server

Command:

```
vllm serve Qwen/Qwen2.5-7B-Instruct-AWQ --quantization awq \
  --served-model-name qwen2.5-7b-instruct --host 0.0.0.0 --port 8000 \
  --gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 \
  --enable-prefix-caching --disable-log-requests
```

- **`ready_s: 140.0`** (model load + server start)
- `GET /v1/models` → `qwen2.5-7b-instruct`, `max_model_len: 8192`,
  root `Qwen/Qwen2.5-7B-Instruct-AWQ`.

## 6. Inference

- **Non-streaming:** `finish_reason: stop`,
  usage `completion_tokens=129, prompt_tokens=47, total_tokens=176`.
- **Streaming:** `first_chunk_s: 0.188`, 56 chunks,
  usage `completion_tokens=57, prompt_tokens=38, total_tokens=95`.
  (The terminal `[DONE]` marker is implicit through the OpenAI client; it was
  not explicitly captured.)

## 7. First benchmark (concurrency = 1)

GPU snapshot columns: `memory.used, memory.total, util%, temp°C, power W`.

| Prompt | chars | max_tokens | output_tokens | TTFT (s) | E2E (s) | TPOT (s) | output tok/s |
|---|---|---|---|---|---|---|---|
| short | 26 | 16 | 2 | 0.0500 | 0.0711 | 0.0211 | 28.12 |
| medium | 42 | 120 | 67 | 0.0684 | 1.5848 | 0.0230 | 42.28 |
| long | 223 | 500 | **500 (cap hit)** | 0.0956 | 11.9071 | 0.0237 | 41.99 |

```json
{"model": "Qwen/Qwen2.5-7B-Instruct-AWQ", "quantization": "awq", "max_model_len": 8192, "gpu_memory_utilization": 0.85, "max_num_seqs": 8, "concurrency": 1, "results": [{"prompt": "short", "prompt_chars": 26, "max_tokens": 16, "output_tokens": 2, "ttft_s": 0.05, "e2e_s": 0.0711, "tpot_s": 0.0211, "output_tokens_per_s": 28.12}, {"prompt": "medium", "prompt_chars": 42, "max_tokens": 120, "output_tokens": 67, "ttft_s": 0.0684, "e2e_s": 1.5848, "tpot_s": 0.023, "output_tokens_per_s": 42.28}, {"prompt": "long", "prompt_chars": 223, "max_tokens": 500, "output_tokens": 500, "ttft_s": 0.0956, "e2e_s": 11.9071, "tpot_s": 0.0237, "output_tokens_per_s": 41.99}]}
```

- **GPU before:** `11865 / 15360 MiB` (77%), util 100%, 64 °C, 67.0 W
- **GPU after:** `11865 / 15360 MiB` (77%), util 100%, 68 °C, 65.5 W
- **Headroom:** ~3.4 GB unused at `max_model_len=8192`, `max_num_seqs=8`.

## 8. vLLM metrics

`GET /metrics` exposed real series, including:

```
vllm:num_requests_running{...} 0.0
vllm:num_requests_waiting{...} 0.0
vllm:kv_cache_usage_perc{...} 0.0
vllm:prefix_cache_queries_total{...} 240.0
vllm:prompt_tokens_total{...} 240.0
```

## 9. Cleanup

`vllm stopped` — server terminated cleanly.

## 10. Acceptance impact

| Criterion | State |
|---|---|
| AC-1.1 model loads on target GPU | **PASS** |
| AC-1.2 vLLM serves real inference | **PASS** |
| AC-1.3 `/v1/chat/completions` works | **PASS** |
| AC-1.4 `/v1/completions` works | **NOT TESTED** (notebook exercised chat completions only) |
| AC-1.5 streaming works | **PASS** (`[DONE]` marker not explicitly captured) |
| AC-1.6 `/v1/models` works | **PASS** |
| AC-4.2 vLLM metrics collected | **PASS** |
| AC-5.1 TTFT / AC-5.2 TPOT / AC-5.5 output tok/s / AC-5.6 GPU util+memory | **PASS** (single run, concurrency 1) |
| AC-5.3 P50/P95/P99, AC-5.4 throughput ramp, AC-5.7 error rate under load | **NOT TESTED** (Phase 5) |
| AC-5.8 reproducible | **PARTIAL** (notebook is reproducible; only one run) |

## 11. Limitations and follow-ups

1. **Attention backend not captured** — record it from vLLM logs in Phase 2/5.
2. **Single run, concurrency 1** — no percentiles, no throughput ramp, no
   saturation. Phase 5 owns this.
3. **Long prompt hit the 500-token cap** — long-output behaviour not measured.
4. **Gateway not involved** — all results are direct-to-vLLM; proxy overhead,
   auth, rate limiting, and error handling are unmeasured. Phase 2.
5. **Colab pip conflicts** — environmental; not a platform defect.
6. **No failure scenarios** (OOM, upstream down, timeouts) — Phase 6.
7. **`[DONE]` not explicitly captured** — capture it in Phase 2 integration tests.

## 12. Phase 0 risks retired

- **R2/R4/R5** (model fits, GPU validation real, HF reachable): **retired**.
- **R1** (vLLM 0.36.0 too new): **downgraded** — works on T4; rollback to 0.35.0
  not needed unless Phase 5 finds issues.
- **R1 (backend visibility)** and **R9/R10** (proxy overhead, token limiting):
  remain open, owned by Phase 2/5.
