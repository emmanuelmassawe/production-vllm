#!/usr/bin/env python3
"""Generate the Phase 1 Colab validation notebook.

Usage:
    python benchmarks/notebooks/build_phase1_notebook.py

Writes `phase1_colab_validation.ipynb` next to this script. Keeping the generator
in the repo makes the notebook reproducible and easy to edit without hand-editing
ipynb JSON.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "phase1_colab_validation.ipynb"

METADATA = {
    "kernelspec": {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    },
    "language_info": {
        "name": "python",
        "version": "3.11",
        "pygments_lexer": "ipython3",
    },
}

MARKDOWN = [
    """# Phase 1 — GPU & Model Validation (Colab, free T4)

Purpose: retire the Phase 0 unknowns R1, R2, R4, R5 with **real measurements**:
GPU/CUDA, pinned vLLM 0.36.0, Qwen2.5-7B-Instruct AWQ loading, real inference,
streaming, and a first benchmark.

**Cost:** free tier only ($0). **Time:** model load is the long pole (10–25 min
depending on download).

## How to run

1. Open https://colab.research.google.com → **File → Upload notebook** → select
   `phase1_colab_validation.ipynb` (or open it from the repo).
2. **Runtime → Change runtime type → T4 GPU**.
3. Run cells **in order** with **Runtime → Run all** (run cells individually if you
   want to inspect each).
4. If a cell fails, **stop** and paste the error back to the chat. Do not silently
   downgrade vLLM or switch models — report first.

## Approved decisions (Phase 0 gate)

| Decision | Value |
|---|---|
| Validation model | `Qwen/Qwen2.5-7B-Instruct-AWQ` (AWQ INT4) |
| Validation hardware | Colab free T4 (16 GB) — measure, do not assume |
| Production GPU target | RTX 4090 24 GB |
| vLLM version | `0.36.0` (rollback candidate `0.35.0`) |

## What to paste back

The last cell is the report template. Copy the whole cell and fill it with the
cell outputs (GPU info, install result, load time, benchmark JSON, metrics
sample). That is the Phase 1 evidence.""",

    """## 00 — Environment inspection

Measured facts first. Model selection depends on this output.""",

    """## 01 — Install pinned vLLM

Installs exactly `vllm==0.36.0`. This pulls `torch==2.14.0`. If this fails, the
failure itself is the finding — stop and report.""",

    """## 02 — CUDA / compute-capability compatibility check

T4 is Turing (compute capability 7.5). Some vLLM 0.36 kernels (FlashInfer) target
Ampere+. This cell tells us whether we must use a fallback attention backend.
**Read the output before starting the server.**""",

    """## 03 — Model selection and reachability

Primary: `Qwen/Qwen2.5-7B-Instruct-AWQ`. If the primary repo is unavailable, the
cell tries a documented fallback and says so explicitly.""",

    """## 04 — Download model weights

Large download. Free Colab disk is limited; the cell prints the snapshot path and
disk usage.""",

    """## 05 — Start the vLLM OpenAI server

Starts `vllm serve` in the background with an explicit, documented configuration.
Every flag is chosen for a reason (see comments).""",

    """## 06 — Wait for readiness

Polls `/health` and `/v1/models`. Model load time is recorded — this is a Phase 5
input (model loading overhead).""",

    """## 07 — Non-streaming inference check

A real request through the OpenAI-compatible API. Confirms the model actually
generates, not just that the port is open.""",

    """## 08 — Streaming (SSE) check

Confirms token-by-token streaming and the terminal `[DONE]` chunk. Records
time-to-first-chunk.""",

    """## 09 — First benchmark (concurrency = 1)

Measures TTFT, TPOT, E2E latency, output tokens, and tokens/second for short,
medium, and long prompts. Also captures GPU memory and utilization. **These are
real measurements; do not edit the numbers.**""",

    """## 10 — vLLM Prometheus metrics

Confirms `/metrics` exposes vLLM internals (prompt tokens, generation tokens,
queue time) — the basis for Phase 4 dashboards.""",

    """## 11 — Cleanup

