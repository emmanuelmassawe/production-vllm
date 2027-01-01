# LinkedIn content — features + project sections

Copy-paste blocks for your LinkedIn profile. Short = the "Featured" box;
long = the "Projects" section. Emojis kept minimal for LinkedIn's cleaner look.

---

## FEATURED (pin 1–3 items)

### Featured item 1 — the repo

**Title:** production-vllm — secure vLLM inference platform (validated on real GPUs)

**URL:** https://github.com/emmanuelmassawe/production-vllm

**Description (fits the Featured card):**

Production-oriented LLM inference platform: a secure FastAPI gateway
(hashed API keys, per-key RPM/TPM rate limits, model allowlist, streaming,
Prometheus metrics, 38 tests) in front of pinned vLLM serving
Qwen2.5-7B-Instruct-AWQ. Validated end-to-end on real GPUs (T4 → A5000):
smoke 9/9, gateway overhead 5–8 ms, concurrency ramp to 16 (~850 tok/s),
config experiments with an adopt/reject rule, security drills, live
Prometheus + Grafana, and a public streaming demo. 39/39 acceptance
criteria closed with recorded evidence — no fabricated numbers.

### Featured item 2 — the live demo

**Title:** LIVE demo — Qwen 7B (AWQ) on RunPod Serverless + HF Spaces

**URL:** https://huggingface.co/spaces/emmanuellelo/qwen-awq-demo

**Description:**

Public streaming chat demo. Zero idle GPU cost: a free CPU-tier Space
fronts a RunPod Serverless vLLM worker (scale-to-zero). Cold start ~78 s,
warm ~0.6 s. Demo-scoped credentials, isolated from the production stack.

### Featured item 3 (optional) — the readiness review

**Title:** Production Readiness Review (sign-off doc)

**URL:** https://github.com/emmanuelmassawe/production-vllm/blob/main/docs/phase8/README.md

**Description:**

How an inference platform earns a "ready" verdict honestly: 39 acceptance
criteria classified with evidence, critical unresolved items listed (rate
limiter persistence, in-pod TLS, model-quality evals), and a 9-step
production launch checklist.

---

## PROJECTS section entry

**Title:** production-vllm — secure vLLM inference & serving platform

**Sub-title:** Solo engineer · Dec 2025 · vLLM · FastAPI · Prometheus · Grafana · RunPod · Hugging Face

**URL:** https://github.com/emmanuelmassawe/production-vllm

**Description (LinkedIn allows 2,000 characters — this is ~1,900):**

Built a production-oriented LLM inference platform in 9 evidence-gated
phases (0→8) for ≈ $1.31 of a $10 budget — every number below comes from
real GPU runs, nothing fabricated.

WHAT IT IS
A secure FastAPI gateway in front of pinned vLLM serving
Qwen2.5-7B-Instruct-AWQ (INT4): SHA-256-hashed API keys with per-key
RPM/TPM token buckets (429 + Retry-After), model allowlist, input
validation, SSE streaming, request-ID JSON logs, and a locked metrics
contract enforced by tests. 38 unit/integration/security tests; CI runs
lint, types, tests, pip-audit, Docker image build, and a full-git-history
secret scan on every push.

HOW IT WAS VALIDATED
• Inference: smoke suite 9/9 across three pod sessions (chat, completions,
  streaming with [DONE], models allowlist, auth 401, 429 rate limit).
• Performance: concurrency ramp 1→16 — TTFT 34–59 ms at conc 1, TPOT
  7.8–8.5 ms stable, aggregate ceiling ~850 tok/s; proxy overhead 5–8 ms.
• Tuning: measured experiments with an explicit adopt rule — gpu-memory
  0.94 ADOPTED (long-prompt p95 −51%, throughput +70%), max-num-seqs 16
  REJECTED (compute-bound evidence).
• Observability: Prometheus 3.17 + Grafana 13.4 live on the pod — 3
  scrape targets up, 9 alert rules, 2 dashboards (gateway API traffic,
  vLLM engine/GPU).
• Security & reliability: drills on the live stack — revoked keys → 401,
  oversized prompts → 400, CORS deny, rate-limit storm (429 + Retry-After
  29), upstream-down → structured 503; rollback dry-run exit 0; secret
  scan clean incl. full git history.
• Public demo: HF Spaces (free CPU tier) → RunPod Serverless vLLM worker
  (scale-to-zero, per-ms billing) — cold start ~78 s, warm ~0.6 s,
  demo-scoped credentials isolated from production.

WHAT I LEARNED / SHIPPED
• RunPod network volumes crawl on random-file I/O — venvs belong on
  pod-local disk; uv cuts vLLM installs from 15+ min to ~2.5.
• AWQ needs compute capability ≥ 7.5 (V100 rejected at engine-config time).
• Grafana cfg:default.* args lose to the config-file layer — env vars win.
• Evidence-first discipline: every acceptance criterion closed on recorded
  output (39/39; review signed off), with 7 ADRs and full troubleshooting
  trail.

Links: repo (above) · live demo · review doc
Stack: Python 3.11 · FastAPI · vLLM 0.36 · Prometheus · Grafana ·
pytest · Docker · GitHub Actions · RunPod · HF Spaces

---

## POST (optional — announce the launch)

🚀 Shipped: an evidence-first LLM inference platform.

A secure FastAPI gateway in front of vLLM (Qwen2.5-7B-AWQ): hashed API
keys, per-key rate limits, model allowlist, SSE streaming, Prometheus +
Grafana with 9 alerts — validated on real GPUs (T4 → A5000) across 9
gated phases:

• smoke 9/9 ×3 sessions, gateway overhead 5–8 ms
• concurrency ramp 1→16, ~850 tok/s ceiling, TPOT 7.8–8.5 ms
• tuning by measurement: gpu-mem 0.94 adopted (long-prompt p95 −51%)
• security drills on the live stack (revocation, 429 storm, upstream
  failure → structured 503)
• public streaming demo: CPU Space → RunPod Serverless (scale-to-zero,
  $0 idle)

Every acceptance criterion closed on recorded GPU evidence — 39/39, zero
fabricated numbers, total spend ≈ $1.31.

Repo: https://github.com/emmanuelmassawe/production-vllm
Demo: https://huggingface.co/spaces/emmanuellelo/qwen-awq-demo

#LLM #MLOps #vLLM #FastAPI #Prometheus #AIInfrastructure

---

## Tips

1. Featured box: pin the repo + the demo (2 items is cleaner than 3).
2. Projects: use the long entry; keep the sub-title skills in the same
   order LinkedIn indexes them.
3. The post works best with one screenshot: the GitHub README render
   (mermaid diagrams) or the demo chat mid-stream.
4. Skills section: add "vLLM", "FastAPI", "Prometheus", "LLM Inference",
   "Performance Benchmarking" so recruiters' searches match.
