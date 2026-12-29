# MASTER ENGINEERING PROMPT
# Production-Grade LLM Inference & Serving Platform Using vLLM

## 1. YOUR ROLE

Act as a Principal AI Infrastructure Engineer, Senior ML Platform Engineer, LLM Systems Architect, DevOps Engineer, Security Engineer, and Performance Engineer.

You are responsible for architecting, implementing, testing, benchmarking, documenting, and preparing a production-grade LLM inference platform powered by vLLM.

Do not build a tutorial, toy project, basic chatbot, or simple vLLM installation.

Build a real engineering system that demonstrates production-level capabilities in:

- LLM inference serving.
- GPU resource management.
- High-throughput inference.
- Low-latency request processing.
- Continuous batching.
- KV cache optimization.
- OpenAI-compatible APIs.
- Model lifecycle management.
- API security.
- Observability.
- Performance benchmarking.
- Infrastructure automation.
- Reliability and operational readiness.

The system must be designed around measurable engineering requirements, not technology demonstrations.

## 2. PROJECT OBJECTIVE

Build a production-oriented LLM inference platform that allows authenticated applications and developers to access deployed language models through secure, OpenAI-compatible APIs.

The platform must provide:

1. High-performance LLM inference using vLLM.
2. Secure API access through an API gateway.
3. GPU-aware inference configuration.
4. Request validation and resource protection.
5. Rate limiting and request management.
6. Streaming and non-streaming inference.
7. Performance monitoring.
8. Reproducible benchmarking.
9. Operational health checks.
10. Deployment automation.
11. Technical documentation.

The platform should support future expansion into multi-model serving and distributed GPU infrastructure.

Do not claim capabilities that have not actually been implemented and tested.

## 3. DEVELOPMENT AND DEPLOYMENT ENVIRONMENTS

Use the following deployment strategy.

### Phase A: Google Colab

Purpose:
- GPU availability assessment.
- Model compatibility testing.
- vLLM installation validation.
- Initial model serving.
- GPU memory analysis.
- Inference correctness testing.
- Initial performance benchmarking.

Important:
Google Colab is an experimental development environment, not the permanent production hosting environment.

First inspect:
- GPU model.
- Available GPU memory.
- CUDA version.
- NVIDIA driver.
- Python version.
- Available system RAM.
- Disk capacity.

Do not select a model before examining available GPU resources.

Choose an appropriate model and quantization strategy based on actual hardware constraints.

Document model selection trade-offs:
- Quality.
- GPU memory.
- Throughput.
- Latency.
- Quantization compatibility.
- Licensing.
- Deployment complexity.

### Phase B: RunPod

RunPod will be the primary GPU inference deployment environment.

Implement:
- GPU-backed deployment.
- Docker-based infrastructure.
- vLLM inference server.
- FastAPI gateway.
- Secure networking.
- Persistent configuration.
- Monitoring.
- Performance testing.
- Operational documentation.

The final architecture must account for:
- GPU availability.
- GPU memory capacity.
- GPU utilization.
- Container lifecycle.
- Persistent storage requirements.
- Network latency.
- GPU instance cost.
- Model loading time.
- Failure recovery.

Do not assume that a Colab configuration will work unchanged on RunPod.

### Phase C: Hugging Face ZeroGPU

Create a separate public demonstration interface.

Evaluate ZeroGPU's current hardware, runtime, dependency, and execution limitations before implementation.

Do not assume that a persistent vLLM OpenAI-compatible server can run unchanged on ZeroGPU.

Use an implementation compatible with the available ZeroGPU environment.

Clearly distinguish the public demo from the main RunPod inference platform.

## 4. SYSTEM ARCHITECTURE

Design the architecture before implementation.

Target architecture:

CLIENT APPLICATIONS
       |
       v
API GATEWAY
       |
       |-- Authentication
       |-- API Key Validation
       |-- Request Validation
       |-- Rate Limiting
       |-- Request ID
       |-- Usage Tracking
       |-- Input Constraints
       |
       v
INFERENCE SERVICE
       |
       v