Stops the server so the free-tier session releases the GPU.""",
]

CODE = [
    '''import os
import platform
import shutil
import subprocess
import sys

print("python:", sys.version)
print("platform:", platform.platform())
print("machine:", platform.machine())
print("cpu_count:", os.cpu_count())
print("disk_root:", shutil.disk_usage("/"))
print("disk_content:", shutil.disk_usage("/content"))
try:
    import psutil
    vm = psutil.virtual_memory()
    print("ram_total_gb:", round(vm.total / 1e9, 2))
    print("ram_available_gb:", round(vm.available / 1e9, 2))
except ImportError:
    print("psutil: not installed (optional)")

print("\\n--- nvidia-smi ---")
r = subprocess.run(["nvidia-smi"], capture_output=True, text=True)
print(r.stdout or r.stderr)

print("--- nvidia-smi (driver/cuda) ---")
r = subprocess.run(
    ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,compute_cap",
     "--format=csv"],
    capture_output=True, text=True,
)
print(r.stdout or r.stderr)

print("--- nvcc ---")
r = subprocess.run(["nvcc", "--version"], capture_output=True, text=True)
print(r.stdout or r.stderr or "nvcc not found")''',

    '''import subprocess
import sys
import time

t0 = time.time()
r = subprocess.run(
    [sys.executable, "-m", "pip", "install", "vllm==0.36.0"],
    capture_output=True, text=True,
)
print("elapsed_s:", round(time.time() - t0, 1))
print("returncode:", r.returncode)
print("--- stdout tail ---")
print(r.stdout[-4000:])
print("--- stderr tail ---")
print(r.stderr[-4000:])

if r.returncode != 0:
    raise SystemExit("vLLM install failed. Stop and report this output.")''',

    '''import torch
import vllm

print("torch:", torch.__version__)
print("torch.cuda.version:", torch.version.cuda)
print("cuda_available:", torch.cuda.is_available())
print("vllm:", vllm.__version__)

if torch.cuda.is_available():
    print("device:", torch.cuda.get_device_name(0))
    cc = torch.cuda.get_device_capability(0)
    print("compute_capability:", cc)
    print("total_memory_gb:", round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2))
    print("free_memory_gb:", round(torch.cuda.mem_get_info()[0] / 1e9, 2))
else:
    raise SystemExit("CUDA is not available. Stop and report.")

cc = torch.cuda.get_device_capability(0)
if cc < (7, 0):
    print("UNSUPPORTED: compute capability below 7.0. Stop and report.")
elif cc < (8, 0):
    print("WARNING: pre-Ampere (Turing, sm_%d%d)." % cc)
    print("FlashInfer may be unavailable. Plan B: XFORMERS attention + eager mode.")
    print("If the server fails to start, report the error before trying anything else.")
else:
    print("Ampere or newer: OK for vLLM 0.36.0.")''',

    '''PRIMARY_MODEL = "Qwen/Qwen2.5-7B-Instruct-AWQ"
PRIMARY_QUANT = "awq"
# Fallback ONLY if the primary repo is unavailable. Different quantization:
FALLBACK_MODEL = "Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4"
FALLBACK_QUANT = "gptq"

print("primary:", PRIMARY_MODEL, "quantization:", PRIMARY_QUANT)
print("fallback:", FALLBACK_MODEL, "quantization:", FALLBACK_QUANT)

import urllib.request
try:
    urllib.request.urlopen("https://huggingface.co", timeout=10)
    print("huggingface.co: reachable")
except Exception as exc:  # noqa: BLE001
    print("huggingface.co: NOT reachable ->", exc)
    raise SystemExit("Cannot download the model. Stop and report.")''',

    '''from huggingface_hub import snapshot_download

try:
    path = snapshot_download(PRIMARY_MODEL)
    MODEL = PRIMARY_MODEL
    QUANT = PRIMARY_QUANT
    print("downloaded primary model:", path)
except Exception as primary_exc:  # noqa: BLE001
    print("primary download failed:", primary_exc)
    print("trying documented fallback (GPTQ INT4, different quantization)...")
    path = snapshot_download(FALLBACK_MODEL)
    MODEL = FALLBACK_MODEL
    QUANT = FALLBACK_QUANT
    print("downloaded fallback model:", path)

import shutil
print("disk after download:", shutil.disk_usage("/content"))
print("USING_MODEL:", MODEL, "USING_QUANT:", QUANT)''',

    '''import os
import subprocess

LOG = "/content/vllm_server.log"
cmd = [
    "vllm", "serve", MODEL,
    "--quantization", QUANT,
    "--served-model-name", "qwen2.5-7b-instruct",
    "--host", "0.0.0.0",
    "--port", "8000",
    # Reserve headroom for activations/KV; tune in Phase 5.
    "--gpu-memory-utilization", "0.85",
    # Keep context modest on 16 GB so KV cache has room.
    "--max-model-len", "8192",
    # Conservative concurrency for a first validation; tune under load later.
    "--max-num-seqs", "8",
    # Reuse KV across requests with shared prefixes (safe for a single model).
    "--enable-prefix-caching",
    # Less log noise; we still capture errors.
    "--disable-log-requests",
    # Turing fallback if needed: "--enforce-eager",
]
if os.environ.get("VLLM_ATTENTION_BACKEND"):
    cmd += ["--attention-backend", os.environ["VLLM_ATTENTION_BACKEND"]]

print(" ".join(cmd))
log_fh = open(LOG, "w")
proc = subprocess.Popen(cmd, stdout=log_fh, stderr=subprocess.STDOUT, env=os.environ)
print("vllm pid:", proc.pid)
print("log:", LOG)''',

    '''import json
import time
import urllib.request

t0 = time.time()
ready = False
while time.time() - t0 < 1200:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=3) as resp:
            if resp.status == 200:
                ready = True
                break
    except Exception:
        pass
    time.sleep(5)

if not ready:
    print("TIMEOUT after 1200s. Tail of server log:")
    print(open(LOG).read()[-4000:])
    raise SystemExit("vLLM did not become ready. Report the log tail.")

load_s = round(time.time() - t0, 1)
print("ready_s:", load_s)
with urllib.request.urlopen("http://127.0.0.1:8000/v1/models", timeout=5) as resp:
    print("models:", resp.read().decode())''',

    '''from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="EMPTY")

resp = client.chat.completions.create(
    model="qwen2.5-7b-instruct",
    messages=[{
        "role": "user",
        "content": "In one paragraph, explain the difference between static batching and continuous batching for LLM inference.",
    }],
    max_tokens=200,
    temperature=0.2,
)
print(resp.choices[0].message.content)
print("finish_reason:", resp.choices[0].finish_reason)
print("usage:", resp.usage)''',

    '''import time

t0 = time.time()
stream = client.chat.completions.create(
    model="qwen2.5-7b-instruct",
    messages=[{"role": "user", "content": "Count from 1 to 10."}],
    max_tokens=120,
    stream=True,
    stream_options={"include_usage": True},
)
first_chunk_s = None
chunks = 0
text = ""
for chunk in stream:
    if first_chunk_s is None:
        first_chunk_s = time.time() - t0
    if chunk.choices:
        delta = chunk.choices[0].delta.content
        if delta:
            chunks += 1
            text += delta
    if chunk.usage:
        print("usage:", chunk.usage)
print("text:", text)
print("first_chunk_s:", None if first_chunk_s is None else round(first_chunk_s, 3))
print("chunks:", chunks)''',

    '''import json
import statistics
import subprocess
import time

PROMPTS = {
    "short": "Reply with exactly: ready.",
    "medium": "Explain what a KV cache is in 3 sentences.",
    "long": (
        "You are a systems engineer. Describe, in detail, how PagedAttention "
        "manages GPU memory for LLM inference, including the role of block tables, "
        "copy-on-write, and how this enables continuous batching. Aim for about "
        "300 words."
    ),
}

MAX_TOKENS = {"short": 16, "medium": 120, "long": 500}


def gpu_snapshot():
    r = subprocess.run(
        ["nvidia-smi",
         "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True,
    )
    return r.stdout.strip()


def run_one(name, prompt, max_tokens):
    t0 = time.time()
    ttft = None
    out_tokens = None
    stream = client.chat.completions.create(
        model="qwen2.5-7b-instruct",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=0.2,
        stream=True,
        stream_options={"include_usage": True},
    )
    for chunk in stream:
        if ttft is None:
            ttft = time.time() - t0
        if chunk.usage and chunk.usage.completion_tokens is not None:
            out_tokens = chunk.usage.completion_tokens
    e2e = time.time() - t0
    out_tokens = out_tokens or 0
    tpot = (e2e - ttft) / max(1, out_tokens - 1) if out_tokens > 1 else None
    return {
        "prompt": name,
        "prompt_chars": len(prompt),
        "max_tokens": max_tokens,
        "output_tokens": out_tokens,
        "ttft_s": round(ttft, 4),
        "e2e_s": round(e2e, 4),
        "tpot_s": None if tpot is None else round(tpot, 4),
        "output_tokens_per_s": round(out_tokens / e2e, 2) if e2e > 0 else None,
    }


print("gpu_before:", gpu_snapshot())
bench = []
for name, prompt in PROMPTS.items():
    result = run_one(name, prompt, MAX_TOKENS[name])
    bench.append(result)
    print(json.dumps(result))
print("gpu_after:", gpu_snapshot())

summary = {
    "model": MODEL,
    "quantization": QUANT,
    "max_model_len": 8192,
    "gpu_memory_utilization": 0.85,
    "max_num_seqs": 8,
    "concurrency": 1,
    "results": bench,
}
print("BENCHMARK_JSON=" + json.dumps(summary))''',

    '''import urllib.request

metrics = urllib.request.urlopen("http://127.0.0.1:8000/metrics", timeout=10).read().decode()
keep = [ln for ln in metrics.splitlines()
        if ln.startswith("vllm:") or "num_requests" in ln or "prompt_tokens" in ln
        or "generation_tokens" in ln or "queue" in ln]
print("\\n".join(keep[:40]) if keep else metrics[:3000])''',

    '''proc.terminate()
try:
    proc.wait(timeout=20)
    print("vllm stopped")
except Exception as exc:  # noqa: BLE001
    print("terminate timed out; killing:", exc)
    proc.kill()''',
]

REPORT_TEMPLATE = """# Phase 1 Report — fill in from the cell outputs

