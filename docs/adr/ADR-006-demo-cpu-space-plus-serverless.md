# ADR-006: public demo = CPU Space + RunPod Serverless (not ZeroGPU)

**Status:** Accepted (Phase 7, user-approved) · **Evidence:** live demo, user-confirmed

## Context
A public demo must cost ~$0 when idle and stay isolated from production.

## Decision
Hugging Face Space on the free CPU tier (Gradio) calling a RunPod
Serverless endpoint (worker-v1-vllm, workers 0–1, scale-to-zero,
network-volume model cache). ZeroGPU rejected: GPU compute already lives on
serverless and ZeroGPU would add visitor quotas without removing cost.
CPU-basic slot plus a guarded no-op @spaces.GPU stub runs on either
hardware.

## Consequences
+ $0 idle; per-ms billing only while answering; demo-scoped key limited to
  one endpoint; measured cold ~78 s / warm ~0.6 s.
− Cold starts after idle gaps (~78 s) unless idle timeout is raised;
  template ships vLLM 0.35.0 (documented drift from the 0.36.0 pin).