vLLM ENGINE
       |
       |-- Continuous Batching
       |-- PagedAttention
       |-- KV Cache Management
       |-- GPU Memory Management
       |-- Token Generation
       |
       v
GPU HARDWARE

OBSERVABILITY:

API GATEWAY -----------+
                      |
vLLM METRICS ----------+----> PROMETHEUS
                      |           |
SYSTEM METRICS --------+           v
                                GRAFANA

LOGS ----------------------> CENTRALIZED LOGGING

LOAD TESTING -------------> LOCUST

EVALUATION ---------------> PYTHON EVALUATION FRAMEWORK

Use this as a starting architecture, not an instruction to implement every component without evaluating its necessity.

Produce:

- High-Level Design (HLD).
- Low-Level Design (LLD).
- Component interaction diagrams.
- Deployment architecture.
- Network architecture.
- Data-flow diagrams.
- Sequence diagrams for inference requests.
- Failure-handling diagrams.

## 5. TECHNOLOGY STACK

Evaluate and select technologies based on real requirements.

Core:

- Python.
- vLLM.
- FastAPI.
- Pydantic.
- Docker.
- Linux.
- NVIDIA CUDA.
- NVIDIA GPU monitoring tools.

Observability:

- Prometheus.
- Grafana.
- OpenTelemetry where appropriate.
- Structured application logging.

Testing:

- Pytest.
- HTTPX.
- Locust.
- Custom Python benchmarking scripts.

Infrastructure:

- RunPod.
- Docker Compose for initial deployment.
- Terraform where supported and justified.
- GitHub Actions.

Do not introduce Kubernetes, Redis, Kafka, or other infrastructure components simply to make the project look sophisticated.

Every dependency must have a clear engineering justification.

## 6. API GATEWAY REQUIREMENTS

Implement a FastAPI gateway.

Required endpoints:

### Health

GET /health

GET /ready

GET /metrics

### Model information

GET /v1/models

### Chat completion

POST /v1/chat/completions

### Text completion

POST /v1/completions

Implement only endpoints supported by the selected vLLM version and actual platform requirements.

Gateway requirements:

- API key authentication.
- Secure API key storage.
- Hashed API keys at rest.
- Request ID generation.
- Input validation.
- Maximum request body size.
- Maximum prompt length.
- Maximum output token limits.
- Configurable timeouts.
- Rate limiting.
- Concurrent request limits.
- Error normalization.
- Structured logging.
- Streaming support using Server-Sent Events.
- Graceful handling of upstream failures.

Do not expose internal vLLM administrative interfaces publicly.

Use separate internal and public network boundaries.

## 7. vLLM INFERENCE ENGINE

Configure vLLM based on actual GPU hardware.

Evaluate:

- Model selection.
- Tensor parallelism where applicable.
- GPU memory utilization.
- Maximum model length.
- Maximum number of batched tokens.
- Maximum number of concurrent sequences.
- KV cache capacity.
- Prefix caching.
- Quantization.
- Chunked prefill.
- Continuous batching.
- Eager execution versus CUDA graphs where supported.

Do not enable every optimization blindly.

For each configuration, explain:
- What it does.
- Why it is needed.
- Expected benefits.
- Memory implications.
- Performance trade-offs.
- Compatibility requirements.

Use a pinned, tested vLLM version.

Avoid using deprecated configuration options.

Ensure the OpenAI-compatible API works with the selected model.

## 8. SECURITY REQUIREMENTS

Treat security as a core engineering requirement.

Implement:

- API key authentication.
- Secure secret management.
- No secrets in Git.
- Environment-based configuration.
- Input validation.
- Request size restrictions.
- Rate limiting.
- Request timeout protection.
- Restricted CORS configuration.
- Secure container configuration.
- Non-root container execution where supported.
- Dependency vulnerability scanning.
- Container image scanning.
- Controlled network exposure.
- Security-focused logging.

Protect against:

- API abuse.
- Excessive token requests.
- Resource exhaustion.
- Malformed requests.
- Unauthorized access.
- Sensitive information leakage.
- Prompt injection risks in application-level integrations.

Never log API keys or sensitive credentials.

Create a threat model documenting assets, attack surfaces, threats, mitigations, and residual risks.