**Date:** YYYY-MM-DD
**Colab runtime:** <T4 / other>
**Session type:** free / paid

## 00 Environment
- python:
- nvidia-smi:
- driver / CUDA:
- GPU name / memory:
- compute capability:
- RAM / disk:

## 01 vLLM install
- returncode:
- elapsed_s:
- vllm version:
- torch version / cuda:
- cuda_available:

## 02 Compatibility
- compute capability:
- pre-Ampere warning?:
- backend used:

## 03–04 Model
- primary available?:
- fallback used? (yes/no + which):
- snapshot path:
- disk after download:

## 05–06 Server
- command:
- ready_s:
- /v1/models output:

## 07 Non-streaming
- response:
- finish_reason:
- usage:

## 08 Streaming
- first_chunk_s:
- chunks:
- usage:

## 09 Benchmark
```
BENCHMARK_JSON=...
```
- gpu_before:
- gpu_after:

## 10 Metrics
- sample lines:

## 11 Cleanup
- stopped cleanly?:

## Notes / failures
- <anything unexpected, warnings, errors>

## Verdict
- [ ] Model loads on this GPU
- [ ] Real inference works
- [ ] Streaming works
- [ ] Metrics exposed
- [ ] Benchmarks captured
- Blockers:
"""


def build() -> dict:
    if len(MARKDOWN) != len(CODE) + 1:
        raise SystemExit(
            f"cell mismatch: {len(MARKDOWN)} markdown, {len(CODE)} code"
        )
    cells = [{"cell_type": "markdown", "metadata": {}, "source": [MARKDOWN[0]]}]
    for md, code in zip(MARKDOWN[1:], CODE):
        cells.append({"cell_type": "markdown", "metadata": {}, "source": [md]})
        cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": [line + "\n" for line in code.splitlines()],
            }
        )
    cells.append(
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [REPORT_TEMPLATE],
        }
    )
    return {"cells": cells, "metadata": METADATA, "nbformat": 4, "nbformat_minor": 5}


def main() -> None:
    nb = build()
    OUT.write_text(json.dumps(nb, indent=1) + "\n")
    print(f"wrote {OUT} with {len(nb['cells'])} cells")


if __name__ == "__main__":
    main()
