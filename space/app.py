"""Public demo Space - Qwen2.5-7B-Instruct-AWQ via RunPod Serverless.

ARCHITECTURE (isolated from production - see docs/phase7/README.md):
  Visitor -> this CPU Space (free) -> RunPod Serverless endpoint
  (vLLM 0.36.0, AWQ model, scale-to-zero) -> response

Secrets are configured as Space Secrets (never committed):
  RUNPOD_ENDPOINT_ID  - the serverless endpoint id
  RUNPOD_API_KEY      - RunPod API key (demo-scoped)

DEMO LABEL: this is a public demo, not the production gateway stack.
"""

from __future__ import annotations

import json
import os

import gradio as gr
import httpx

# ZeroGPU hardware requires at least one @spaces.GPU function at startup.
# This app needs NO GPU inside the Space (inference runs on RunPod
# Serverless), so this stub satisfies the check and is never called.
# On CPU-basic hardware the spaces package is a no-op passthrough.
try:
    import spaces  # noqa: F401  (preinstalled on HF Spaces)

    @spaces.GPU(duration=10)
    def _zerogpu_startup_stub() -> None:
        return None
except ImportError:
    pass

ENDPOINT_ID = os.environ.get("RUNPOD_ENDPOINT_ID", "").strip()
RUNPOD_API_KEY = os.environ.get("RUNPOD_API_KEY", "").strip()
MODEL_NAME = os.environ.get("DEMO_MODEL_NAME", "Qwen/Qwen2.5-7B-Instruct-AWQ")

BASE_URL = f"https://api.runpod.ai/v2/{ENDPOINT_ID}" if ENDPOINT_ID else ""

SYSTEM_PROMPT = (
    "You are a concise, friendly assistant on a public demo. Answer in the "
    "language of the user's question."
)

MISSING_SECRETS = (
    "⚠️ **Haijawekwa:** Secrets za Space hazipo. "
    "Settings → Variables and secrets → ongeza `RUNPOD_ENDPOINT_ID` na "
    "`RUNPOD_API_KEY`, kisha Restart hiyo Space."
)


def _call_serverless(messages: list[dict], max_tokens: int,
                     temperature: float) -> tuple[str | None, str | None]:
    """One /runsync call. Returns (answer_text, error_text)."""
    payload = {
        "input": {
            "openai_route": "/v1/chat/completions",
            "openai_input": {
                "model": MODEL_NAME,
                "messages": messages,
                "max_tokens": int(max_tokens),
                "temperature": float(temperature),
                "stream": False,
            },
        }
    }
    headers = {
        "Authorization": f"Bearer {RUNPOD_API_KEY}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(connect=10.0, read=170.0,
                                                write=10.0, pool=10.0)) as client:
            resp = client.post(f"{BASE_URL}/runsync", headers=headers,
                               json=payload)
    except httpx.TimeoutException:
        return None, (
            "⏱️ Request ilitumia muda mwingi. Kama ni cold start (worker haikujuu), "
            "model inapakuliwa/loaded (~2–4 min kwa mara ya kwanza). "
            "Jaribu tena baada ya dakika moja."
        )
    except httpx.HTTPError as exc:
        return None, f"🔗 Tatizo la mtandao: `{type(exc).__name__}`"

    if resp.status_code != 200:
        return None, (
            f"❌ HTTP {resp.status_code} kutoka RunPod.\n\n```\n{resp.text[:300]}\n```"
        )
    body = resp.json()
    status = body.get("status")
    if status not in ("COMPLETED", None):
        # IN_QUEUE / IN_PROGRESS with an id means still running (cold start)
        if body.get("id"):
            return None, (
                "⏳ Worker bado anafanya kazi (cold start?). Jaribu tena kwa sekunde ~30."
            )
        return None, f"❌ status={status}"
    out = body.get("output") or {}
    if isinstance(out, list):  # vLLM serverless template: array of OpenAI responses
        out = out[0] if out else {}
    if out.get("error"):
        return None, f"❌ Worker error: `{str(out['error'])[:200]}`"
    try:
        choice = out["choices"][0]
        return choice["message"]["content"], None
    except (KeyError, IndexError, TypeError):
        return None, (
            "❌ Response shape isiatarajiwa (worker template tofauti?).\n\n"
            f"```\n{json.dumps(body)[:300]}\n```"
        )


def chat(message: str, history: list[dict], max_tokens: int,
         temperature: float) -> str:
    if not ENDPOINT_ID or not RUNPOD_API_KEY:
        return MISSING_SECRETS
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history:
        if isinstance(turn, dict) and turn.get("role") in ("user", "assistant"):
            messages.append({"role": turn["role"],
                             "content": str(turn.get("content", ""))[:8000]})
    messages.append({"role": "user", "content": message[:8000]})

    answer, error = _call_serverless(messages, max_tokens, temperature)
    if error:
        return error
    return answer or "(empty response)"


with gr.Blocks(title="Qwen 7B AWQ — Demo") as demo:
    gr.Markdown(
        "## 🤖 Qwen2.5-7B-Instruct-AWQ — **DEMO**\n"
        "Public demo UI. Compute ni **RunPod Serverless** (scale-to-zero); "
        "Space hii ni CPU bure na **haiunganishi** production stack. "
        "Jibu linaweza kuchukua sekunde chache — au dakika 1–2 kwenye cold start."
    )
    chatbot = gr.ChatInterface(
        fn=chat,
        additional_inputs=[
            gr.Slider(32, 512, value=128, step=32,
                      label="Max tokens (jibu)"),
            gr.Slider(0.0, 1.0, value=0.3, step=0.1, label="Temperature"),
        ],
        examples=[["Eleza kwa ufupi: inference ya LLM inafanyaje kazi?"],
                  ["What is AWQ quantization in one paragraph?"]],
    )

demo.launch()
