# 01 — Environment & Constraints

Measured in the working sandbox on **2026-12-29**. Commands used: `uname`,
`lscpu`, `free -h`, `df -h`, `nvidia-smi`, `nvcc --version`, `python3 --version`,
`docker --version`, `curl` reachability probes.

## 1. Measured facts

| Resource | Observed | Consequence |
|---|---|---|
| OS | Debian 12 bookworm, kernel 6.1.158+, x86_64 | Standard Linux target; container-friendly |
| CPU | 2 vCPU | Enough for gateway unit tests and a fake-upstream integration suite; not enough for meaningful inference benchmarks |
| RAM | 3.8 GiB | Cannot load any real LLM locally |
| Disk | 20 GiB free | Enough for code, images layers, and small result sets; not for model weights |
| GPU | none | **No GPU validation possible here** |
| CUDA | not installed | vLLM cannot run |
| Docker | not installed | No local image build or compose validation |
| Python | 3.11.2 | Satisfies vLLM `>=3.11,<3.15` |
| pip / PyPI | reachable | Dependencies installable |
| GitHub | reachable | CI, releases, repo operations available |
| Hugging Face | **unreachable** | Cannot download models or verify HF assets from here |
| Colab / RunPod | **unreachable** | Cannot drive those environments from here; user runs Phase 1/3 steps |

## 2. Constraints this imposes on the plan

1. **Separation of CPU-testable and GPU-gated work.** Everything about the gateway
   (auth, validation, rate limiting, streaming proxying, metrics, error mapping)
   must be testable against a fake vLLM. GPU behavior is a separate, explicitly
   gated phase.
2. **Honest status labels.** Until Phase 1 runs on a real GPU, every GPU-related
   acceptance item is `NOT TESTED`. No inferred or assumed GPU results.
3. **vLLM version discipline.** The platform pins `vllm==0.36.0` (see
   [04-technology-decisions.md](04-technology-decisions.md)). Because this release
   is only days old at the time of writing, the build must be reproducible and the
   rollback pin (`0.35.0`) must be documented.
4. **Docker is authored, not executed, in this sandbox.** Dockerfiles and compose
   files are reviewed statically; first execution happens on the GPU host or CI.
5. **No local model artifacts.** Model weights are never committed and never
   downloaded in this sandbox.

## 3. Reference environments for later phases

| Phase | Environment | Purpose | Reachable from sandbox? |
|---|---|---|---|
| A | Google Colab | GPU inspection, vLLM install, model load, first benchmark | No (user-driven) |
| B | RunPod | Primary GPU deployment (Docker, gateway, monitoring) | No (user-driven) |
| C | Hugging Face ZeroGPU | Public demo, isolated from production | No (user-driven) |

## 4. Assumptions to validate in Phase 1

- Colab GPU model and memory (free tier is typically a T4 16 GB; must be measured,
  not assumed).
- CUDA/driver compatibility with `torch==2.14.0` and vLLM 0.36.0.
- Whether the chosen model + quantization fits in the observed GPU memory after KV
  cache reservation.
- Actual TTFT/TPOT under real load, which determines gateway defaults for
  timeouts and concurrency.

## 5. Environment checks to run first in Phase 1 (Colab)

```python
# notebook cell — environment inspection
import platform, shutil, subprocess, sys
print("python:", sys.version)
print("platform:", platform.platform())
!nvidia-smi
!nvcc --version
!python -c "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda, 'avail', torch.cuda.is_available())"
!free -h && df -h
```

The output of this cell is the evidence base for model selection.
