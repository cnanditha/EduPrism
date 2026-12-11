"""Talks to the local model through Ollama's native chat API.

We use the native endpoint (not the OpenAI-compatible one) because it has a proper
`think: false` switch, so we no longer paste a control word like /no_think into the prompt
(the model used to echo it back)."""
import re
import httpx
from app.config import settings


class LLMError(Exception):
    pass


def _native_chat_url() -> str:
    base = settings.llm_base_url.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return f"{base}/api/chat"


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"\s*/(no_)?think\b", "", text)  # safety net for stray control words
    return text.strip()


async def chat(prompt: str, system: str | None = None, temperature: float = 0.2, timeout: float = 120.0) -> str:
    """Send one prompt to the model and return its text reply."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if settings.llm_disable_thinking:
        payload["think"] = False  # answer straight away, no long reasoning phase

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(_native_chat_url(), json=payload)
            r.raise_for_status()
    except httpx.ConnectError as e:
        raise LLMError("Cannot reach Ollama. Is it running? (open the Ollama app or run `ollama serve`)") from e
    except httpx.HTTPStatusError as e:
        raise LLMError(f"Ollama returned {e.response.status_code}: {e.response.text[:200]}") from e
    except httpx.TimeoutException as e:
        raise LLMError("The model took too long (the first call loads it into memory; try again).") from e

    return _clean(r.json()["message"]["content"])
