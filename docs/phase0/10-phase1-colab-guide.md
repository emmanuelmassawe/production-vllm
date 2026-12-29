# 10 — Phase 1 Colab Validation Guide

**Approved decisions:** model `Qwen/Qwen2.5-7B-Instruct-AWQ` (AWQ INT4) · Colab
**free T4 only** · production GPU target RTX 4090 24 GB · vLLM `0.36.0`
(rollback `0.35.0`).

**Cost:** $0 (free tier). **Time:** 30–60 min including download and model load.

## Deliverable

- `benchmarks/notebooks/phase1_colab_validation.ipynb` — run this.
- `benchmarks/notebooks/build_phase1_notebook.py` — regenerates the notebook
  (edit the cells there, then re-run the builder).

## Run steps

1. Go to <https://colab.research.google.com> → **File → Upload notebook** →
   select `phase1_colab_validation.ipynb` from this repo.
2. **Runtime → Change runtime type → GPU → T4**.
3. **Runtime → Run all.** Cells run in order:
   - 00 environment inspection
   - 01 install `vllm==0.36.0`
   - 02 compute-capability check
   - 03–04 model selection + download
   - 05–06 start vLLM and wait for readiness
   - 07 non-streaming inference
   - 08 streaming (SSE)
   - 09 first benchmark (TTFT / TPOT / E2E / tokens per second, GPU memory)
   - 10 vLLM Prometheus metrics
   - 11 cleanup
4. Copy the **final report cell** (cell 12) into a text file and paste the filled
   report back to the chat.

## While it runs: what to expect

| Cell | Expected | If it fails |
|---|---|---|
| 00 | T4, 15–16 GB, driver/CUDA printed | report; if GPU is not T4, say so |
| 01 | `returncode: 0`, `vllm: 0.36.0`, `torch: 2.14.0` | **stop**; paste error. Do not downgrade |
| 02 | compute capability `(7, 5)` with a pre-Ampere warning | expected on T4; we plan for XFormERS fallback |
| 03–04 | primary AWQ repo downloads | fallback to GPTQ INT4 is automatic but **must be reported** |
| 05–06 | `ready_s` printed, model listed | report log tail; this is the key finding if vLLM 0.36 + T4 is incompatible |
| 07–08 | real text + streamed chunks | report error |
| 09 | `BENCHMARK_JSON=...` | report error |
| 10 | `vllm:` metric lines | report if missing |
| 11 | stopped cleanly | report if not |

## Known risks this run must resolve

1. **vLLM 0.36.0 on Turing (sm_75).** FlashInfer may not support T4. If cell 05/06
   fails with a kernel/backend error, the report should contain that error. The
   fallback (XFormERS + eager) will be considered **only after** the failure is
   reported.
2. **Memory.** 7B AWQ ≈ 4.5–5 GB of weights; T4 has ~15 GB usable. `0.85` GPU
   memory utilization plus `max_model_len=8192` should fit. Cell 09 prints memory
   before/after so we can verify headroom.
3. **Free-tier session limits.** Long downloads may hit idle/session caps. Keep
   the session active; if disconnected, resume and re-run from cell 04.
4. **Disk.** Weights are large; cell 04 prints disk usage.

## Rules

- **No paid compute.** If the free T4 cannot complete the validation, stop and
  report — do not switch to a paid tier without approval.
- **Do not edit benchmark numbers.** Paste raw output.
- **Do not deploy anything.** Phase 1 is validation only.
- Report failures verbatim; they are the most useful output.

## After the run

Paste the filled report back. The agent will then write a Phase 1 validation
report (`benchmarks/results/phase1-validation-report.md` or the chat) and ask for
approval to start Phase 2 (gateway implementation).
