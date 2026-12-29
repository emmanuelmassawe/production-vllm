# 03 — Architecture (HLD & LLD)

Proposal for approval. Diagrams are Mermaid; render with any Mermaid viewer.

## 1. High-Level Design

```mermaid
flowchart TB
    subgraph PUBLIC["Public network"]
        CLIENT["Client applications\n(SDK, curl, OpenAI client)"]
    end

    subgraph EDGE["Gateway tier"]
        GW["FastAPI API Gateway\nauth · validation · rate limit\nrequest ID · usage · metrics\nSSE streaming proxy"]
    end

    subgraph INTERNAL["Internal network (no public exposure)"]
        VLLM["vLLM OpenAI server\ncontinuous batching\nPagedAttention · KV cache\nprefix caching · GPU mem mgmt"]
        PROM["Prometheus"]
        GRAF["Grafana"]
        DCGM["DCGM exporter"]
        NODE["node_exporter"]
    end

    GPU[("NVIDIA GPU")]

    CLIENT -->|"HTTPS :443\nAuthorization: Bearer"| GW
    GW -->|"HTTP :8000 internal\nonly"| VLLM
    VLLM --> GPU
    GW -->|"scrape /metrics"| PROM
    VLLM -->|"scrape /metrics"| PROM
    DCGM -->|"scrape :9400"| PROM
    NODE -->|"scrape :9100"| PROM
    PROM --> GRAF
    GW -.->|"structured JSON logs"| LOGS[("Centralized logging\n(future)")]
```

**Boundary rule:** the vLLM port is reachable only from the gateway container on
the internal Docker network. Prometheus scrapes vLLM and DCGM inside the internal
network. Only the gateway publishes a port to the host.

## 2. Component responsibilities

| Component | Owns | Must not |
|---|---|---|
| API gateway | auth, validation, rate limit, request ID, usage, error normalization, public `/metrics`, SSE proxy | inference semantics, GPU config, model storage |
| vLLM service | model load, scheduling, batching, KV cache, GPU memory, its own `/metrics` | authentication, public exposure |
| Prometheus | scrape, store | dashboards (Grafana), alerting rules (defined in config) |
| Grafana | visualization | metric collection |
| DCGM exporter | GPU utilization/memory/temp/power | — |
| Key store | salted key hashes, metadata | plaintext keys |

## 3. Low-Level Design — gateway

### 3.1 Module layout (proposed)

```
apps/gateway/src/gateway/
├── main.py            # FastAPI app factory, lifespan, middleware order
├── config.py          # pydantic-settings, env-based
├── auth.py            # key parsing, hashing, constant-time verify, key store
├── validation.py      # OpenAI request models, limits, model allowlist
├── rate_limit.py      # token bucket (RPM + TPM), in-memory
├── concurrency.py     # global + per-key semaphores
├── proxy.py           # httpx client, non-stream + SSE streaming, timeouts
├── errors.py          # normalized error shapes, upstream mapping
├── logging.py         # structured JSON logging, request IDs
├── metrics.py         # prometheus-client counters/histograms/gauges
└── keys.py            # key issuance tool (CLI), never in the request path
```

### 3.2 Request lifecycle (non-streaming)

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant K as Key store
    participant V as vLLM

    C->>G: POST /v1/chat/completions (Bearer key, JSON)
    G->>G: body-size + content-type check
    G->>K: lookup by key prefix, verify hash (constant time)
    K-->>G: key_id, limits, enabled
    G->>G: validate schema, model allowlist, prompt/token limits
    G->>G: rate limit (RPM/TPM) + acquire concurrency slot
    G->>G: assign X-Request-ID, start latency timer
    G->>V: proxy request (internal, with request ID header)
    V-->>G: 200 JSON (or error)
    G->>G: normalize error if needed, record usage + metrics
    G-->>C: response + X-Request-ID
