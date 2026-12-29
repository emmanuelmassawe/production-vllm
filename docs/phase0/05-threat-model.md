# 05 — Threat Model

Scope: the API gateway, the vLLM service, the key store, metrics endpoints, and
the deployment host. Status: Phase 0 proposal. This will be maintained in
`docs/security.md` during implementation.

## 1. Assets

| Asset | Value | Owner |
|---|---|---|
| API keys | access to paid GPU inference | platform operator |
| Prompt/output content | potentially sensitive user data | client applications |
| GPU capacity | expensive, finite | platform operator |
| vLLM admin endpoint | full inference control if exposed | platform operator |
| Metrics/logs | operational intelligence | platform operator |
| Model weights | licensed IP, large download | platform operator |

## 2. Trust boundaries

1. **Client ↔ gateway** (public, untrusted): HTTPS expected; auth required.
2. **Gateway ↔ vLLM** (internal container network): trusted but authenticated by
   network isolation; gateway still sends a request ID.
3. **Prometheus ↔ targets** (internal): trusted; no auth by default — mitigate by
   network isolation (no published ports).
4. **Host ↔ containers**: container escape is out of scope; use non-root and
   minimal images.

## 3. Attack surfaces

| # | Surface | Threats | Mitigations | Residual risk |
|---|---|---|---|---|
| A1 | `POST /v1/chat/completions` | key theft/replay, abuse, cost blowup, prompt injection via app integration | Bearer auth, per-key limits, concurrency cap, body/prompt/token limits, no auto-retry | stolen key until revoked; legitimate key holder abuse |
| A2 | Key store file | offline hash cracking, leakage | salted SHA-256, file permissions 0600, never in Git, mount as secret | high-entropy keys resist cracking; file read by host admin |
| A3 | Gateway logs | sensitive data leakage | structured logs without keys/prompts/tokens; request IDs only | operational metadata exposure |
| A4 | vLLM `:8000` | full inference control if exposed | internal Docker network, no host publish, firewall | container network misconfiguration |
| A5 | `/metrics` | information leakage, DoS via scrape cost | not public; scrape only from Prometheus; bound cardinality | metric cardinality growth |
| A6 | `/health`, `/ready` | probing | unauthenticated but information-light | service discovery by attackers |
| A7 | CORS | cross-site credential use | deny-all default, explicit allowlist | misconfiguration |
| A8 | Request body | memory exhaustion, parser abuse | body-size cap, schema validation, timeouts | slowloris-style connection exhaustion (host-level) |
| A9 | Streaming connection | connection exhaustion, idle hold | idle timeout, concurrency cap, bounded buffers | upstream slow-stream abuse |
| A10 | Container images | supply chain | pinned base images, pinned deps, digest pinning, scanning | zero-day in dependencies |
| A11 | GPU host | crypto/other tenants on shared GPU | use trusted cloud, secure cloud option | shared-tenant side channels (out of scope) |
| A12 | Prompt injection (app-level) | indirect prompt injection against client apps | gateway is a proxy and does not add instructions; document that clients must treat model output as untrusted | model behavior is not controllable |

## 4. Security controls mapped to requirements

- Auth: FR-2.x; keys hashed at rest, constant-time compare, revocation, expiry.
- Validation: FR-3.x; body size, prompt length, token cap, model allowlist.
- Rate limiting/concurrency: FR-4.1, FR-3.6.
- Error normalization: FR-5.3; no internal detail leakage.
- Network isolation: FR-7.2; vLLM not public.
- Scanning: FR-9.3; dependency + container scans in CI.
- Secrets: FR-9.1; env-based, `.env` gitignored.

## 5. Abuse and cost-protection scenarios

| Scenario | Detection | Response |
|---|---|---|
| One key hammers the API | rate-limit counters, RPM/TPM metrics | `429`, alert on rate-limit event rate |
| Key leaked and used externally | usage anomaly per key | revoke key, issue new |
| Prompt designed to maximize output tokens | max_tokens cap, TPM limit | `400`/`429`, cap output |
| Huge request body | body-size middleware | `413` |
| Upstream hung | timeout + idle timeout | `504`, slot release, metric |
| vLLM OOM / GPU exhaustion | readiness probe, vLLM metrics | `503`, runbook, no auto-retry |

## 6. Residual risks (accepted or deferred)

1. Single-replica rate limiting (documented; Redis path deferred).
2. No HA; host failure means downtime until restart.
3. Prompt injection is an application-level concern; the gateway cannot prevent
   model-level manipulation.
4. GPU shared-tenant side channels are out of scope.
5. DCGM metrics may be unavailable on some hosts.

## 7. Security test plan (Phase 2/6)

- Missing key → 401; malformed key → 401; revoked key → 401.
- Unknown model → 400; oversized body → 413; over-limit prompt/max_tokens → 400.
- RPM and TPM exhaustion → 429 + `Retry-After`.
- Concurrency exhaustion → 429/503 without deadlock.
- Upstream down → 502/503 with normalized error; no stack trace.
- Log inspection: no key material or prompt text in logs.
