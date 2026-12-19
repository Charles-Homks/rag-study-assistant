"""Language-model providers behind one small interface.

Most hosted and local model servers speak the OpenAI Chat Completions protocol, so a
single adapter covers Gemini, Groq, OpenRouter, Ollama and OpenAI by changing the
base URL. Anthropic has its own adapter. Every failure is translated into a clear
``LLMError`` so the UI can say what went wrong (bad key, no quota, server down)
instead of silently producing low-quality output.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings
from app.core.errors import LLMError, LLMNotConfigured


@dataclass(frozen=True)
class ProviderSpec:
    base_url: str | None
    default_model: str
    key_env: str | None  # conventional env var, used if LLM_API_KEY is unset
    needs_key: bool = True


PROVIDERS: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-flash-latest",
        "GEMINI_API_KEY",
    ),
    "groq": ProviderSpec(
        "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "GROQ_API_KEY"
    ),
    "openrouter": ProviderSpec(
        "https://openrouter.ai/api/v1",
        "meta-llama/llama-3.3-70b-instruct:free",
        "OPENROUTER_API_KEY",
    ),
    "ollama": ProviderSpec("http://localhost:11434/v1", "llama3.2", None, needs_key=False),
    "openai": ProviderSpec(None, "gpt-4.1-mini", "OPENAI_API_KEY"),
    "anthropic": ProviderSpec(None, "claude-haiku-5-5", "ANTHROPIC_API_KEY"),
}

Message = dict[str, str]


class LLM(Protocol):
    name: str
    model: str

    def complete(
        self, messages: list[Message], *, max_tokens: int = 1200, json_mode: bool = False
    ) -> str: ...

    def stream(self, messages: list[Message], *, max_tokens: int = 1200) -> Iterator[str]: ...


def _explain(exc: Exception, provider: str) -> LLMError:
    status = getattr(exc, "status_code", None)
    text = str(exc)
    if status == 401 or "invalid_api_key" in text or "API key not valid" in text:
        msg = f"The {provider} API key was rejected. Check that you pasted only the key itself."
    elif status == 429 or "quota" in text.lower():
        msg = (
            f"{provider} refused the request: rate limit or quota exceeded. "
            "Wait or switch provider."
        )
    elif status == 404:
        msg = f"The model was not found on {provider}. Check LLM_MODEL."
    elif "Connection" in type(exc).__name__ or "connect" in text.lower():
        msg = f"Could not reach {provider}. Is the server running and the network available?"
    else:
        msg = f"{provider} error: {type(exc).__name__}: {text[:200]}"
    return LLMError(msg)


class OpenAICompatible:
    def __init__(
        self, name: str, model: str, api_key: str, base_url: str | None, temperature: float
    ) -> None:
        from openai import OpenAI

        self.name, self.model, self.temperature = name, model, temperature
        self._client = OpenAI(api_key=api_key, base_url=base_url, max_retries=2, timeout=90)

    def complete(
        self, messages: list[Message], *, max_tokens: int = 1200, json_mode: bool = False
    ) -> str:
        kwargs: dict[str, Any] = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self.temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
        except Exception as exc:
            raise _explain(exc, self.name) from exc
        text = resp.choices[0].message.content if resp.choices else None
        if not text:
            raise LLMError(f"{self.name} returned an empty response.")
        return text

    def stream(self, messages: list[Message], *, max_tokens: int = 1200) -> Iterator[str]:
        try:
            events = self._client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self.temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            for event in events:  # type: ignore[union-attr]
                if event.choices and event.choices[0].delta.content:  # type: ignore[union-attr]
                    yield event.choices[0].delta.content  # type: ignore[union-attr]
        except LLMError:
            raise
        except Exception as exc:
            raise _explain(exc, self.name) from exc


class AnthropicLLM:
    def __init__(self, model: str, api_key: str, temperature: float) -> None:
        from anthropic import Anthropic

        self.name, self.model, self.temperature = "anthropic", model, temperature
        self._client = Anthropic(api_key=api_key, max_retries=2, timeout=90)

    @staticmethod
    def _split(messages: list[Message]) -> tuple[str, list[Message]]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        return system, [m for m in messages if m["role"] != "system"]

    def complete(
        self, messages: list[Message], *, max_tokens: int = 1200, json_mode: bool = False
    ) -> str:
        system, rest = self._split(messages)
        try:
            resp = self._client.messages.create(
                model=self.model,
                system=system,
                messages=rest,  # type: ignore[arg-type]
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise _explain(exc, self.name) from exc
        return "".join(getattr(b, "text", "") for b in resp.content)

    def stream(self, messages: list[Message], *, max_tokens: int = 1200) -> Iterator[str]:
        system, rest = self._split(messages)
        try:
            with self._client.messages.stream(
                model=self.model,
                system=system,
                messages=rest,  # type: ignore[arg-type]
                max_tokens=max_tokens,
            ) as s:
                yield from s.text_stream
        except Exception as exc:
            raise _explain(exc, self.name) from exc


class NoLLM:
    name = "none"
    model = ""

    def complete(
        self, messages: list[Message], *, max_tokens: int = 1200, json_mode: bool = False
    ) -> str:
        raise LLMNotConfigured(
            "No language model is configured. Set LLM_PROVIDER and LLM_API_KEY "
            "(Gemini has a free tier), or run Ollama locally. Search still works."
        )

    def stream(self, messages: list[Message], *, max_tokens: int = 1200) -> Iterator[str]:
        self.complete(messages)
        yield ""


def build_llm(settings: Settings) -> LLM:
    provider = settings.llm_provider
    if provider == "none":
        return NoLLM()
    spec = PROVIDERS[provider]
    key = settings.llm_api_key or (os.getenv(spec.key_env) if spec.key_env else None)
    if spec.needs_key and not key:
        return NoLLM()
    model = settings.llm_model or spec.default_model
    if provider == "anthropic":
        return AnthropicLLM(model, key or "", settings.llm_temperature)
    return OpenAICompatible(
        provider,
        model,
        key or "ollama",
        settings.llm_base_url or spec.base_url,
        settings.llm_temperature,
    )


def parse_json(text: str) -> Any:
    """Parse a JSON object from model output, tolerating code fences and preamble."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
    raise LLMError("The model returned output that was not valid JSON. Try again.")