```

### 3.3 Streaming

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant V as vLLM

    C->>G: POST .../chat/completions (stream: true)
    G->>G: auth + validation + rate limit + concurrency
    G->>V: open streaming request (httpx, no buffering)
    loop chunks
        V-->>G: SSE chunk
        G-->>C: re-emit chunk (pass-through, no full buffering)
    end
    V-->>G: data: [DONE]
    G-->>C: data: [DONE]
    G->>G: record tokens/latency; on upstream failure emit a normalized SSE error event
```

Gateway adds `X-Request-ID` to the client response and forwards a request-ID
header upstream for correlation. Streaming uses a bounded idle timeout; the
gateway does not wait for the full response before forwarding.

### 3.4 Error normalization

| Situation | Client sees | Logs contain |
|---|---|---|
| Missing/invalid key | `401` `{error: {message, type, code}}` | key_id if known, no key material |
| Invalid request | `400` normalized, field-level detail | request_id, model, reason |
| Body too large | `413` | request_id, size |
| Rate limited | `429` + `Retry-After` | key_id, limit, window |
| Upstream 4xx | mapped to equivalent 4xx shape | upstream status, request_id |
| Upstream 5xx / timeout / unreachable | `502`/`504` normalized, no stack trace | error class, upstream URL path, request ID |
| Model not served | `400`/`404` | requested model, allowlist |

Internal exception text and vLLM stack traces are logged server-side only and
never returned to the client.

### 3.5 Configuration model (env-based)

```
GATEWAY_ENV, GATEWAY_LOG_LEVEL, GATEWAY_HOST, GATEWAY_PORT, GATEWAY_WORKERS
GATEWAY_VLLM_BASE_URL, GATEWAY_VLLM_TIMEOUT_SECONDS, GATEWAY_VLLM_STREAM_IDLE_TIMEOUT_SECONDS
GATEWAY_API_KEY_STORE, GATEWAY_AUTH_REQUIRED
GATEWAY_MAX_BODY_BYTES, GATEWAY_MAX_PROMPT_CHARS, GATEWAY_MAX_PROMPT_TOKENS,
GATEWAY_MAX_OUTPUT_TOKENS, GATEWAY_MAX_CONCURRENT_REQUESTS
GATEWAY_RATE_LIMIT_RPM, GATEWAY_RATE_LIMIT_TPM
GATEWAY_CORS_ORIGINS, GATEWAY_METRICS_ENABLED
```

See `.env.example`. Startup fails fast on invalid configuration.

## 4. Low-Level Design — vLLM service

### 4.1 Serving mode

Use the **OpenAI-compatible API server** (`vllm serve` / `api_server`) so the
gateway can proxy standard requests. Expose only `/v1/*`, `/health`, `/metrics`.

### 4.2 Configuration parameters (Phase 1 will tune against measured GPU)

| Parameter | Purpose | Initial intent |
|---|---|---|
| `--model` | model to serve | chosen in Phase 1 |
| `--served-model-name` | name clients use | matches gateway allowlist |
| `--quantization` | memory/quality trade | AWQ INT4 or FP8 per GPU |
| `--gpu-memory-utilization` | KV cache headroom | ~0.85–0.90 after measurement |
| `--max-model-len` | context cap | per model/memory |
| `--max-num-seqs` | concurrent sequences | start 8–32, tune under load |
| `--enable-prefix-caching` | reuse KV across prompts | on if supported |
| `--enable-chunked-prefill` | prefill scheduling | on if supported |
| `--tensor-parallel-size` | multi-GPU | 1 unless multi-GPU target |
| `--dtype` | compute dtype | per model |

Every choice will be documented with what it does, why, memory impact, and
measured effect. No blind enabling.

### 4.3 Model loading and readiness

- vLLM `/health` returns 200 only when the server is up; readiness for our purposes
  is "model loaded and able to serve". Gateway `/ready` probes vLLM and reports
  `503` with reason if the model is not ready.
- Model load failure must not crash-loop silently: container restart policy +
  startup probe, with a runbook entry.

## 5. Deployment architecture

