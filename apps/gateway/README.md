# Gateway

Secure FastAPI gateway in front of the internal vLLM OpenAI server.

- API-key authentication (keys stored as salted SHA-256 hashes)
- Request validation, model allowlist, prompt/output-token limits
- Per-key rate limiting (RPM + TPM) and bounded concurrency
- OpenAI-compatible `/v1/chat/completions` and `/v1/completions`
  (streaming and non-streaming)
- `/health`, `/ready`, `/metrics`
- Structured JSON logging with request IDs

## Configuration

All settings use the `GATEWAY_` prefix. See the repository-root `.env.example`.

## Run

```bash
pip install -e apps/gateway
gateway                 # or: python -m gateway
```

## Keys

```bash
gateway-keys create --name "dev"
gateway-keys list
gateway-keys revoke <key_id>
```

The plaintext key is shown once at creation and is never logged or stored.

## Test

```bash
pip install -e "apps/gateway[dev]"
pytest apps/gateway/tests
```

CPU-only: integration tests use a mock vLLM upstream. GPU behaviour is validated
separately (see `benchmarks/results/phase1-validation-report.md`).
