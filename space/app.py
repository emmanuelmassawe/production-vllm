"""Public demo Space - Qwen2.5-7B-Instruct-AWQ via RunPod Serverless.

ARCHITECTURE (isolated from production - see docs/phase7/README.md):
  Visitor -> this CPU Space (free) -> RunPod Serverless endpoint
  (vLLM 0.36.0/0.35.0, AWQ model, scale-to-zero) -> response

Tokens STREAM to the UI as they are generated (OpenAI-compatible SSE route
of the RunPod endpoint), so nothing waits for a full answer at once.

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
    "language of the user's question. If you cannot finish within the token "
    "budget, finish the current sentence and stop."
)

MISSING_SECRETS = (
    "⚠️ **Haijawekwa:** Secrets za Space hazipo. "
    "Settings → Variables and secrets → ongeza `RUNPOD_ENDPOINT_ID` na "
    "`RUNPOD_API_KEY`, kisha Restart hiyo Space."
)


def _build_messages(history, message: str) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history or []:
        if isinstance(turn, dict) and turn.get("role") in ("user", "assistant"):
            content = str(turn.get("content") or "")
            if content:
                messages.append({"role": turn["role"], "content": content[:8000]})
        elif isinstance(turn, (list, tuple)) and len(turn) == 2:
            # older gradio tuple format: (user_msg, assistant_msg)
            if turn[0]:
                messages.append({"role": "user", "content": str(turn[0])[:8000]})
            if turn[1]:
                messages.append({"role": "assistant", "content": str(turn[1])[:8000]})
    messages.append({"role": "user", "content": message[:8000]})
    return messages


def _stream_openai(messages: list[dict], max_tokens: int,
                   temperature: float):
    """Yield the CUMULATIVE answer text as SSE tokens arrive.

    Uses the endpoint's OpenAI-compatible streaming route. Yields a waiting
    note first (cold start), then replaces it with the growing answer.
    Raises ValueError with a readable message on transport/HTTP failures.
    """
    url = f"{BASE_URL}/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {RUNPOD_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "max_tokens": int(max_tokens),
        "temperature": float(temperature),
        "stream": True,
    }
    yield "⏳ Inaandaa jibu... (kama worker alilala, cold start ni ~90 s mara moja)"
    answer = ""
    got_any = False
    try:
        with httpx.Client(timeout=httpx.Timeout(connect=10.0, read=170.0,
                                                write=10.0, pool=10.0)) as client:
            with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code != 200:
                    body = resp.read().decode("utf-8", "replace")[:300]
                    raise ValueError(f"❌ HTTP {resp.status_code} kutoka RunPod:\n\n`{body}`")
                for line in resp.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = obj.get("choices") or []
                    delta = (choices[0].get("delta") or {}) if choices else {}
                    piece = delta.get("content")
                    if piece:
                        got_any = True
                        answer += piece
                        yield answer
    except httpx.TimeoutException:
        if got_any:
            yield answer + "\n\n⚠️ Mkondo umekatika (mtandao) — jibu lilikwisha hapo."
        else:
            raise ValueError(
                "⏱️ Muda umepita bila jibu (cold start ndefu?). Subiri dakika 1 na uulize tena."
            )
    except httpx.HTTPError as exc:
        raise ValueError(f"🔗 Tatizo la mtandao: `{type(exc).__name__}`")
    if not got_any:
        raise ValueError(
            "⚠️ Hakuna token zilizorudi. Kama hii inarudia kila mara, angalia "
            "Logs za endpoint kwenye RunPod console."
        )


def chat(message: str, history, max_tokens: int, temperature: float):
    """Gradio generator: yields progressive answer text."""
    if not ENDPOINT_ID or not RUNPOD_API_KEY:
        yield MISSING_SECRETS
        return
    messages = _build_messages(history, message)
    try:
        yield from _stream_openai(messages, max_tokens, temperature)
    except ValueError as err:
        yield str(err)


with gr.Blocks(title="Qwen 7B AWQ — Demo") as demo:
    gr.Markdown(
        "## 🤖 Qwen2.5-7B-Instruct-AWQ — **DEMO**\n"
        "Public demo UI. Compute ni **RunPod Serverless** (scale-to-zero); "
        "Space hii ni CPU bure na **haiunganishi** production stack. "
        "Token zinatiririka live. Jibu la kwanza baada ya muda wa utulivu "
        "linaweza kuchukua ~90 s (cold start); mabp ni sekunde chache."
    )
    chatbot = gr.ChatInterface(
        fn=chat,
        additional_inputs=[
            gr.Slider(64, 1024, value=256, step=64,
                      label="Max tokens (jibu) — ongeza kama jibu linakatika"),
            gr.Slider(0.0, 1.0, value=0.3, step=0.1, label="Temperature"),
        ],
        examples=[["Eleza kwa ufupi: inference ya LLM inafanyaje kazi?"],
                  ["What is AWQ quantization in one paragraph?"]],
    )

demo.launch()