```mermaid
flowchart LR
    subgraph HOST["GPU host (RunPod pod / Colab)"]
        subgraph NET_PUBLIC["bridge/public"]
            GW["gateway container\nport 8001 published"]
        end
        subgraph NET_INTERNAL["internal (ingress denied)"]
            VLLM["vllm container\n:8000"]
            PROM["prometheus"]
            DCGM["dcgm-exporter"]
            GRAF["grafana"]
        end
        GW --- VLLM
        GW --- PROM
        VLLM --- PROM
        DCGM --- PROM
        PROM --- GRAF
    end
```

- Single-node first. Multi-node (tensor parallel across pods) is a future,
  separately approved design.
- Persistent storage: model cache volume (read-only mount for vLLM), Prometheus
  TSDB volume, Grafana provisioning (config in repo).
- Restart policy: `unless-stopped` for gateway, `on-failure` for vLLM with a
  documented recovery procedure.

## 6. Network architecture

| Network | Members | Exposure |
|---|---|---|
| `gateway-public` | gateway | published port, auth required |
| `internal` | gateway, vLLM, Prometheus, DCGM | no host ports |
| `monitoring` | Prometheus, Grafana, exporters | Grafana published only if needed, behind auth |

Rules: no host port for vLLM; no direct route from public network to internal;
metrics endpoints are not public.

## 7. Data-flow diagrams

### 7.1 Token accounting
Client → gateway (request ID) → vLLM. The gateway parses the vLLM response
`usage` object (`prompt_tokens`, `completion_tokens`) and records per-key usage.
Token counts are read from the response; the gateway does not tokenize locally
(limitation: pre-flight token limiting uses a character-based estimate; see
§8 limitations).

### 7.2 Metrics flow
- Gateway: `prometheus-client` instruments in-process; `/metrics` scraped.
- vLLM: native Prometheus metrics on `/metrics`.
- GPU: `dcgm-exporter` on `:9400`.
- Prometheus scrapes all three on an interval; Grafana queries Prometheus.

## 8. Failure-handling design

```mermaid
flowchart TD
    REQ[Request] --> AUTH{Auth ok?}
    AUTH -->|no| E401[401 normalized]
    AUTH -->|yes| VAL{Valid + within limits?}
    VAL -->|no| E400[400/413 normalized]
    VAL -->|yes| RL{Rate limit ok?}
    RL -->|no| E429[429 + Retry-After]
    RL -->|yes| UP{vLLM reachable + ready?}
    UP -->|no| E503[503 model unavailable]
    UP -->|yes| CALL{Upstream result}
    CALL -->|2xx| OK[return result / stream]
    CALL -->|timeout| E504[504 normalized]
    CALL -->|5xx| E502[502 normalized]
    OK --> DONE[record usage + metrics]
    E503 --> DONE
    E504 --> DONE
```

- No automatic retry of inference requests (avoid duplicate execution and cost).
- Streaming: if upstream fails mid-stream, emit a normalized SSE error event and
  close; do not attempt to resume.
- Concurrency slots are released on all paths (success, error, disconnect).

## 9. Known design limitations (to disclose, not hide)

1. **Pre-flight token limiting is approximate** (character-based estimate) unless
   the gateway is given a tokenizer. Phase 2 will decide whether to call vLLM
   `/tokenize` for exact counts; default remains estimate + vLLM-side hard cap.
2. **Rate limiting is per gateway replica** (in-memory). Horizontal scaling needs
   a shared store (Redis) — explicitly deferred with a documented path.
3. **No HA claim.** Single-node design; restart behavior documented.
4. **GPU metrics depend on DCGM** and may be unavailable on some hosts; dashboards
   must tolerate missing series.
5. **Gateway adds a proxy hop**; overhead must be measured, not assumed.

## 10. Phase 1 interfaces to confirm

- Exact vLLM readiness endpoint semantics for 0.36.0.
- Whether `/tokenize` is available and its cost.
- Supported quantization for the chosen model on the chosen GPU.
- Observed memory headroom to set `gpu-memory-utilization` safely.
