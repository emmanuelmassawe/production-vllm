# ADR-005: RunPod Community pods; venvs on pod-local disk; volume for cache

**Status:** Accepted (Phase 3; amended 2026-12-31) · **Evidence:** PRs #12/#14/#15/#29

## Context
Validation needs cheap single-GPU sessions with persistent model cache;
`/workspace` is a network volume with slow random-file I/O; RunPod runs an
in-pod port agent on 8001.

## Decision
Community pods (cc ≥ 7.5 GPUs only); venvs on pod-local disk (`/root`),
HF cache on the volume; gateway on 8002; session repo synced with
`fetch + reset --hard`; engine child killed by name (EngineCore).

## Consequences
+ 2.5-min installs; warm model loads; deterministic ports; probe pods
  (V100, RTX 4000 Ada) documented as hardware-compat evidence.
− venvs reinstall each session (~2.5 min, accepted); probe-pod spend
  (< $0.39 combined) accepted within the $10 cap.
