# ADR-007: evidence-first acceptance; operator-run sessions

**Status:** Accepted (Phase 0, enforced throughout) · **Evidence:** every phase gate

## Context
agent.md forbids fabricated benchmarks/claims; the user is the operator
(RunPod console) while the agent authors and iterates on code.

## Decision
Every acceptance criterion closes only on evidence produced by the pod or
CI and pasted back by the operator; reports transcribe outputs (JSONs on
the volume); gate ask_user approvals precede any spend; secrets never enter
chat/git.

## Consequences
+ Zero fabricated numbers; full PR trail (24 PRs across 2026-12-30/31);
  failures became documented troubleshooting (network volume, tar chown,
  Grafana precedence, bash quoting, AWQ-on-Volta).
− Iteration cost (round trips per session) — bounded by the $10 cap
  (total ≈ $1.31).