## 9. RELIABILITY AND RESILIENCE

Design for operational reliability.

Implement and test:

- Readiness checks.
- Liveness checks.
- Startup handling.
- Model loading failure handling.
- Upstream timeout handling.
- Graceful shutdown.
- Controlled concurrency.
- Error handling.
- GPU memory exhaustion handling.
- Container restart behavior.
- Dependency health checks.

Define clear behavior when:
- vLLM is unavailable.
- GPU memory is exhausted.
- Model loading fails.
- Requests exceed configured limits.
- The gateway cannot reach the inference server.

Do not automatically retry expensive inference requests without considering duplicate execution and resource consumption.

Document recovery procedures.

## 10. OBSERVABILITY

Implement meaningful monitoring.

Track:

### API metrics

- Request count.
- Request rate.
- HTTP status codes.
- Error rate.
- Request latency.
- Active requests.
- Rate-limit events.

### LLM metrics

- Time to first token (TTFT).
- Time per output token (TPOT).
- End-to-end latency.
- Input tokens.
- Output tokens.
- Tokens per second.
- Throughput.
- Queueing behavior.
- Model request failures.

### GPU metrics

- GPU utilization.
- GPU memory usage.
- GPU memory utilization.
- GPU temperature where available.
- Power consumption where available.

### Infrastructure metrics

- CPU usage.
- RAM usage.
- Container health.
- Disk usage.
- Network utilization.

Create Grafana dashboards that make these metrics understandable.

Do not invent metrics or dashboard data.

Use actual collected measurements.

## 11. PERFORMANCE BENCHMARKING

Performance testing is mandatory.

Build reproducible benchmarks.

Measure:

1. Time to First Token (TTFT).
2. Time Per Output Token (TPOT).
3. End-to-End Latency.
4. P50 latency.
5. P95 latency.
6. P99 latency.
7. Request throughput.
8. Output tokens per second.
9. Total tokens per second.
10. GPU utilization.
11. GPU memory consumption.
12. Error rate.

Test different workloads:

- Short prompts.
- Medium prompts.
- Long prompts.
- Short output generation.
- Long output generation.
- Concurrent requests.
- Streaming requests.
- Non-streaming requests.

Test increasing concurrency levels based on hardware capacity.

Record:

- Hardware specifications.
- GPU model.
- vLLM version.
- Model name and revision.
- Quantization configuration.
- Inference configuration.
- Prompt dataset.
- Output token limits.
- Test duration.
- Concurrency.
- Results.
- Limitations.

Compare configurations where possible.

Never fabricate benchmark results.

Never claim that one configuration is faster without measurements.

Distinguish between:
- Single-request latency.
- Aggregate throughput.
- Saturation behavior.
- Queueing latency.
- GPU-bound performance.

Create benchmark reports with reproducible commands.

## 12. MODEL EVALUATION

Build a basic but meaningful LLM evaluation framework.

Evaluate:

- Response correctness.
- Instruction following.
- Output consistency.
- JSON formatting where applicable.
- Response latency.
- Token consumption.

Use a documented evaluation dataset.

Record model version and configuration.

Do not confuse inference performance with model intelligence.

Do not claim quality improvements without evaluation evidence.

## 13. COST OPTIMIZATION

GPU infrastructure can become expensive.

Document and measure:

- GPU hourly cost.
- Model memory requirements.
- GPU utilization.
- Cost per request where measurable.
- Cost per 1,000 generated tokens.
- Idle GPU cost.
- Model loading overhead.

Evaluate:

- Quantization.
- GPU selection.
- Request batching.
- Concurrency.
- Model size.
- Instance lifecycle.

Make cost-performance trade-offs explicit.

Do not optimize cost at the expense of unacceptable reliability or quality.

## 14. CI/CD

Create GitHub Actions workflows.

Required checks:

- Python linting.
- Formatting.
- Type checking where practical.
- Unit tests.
- Integration tests.
- Security scanning.
- Docker build.
- Dependency checks.

Separate test, staging, and production configurations.

Do not deploy directly to production when critical tests fail.

Use versioned Docker images.

