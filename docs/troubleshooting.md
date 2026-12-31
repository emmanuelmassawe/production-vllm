# Troubleshooting (AC-7.2b)

Every entry below was observed on real pods/sessions and fixed in the repo
(the full trail is `docs/phase3/RUNBOOK.md` §8 + the PR history).

## Hardware & model

| Symptom | Cause → Fix |
|---|---|
| vLLM dies at config time: `quantization method auto_awq is not supported ... Minimum capability: 75. Current: 70` | Volta (V100) GPU — AWQ needs Turing+ (cc ≥ 7.5). Pick T4/RTX/A5000-class. |
| vLLM install crawls or stalls > 10 min on a pod | `/workspace` is a network volume with slow random-file I/O — venvs now default to pod-local disk (`/root/vllm-venv`, `/root/gateway-venv`, PR #14); vLLM installs via **uv** (parallel, ~2.5 min, PR #15). |
| `failed to hardlink files; falling back to full copy` (uv warning) | cache/target on different filesystems — `UV_LINK_MODE=copy` is set by the bootstrap. |

## Ports & processes

| Symptom | Cause → Fix |
|---|---|
| Port 8001 "busy" forever, curl answers forever | RunPod's in-pod **port agent** owns 8001 on every pod with 8001 exposed — the gateway defaults to **8002** (PR #12). |
| GPU memory still used after killing vLLM | engine child renames itself `VLLM::EngineCore` — `pkill -9 -f EngineCore` (bootstrap does it, PR #29). |

## Repo/session

| Symptom | Cause → Fix |
|---|---|
| `git pull` aborts: "untracked working tree files would be overwritten" | a curl'd file (e.g. `benchmarks/run_suite.py`) shadows an incoming tracked file — bootstrap now uses `fetch + reset --hard origin/main` (PR #29). |
| Push rejected: "remote contains work you do not have" / `No commits between main and arena/…` | sandbox workspace snapshot regression or a shallow clone — recovery: salvage edits to /tmp → `git fetch origin main && git reset --hard FETCH_HEAD` → re-apply; `git fetch --unshallow` before pushing. |

## Monitoring stack

| Symptom | Cause → Fix |
|---|---|
| `up` query empty right after start | first 15 s scrape tick hasn't landed — the script polls up to 36 s (PR #17). |
| tar exits non-zero on the volume: "Cannot change ownership to uid 1001" | RunPod volumes deny `chown` — tar now uses `--no-same-owner --no-same-permissions` (PR #16). |
| Grafana `/api/search` → 401 | anonymous auth was only in the compose variant — pod launch now sets `GF_AUTH_ANONYMOUS_ENABLED=true` + `ORG_ROLE=Viewer` as **env vars** (PR #18/#20). |
| Grafana `/api/search` → `[]` (no dashboards) | `cfg:default.paths.provisioning` loses to the config file's `[paths]` — pass `GF_PATHS_*` env vars instead (PR #21). |
| grafana never starts; pid logged but nothing listens | a fully-quoted env assignment (`"A=b"` as one word) is "command not found" in bash — value-only quoting (`A="$b"`) (PR #22). |
| Prometheus template YAML parse error | quote `{{PLACEHOLDER}}` inside YAML block sequences. |

## Gateway behavior (by design — not faults)

| Observation | Explanation |
|---|---|
| 429 with `Retry-After` under load | per-key RPM/TPM token buckets (AC-2.3). Benchmark keys must be minted with `--rpm 1200 --tpm 500000` or the suite throttles itself. |
| Benchmark 100% error levels with `wall_s` 0.03 | the rpm bucket drained — see above; `errors_by_kind` in the suite JSON shows `http_429`. |
| gateway `/health` = ok while vLLM is down | `/health` is gateway liveness; upstream health lives in `/ready` and the `up{job="vllm"}` alert (drill-verified: inference route returns structured 503 `upstream_unavailable`). |
| `prometheus_client` counters lack `_total` suffix in code | the client appends `_total` on export — `tests/test_metrics_names.py` locks the exported names. |

## RunPod web terminal

| Symptom | Fix |
|---|---|
| Bracketed-paste garbage (`^[[200~`) / mixed-up multi-line pastes | paste one command at a time; download scripts with `curl -o` and run them (`bash file`); never paste `process-substitution`. |
| `read -s` swallowed a multi-line paste | paste single-line commands only; set variables with `export X=...` lines, keys via `read -s`. |
