# Security — threat model, mitigations, and current status

Maintained since Phase 0 (`docs/phase0/05-threat-model.md` is the original
analysis); this page is the living summary required by AC-6.3.

## Trust boundaries

```
internet ──► RunPod proxy (TLS edge, per-pod URL)
                │  only template-exposed ports reachable
                ▼
        pod (Linux, root) ── 127.0.0.1 network ──► vLLM :8000 (no published port)
                │
                ▼
        gateway :8002 (authN/AuthZ, validation, rate limit, allowlist)
                ▲
        clients hold vllm_live_* keys (stored as SHA-256 hashes on disk)
```

## Threats → mitigations → status

| # | Threat | Mitigation | Where enforced | Status |
|---|---|---|---|---|
| T1 | Stolen/leaked API key | Keys are hashed at rest; revocation CLI; per-key RPM/TPM token buckets | `gateway/keys.py`, `rate_limit.py` | MITIGATED (revocation drill in Phase 6) |
| T2 | Unauthenticated access | Bearer required on all inference routes; 401 otherwise | `gateway/auth.py` | MITIGATED (38 tests + pod drill) |
| T3 | Prompt/body abuse (oversize, wrong model) | max_prompt_chars 30k, max_prompt_tokens 8k est, max_output_tokens cap, model allowlist | `gateway/validation.py` | MITIGATED (drill) |
| T4 | DoS by request flood | Per-key RPM/TPM buckets → 429 + Retry-After | `rate_limit.py` | MITIGATED (AC-2.3 live + storm drill) |
| T5 | vLLM exposed to internet | Compose: no published ports on vllm; pod template exposes only 8001 (RunPod port agent) — gateway/vLLM are pod-internal unless explicitly exposed | `infrastructure/docker/docker-compose.yml` (reviewed Phase 6) | MITIGATED (AC-6.2) |
| T6 | Secrets in repository | Pinned deps, no .env committed, keys minted at runtime only; secret scan in CI (`tools/secret_scan.py --history`) + pip-audit | CI jobs | MITIGATED (AC-6.1) |
| T7 | Prompt-injection → system abuse | Gateway treats prompts as opaque content; no tool execution server-side; output caps bound cost | design | ACCEPTED (LLM-level injection is out of scope for this platform layer) |
| T8 | Upstream compromise/down | Gateway returns structured 5xx; alerts (GatewayDown/VLLMDown/UpstreamUnavailable) fire via Prometheus | Phase 4 alerts | MITIGATED (drill Phase 6) |
| T9 | GPU memory exhaustion (OOM) | gmem cap 0.94, max-num-seqs 8, max-model-len 8192 bound KV memory | vLLM flags (measured Phase 5) | ACCEPTED IN WRITING: forced-OOM drill not performed (unsafe on shared card); caps are the control |
| T10 | Key pressed into logs/chat | Runbook pattern: keys printed once at mint, never pasted to chat; env-passthrough to scripts | operator procedure | MITIGATED (Phase 3 incident #1 led to rotation + this rule) |

## Unresolved risks (accepted in writing, 2026-12-31)

1. **Transport TLS inside the pod is out of scope** — RunPod proxy terminates
   TLS at the edge; pod-internal traffic is plain HTTP on localhost. Accepted
   for single-tenant validation pods; a production multi-tenant deployment
   (D3: RTX 4090 host) must add mTLS or a private network segment.
2. **In-memory rate limiter resets on gateway restart** (D5: Redis documented
   as the production path) — accepted for validation phases.
3. **Forced GPU-OOM drill not executed** — see T9.
4. **Docker-in-pod compose validation (AC-3.7)** remains NOT TESTED on a pod
   (no DinD); compose config is CI-validated and the native stack is the
   validated deployment path.