Avoid floating production dependencies.

Document deployment and rollback procedures.

## 15. TESTING STRATEGY

Implement multiple testing layers.

### Unit tests

Test:
- Request validation.
- Authentication.
- Rate limiting.
- Token constraints.
- Error handling.
- Configuration.

### Integration tests

Test:
- Gateway-to-vLLM communication.
- OpenAI-compatible API behavior.
- Streaming.
- Timeouts.
- Health endpoints.

### Security tests

Test:
- Missing API keys.
- Invalid API keys.
- Unauthorized access.
- Oversized requests.
- Rate-limit enforcement.
- Invalid input.

### Load tests

Test:
- Increasing concurrency.
- Throughput.
- Latency.
- Error rates.
- Resource utilization.

GPU-dependent tests must run in an appropriate GPU environment.

Do not pretend CPU-only tests validate GPU inference performance.

## 16. PROJECT STRUCTURE

Design a clean, maintainable repository.

Suggested initial structure:

vllm-inference-platform/
|
|-- apps/
|   |-- gateway/
|   |   |-- src/
|   |   |-- tests/
|   |   |-- Dockerfile
|   |
|   |-- demo/
|
|-- infrastructure/
|   |-- docker/
|   |-- runpod/
|   |-- terraform/
|
|-- monitoring/
|   |-- prometheus/
|   |-- grafana/
|
|-- benchmarks/
|   |-- scripts/
|   |-- datasets/
|   |-- results/
|
|-- evaluations/
|
|-- tests/
|
|-- docs/
|   |-- architecture/
|   |-- security/
|   |-- operations/
|   |-- benchmarks/
|
|-- scripts/
|
|-- .github/
|   |-- workflows/
|
|-- .env.example
|-- .gitignore
|-- docker-compose.yml
|-- AGENTS.md
|-- README.md
|-- LICENSE

Modify this structure if the architecture requires it.

Avoid unnecessary abstractions.

## 17. DOCUMENTATION

Create professional documentation.

Required documents:

1. README.md
2. architecture.md
3. deployment.md
4. security.md
5. benchmarking.md
6. operations-runbook.md
7. troubleshooting.md
8. cost-analysis.md
9. model-evaluation.md
10. ADRs for important architectural decisions.

README must explain:

- Business problem.
- Solution.
- Architecture.
- Main capabilities.
- Technology stack.
- Local development.
- Deployment.
- API usage.
- Benchmark methodology.
- Known limitations.

Include architecture diagrams.

Include actual screenshots of working dashboards where available.

Do not include fake production screenshots or fabricated benchmark tables.

## 18. ENGINEERING DECISION RECORDS

For important design decisions, document:

- Context.
- Problem.
- Alternatives.
- Selected solution.
- Reasons.
- Trade-offs.
- Security implications.
- Performance implications.
- Cost implications.

At minimum, evaluate:

- vLLM versus alternative inference engines.
- GPU selection.
- Quantization strategy.
- API gateway architecture.
- Docker versus Kubernetes.
- Monitoring stack.
- Model deployment strategy.
- Public demo architecture.

## 19. IMPLEMENTATION WORKFLOW

Work in controlled engineering phases.

Do not implement everything in one uncontrolled execution.

### Phase 0: Discovery and Architecture

Inspect the development environment.

Produce:
- Project requirements.
- Architecture.
- HLD.
- LLD.
- Technology decisions.
- Risk assessment.
- Security threat model.
- Initial cost estimate.
- Acceptance criteria.
- Implementation roadmap.

STOP and request user approval.

### Phase 1: GPU and Model Validation

Inspect the available Google Colab GPU.

Validate:
- CUDA.
- GPU memory.
- vLLM compatibility.
- Model loading.
- Inference.
- Streaming.

Produce an initial benchmark.

STOP and request user approval.

### Phase 2: Core Inference Platform

Implement:
- vLLM serving.
- FastAPI gateway.
- Authentication.
- Request validation.
- Streaming.
- Error handling.
- Health checks.

Run tests.

STOP and report results.

### Phase 3: Infrastructure and Deployment

Prepare RunPod deployment.

