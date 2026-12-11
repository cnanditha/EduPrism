"""Talks to the local model through Ollama's OpenAI-compatible API."""
import re
import httpx
from app.config import settings


class LLMError(Exception):
    pass


async def chat(prompt: str, system: str | None = None, temperature: float = 0.2, timeout: float = 120.0) -> str:
    """Send one prompt to the model and return its text reply."""
    if settings.llm_disable_thinking:
        prompt = f"{prompt} /no_think"  # makes Qwen3 answer fast, without a long reasoning phase
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                json={"model": settings.llm_model, "messages": messages, "temperature": temperature},
            )
            r.raise_for_status()
    except httpx.ConnectError as e:
        raise LLMError("Cannot reach Ollama. Is `ollama serve` running?") from e
    except httpx.HTTPStatusError as e:
        raise LLMError(f"Ollama returned {e.response.status_code}: {e.response.text[:200]}") from e
    except httpx.TimeoutException as e:
        raise LLMError("The model took too long (first call loads it into memory; try again).") from e

    text = r.json()["choices"][0]["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
