# ADR-004: in-memory per-key rate limiter (D5)

**Status:** Accepted (Phase 2) · **Evidence:** AC-2.3 live 429; drills

## Context
Per-key RPM/TPM enforcement needed now; Redis is a documented production
path but adds infra.

## Decision
Thread-safe in-memory token buckets per key (rpm/tpm), refund on TPM
rejection; Redis remains the production multi-replica path.

## Consequences
+ Zero infra; deterministic tests; live 429 + Retry-After verified.
− Buckets reset on gateway restart; per-replica limits (not global) —
  listed as an accepted risk in docs/security.md until Redis lands.