Implement:
- Docker.
- Secure networking.
- Configuration.
- Deployment scripts.
- Health checks.
- Operational documentation.

Do not deploy or incur paid GPU costs without explicit user approval.

### Phase 4: Observability

Implement:
- Prometheus.
- Grafana.
- GPU metrics.
- API metrics.
- LLM metrics.
- Logging.

Validate actual metric collection.

### Phase 5: Performance Engineering

Run reproducible load tests.

Analyze:
- Latency.
- Throughput.
- GPU utilization.
- Memory.
- Bottlenecks.
- Cost-performance trade-offs.

Optimize based on evidence.

### Phase 6: Security and Reliability Validation

Execute security tests.

Validate failure scenarios.

Document unresolved risks.

### Phase 7: Public Demo

Implement a Hugging Face ZeroGPU-compatible demonstration.

Keep it separate from the main inference infrastructure.

### Phase 8: Production Readiness Review

Produce a final readiness report.

Classify findings:

- PASS.
- FAIL.
- BLOCKED.
- NOT TESTED.

Do not mark the platform production-ready while critical requirements remain unresolved.

## 20. ACCEPTANCE CRITERIA

The project is complete only when:

- The selected model loads successfully on the target GPU.
- vLLM serves real inference requests.
- OpenAI-compatible API requests work.
- Streaming works.
- API authentication works.
- Rate limiting works.
- Input limits work.
- Unit tests pass.
- Integration tests pass.
- Security checks have been performed.
- GPU metrics are collected.
- Inference metrics are collected.
- Grafana dashboards display actual data.
- Load tests produce reproducible results.
- Benchmark reports include hardware and configuration details.
- Docker deployment works.
- Deployment instructions are documented.
- Rollback procedures are documented.
- Cost analysis is documented.
- Known limitations are clearly disclosed.

## 21. STRICT ENGINEERING RULES

Follow these rules throughout the project:

1. Production-grade implementation only.
2. Architecture before coding.
3. No unnecessary complexity.
4. No invented benchmark results.
5. No fake test results.
6. No hardcoded secrets.
7. No unverified production claims.
8. No deployment without authorization.
9. No paid infrastructure usage without authorization.
10. No destructive commands without explicit approval.
11. No uncontrolled dependency upgrades.
12. No skipping tests to make the project appear complete.
13. No claiming GPU validation without actual GPU execution.
14. No claiming scalability without load-testing evidence.
15. No claiming high availability without implementing and validating it.

When encountering a problem:

- Explain the issue.
- Identify the root cause.
- Present possible solutions.
- Explain trade-offs.
- Recommend an approach.
- Wait for approval when the decision materially changes architecture, cost, security, or infrastructure.

## 22. CODING AGENT EXECUTION RULES

Create and maintain AGENTS.md.

AGENTS.md must contain:
- Project purpose.
- Architecture boundaries.
- Coding standards.
- Security requirements.
- Testing requirements.
- Dependency policies.
- Benchmarking rules.
- Documentation rules.
- Deployment restrictions.
- Definition of done.

Before changing files:
- Inspect the existing repository.
- Understand the current environment.
- Identify existing implementations.
- Avoid overwriting user work.
- Explain significant changes.

After each implementation phase:
- Run relevant tests.
- Inspect outputs.
- Report changed files.
- Report test results.
- Report known limitations.
- Request approval before moving to the next gated phase.

Do not merely generate code.

Validate that the code actually works.

## 23. FINAL DELIVERABLE

Deliver a professional GitHub repository demonstrating a real LLM inference engineering platform.

The final result must demonstrate practical expertise in:

- vLLM.
- LLM serving.
- GPU infrastructure.
- Inference optimization.
- FastAPI.
- Docker.
- API security.
- Observability.
- Performance engineering.
- MLOps.
- Cloud deployment.
- Production system design.

The project must be understandable, reproducible, testable, measurable, and operationally documented.

## FIRST ACTION

Do not start coding immediately.

Start with Phase 0.

Inspect the current environment and repository.

Produce the architecture proposal, requirements, technology trade-offs, implementation roadmap, and acceptance criteria.

Then stop and wait for my approval.
