"""Provider-agnostic text generation layer.

Agents depend only on the small :class:`TextGenerator` protocol, never
on a specific vendor SDK. Two implementations are provided, selected
by ``LLM_PROVIDER``:

* :class:`OllamaLLM` — the default. Talks to a local Ollama server
  (``OLLAMA_BASE_URL``, default ``http://localhost:11434``) via
  LangChain's ``ChatOllama``, using ``OLLAMA_MODEL``.
* :class:`GeminiLLM` — optional Google Gemini provider.
* :class:`OpenAICompatibleLLM` — OpenAI-compatible chat API.

There is deliberately no fake/demo generator in the shipped
application.

Prompt convention: agents embed ``TASK:<name>`` and a
``PAYLOAD_JSON:`` block in the user prompt.
"""

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

from .config import Settings

logger = logging.getLogger(__name__)

_PAYLOAD_MARKER = "PAYLOAD_JSON:"


def build_prompt(
    task: str,
    instruction: str,
    payload: dict[str, Any],
) -> str:
    """Assemble an agent prompt following the shared convention."""
    return (
        f"TASK:{task}\n\n{instruction}\n\n"
        f"{_PAYLOAD_MARKER}\n"
        f"{json.dumps(payload, indent=2, ensure_ascii=False)}"
    )


class TextGenerator(Protocol):
    """Minimal interface every agent uses to generate text."""

    def complete(self, system: str, user: str) -> str:
        """Return generated text for the given system/user prompts."""
        ...


class LLMConfigurationError(ValueError):
    """Selected provider is missing required configuration."""


class LLMResponseError(RuntimeError):
    """The LLM returned an empty/unusable response."""


def validate_llm_response(content: object, provider: str) -> str:
    """Return generated text, or raise if it is empty/unusable."""
    text = content if isinstance(content, str) else str(content or "")

    if not text.strip():
        raise LLMResponseError(
            f"The {provider} model returned an empty response. "
            "Please try again; if it keeps happening, check the model "
            "name/configuration."
        )

    return text


class OllamaUnavailableError(RuntimeError):
    """Ollama server/model is unavailable; message explains the fix."""


def _ollama_fix_steps(settings: Settings) -> str:
    return (
        "To fix this:\n"
        "  1. Install Ollama from https://ollama.com (skip if installed).\n"
        "  2. Make sure Ollama is running (open the Ollama app, or run "
        "`ollama serve` in a terminal).\n"
        f"  3. Download the model once:  ollama pull {settings.ollama_model}\n"
        "  4. Verify with:  ollama list\n"
        "  5. Then run this project again. "
        "You can also run `python scripts/check_ollama.py` first to "
        "check your setup."
    )


def _server_unreachable_message(
    settings: Settings,
    detail: str = "",
) -> str:
    message = (
        f"Could not reach the Ollama server at {settings.ollama_base_url}. "
        "The research agents need Ollama running locally to generate text "
        "(no API key is needed).\n"
    )

    if detail:
        message += f"Details: {detail}\n"

    return message + _ollama_fix_steps(settings)


def _model_missing_message(
    settings: Settings,
    installed: list[str],
) -> str:
    installed_text = ", ".join(installed) if installed else "(none)"

    return (
        f"Ollama is running, but the model '{settings.ollama_model}' is "
        f"not downloaded yet. Installed models: {installed_text}.\n"
        f"Download it once with:\n"
        f"  ollama pull {settings.ollama_model}\n"
        "Or set MODEL_NAME (or OLLAMA_MODEL) in your `.env` file to a "
        "model you already have (see `ollama list`), then run the "
        "project again."
    )


def _model_matches(installed: list[str], wanted: str) -> bool:
    """Check whether the configured model is installed."""
    if wanted in installed:
        return True

    if ":" not in wanted:
        return any(name.startswith(wanted + ":") for name in installed)

    return False


def list_ollama_models(
    settings: Settings,
    *,
    timeout: float = 5.0,
) -> list[str]:
    """Return installed model names from the Ollama server."""
    url = f"{settings.ollama_base_url}/api/tags"

    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))

    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise OllamaUnavailableError(
            _server_unreachable_message(settings, str(exc))
        ) from exc

    models = data.get("models") or []

    return [
        str(model.get("name", ""))
        for model in models
        if isinstance(model, dict) and model.get("name")
    ]


def ensure_ollama_available(settings: Settings) -> list[str]:
    """Verify that Ollama is reachable and the configured model exists."""
    installed = list_ollama_models(settings)

    if not _model_matches(installed, settings.ollama_model):
        raise OllamaUnavailableError(
            _model_missing_message(settings, installed)
        )

    return installed


def _ensure_localhost_bypasses_proxy() -> None:
    """Keep local Ollama traffic out of any HTTP proxy."""
    for key in ("NO_PROXY", "no_proxy"):
        raw = os.environ.get(key, "")

        entries = [
            entry.strip()
            for entry in raw.split(",")
            if entry.strip()
            and "[" not in entry
            and "::" not in entry
        ]

        for host in ("localhost", "127.0.0.1"):
            if host not in entries:
                entries.append(host)

        os.environ[key] = ",".join(entries)


class OllamaLLM:
    """Text generator backed by a local Ollama server."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

        _ensure_localhost_bypasses_proxy()

        try:
            from langchain_ollama import ChatOllama

        except ImportError as exc:
            raise OllamaUnavailableError(
                "The `langchain-ollama` package is not installed. "
                "Install the project dependencies first:\n"
                "  pip install -r requirements.txt\n"
                + _ollama_fix_steps(settings)
            ) from exc

        self._chat = ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=0.3,
            # Keep the existing context setting.
            num_ctx=settings.ollama_num_ctx,
            # Keep the existing output token limit.
            num_predict=settings.ollama_num_predict,
            # Keep the existing request timeout.
            client_kwargs={"timeout": 600},
        )

    def complete(self, system: str, user: str) -> str:
        """Generate text and log Ollama performance metrics."""
        started_at = time.perf_counter()

        logger.info(
            "OLLAMA START | model=%s | prompt_chars=%d",
            self._settings.ollama_model,
            len(system) + len(user),
        )

        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            response = self._chat.invoke(
                [
                    SystemMessage(content=system),
                    HumanMessage(content=user),
                ]
            )

            result = validate_llm_response(
                response.content,
                "Ollama",
            )

            elapsed = time.perf_counter() - started_at

            # Read performance metrics returned by Ollama.
            metadata = getattr(response, "response_metadata", {}) or {}

            eval_count = metadata.get("eval_count") or 0
            eval_duration = metadata.get("eval_duration") or 0

            prompt_eval_count = metadata.get("prompt_eval_count") or 0
            prompt_eval_duration = (
                metadata.get("prompt_eval_duration") or 0
            )

            # Ollama reports durations in nanoseconds.
            tokens_per_second = (
                eval_count / (eval_duration / 1_000_000_000)
                if eval_count and eval_duration
                else 0.0
            )

            logger.info(
                "OLLAMA COMPLETE | model=%s | duration=%.2fs | "
                "output_chars=%d | generated_tokens=%s | "
                "tokens_per_second=%.2f | prompt_tokens=%s | "
                "prompt_eval_duration=%.2fs",
                self._settings.ollama_model,
                elapsed,
                len(result),
                eval_count,
                tokens_per_second,
                prompt_eval_count,
                prompt_eval_duration / 1_000_000_000,
            )

            return result

        except Exception as exc:
            elapsed = time.perf_counter() - started_at

            logger.exception(
                "OLLAMA FAILED | model=%s | duration=%.2fs",
                self._settings.ollama_model,
                elapsed,
            )

            raise self._translate_error(exc) from exc

    def _translate_error(self, exc: Exception) -> Exception:
        """Convert Ollama connection/model errors into friendly guidance."""
        text = str(exc).lower()
        name = type(exc).__name__.lower()

        if "not found" in text and "model" in text:
            return OllamaUnavailableError(
                _model_missing_message(self._settings, [])
            )

        if (
            "connect" in name
            or "connection" in text
            or "timed out" in text
            or "timeout" in name
            or "refused" in text
        ):
            return OllamaUnavailableError(
                _server_unreachable_message(self._settings, str(exc))
            )

        return exc


class OpenAICompatibleLLM:
    """Text generator backed by an OpenAI-compatible chat endpoint."""

    def __init__(self, settings: Settings) -> None:
        if not settings.llm_api_key:
            raise ValueError(
                "LLM_API_KEY is required for OpenAICompatibleLLM."
            )

        from langchain_openai import ChatOpenAI

        kwargs: dict[str, Any] = {
            "api_key": settings.llm_api_key,
            "model": settings.llm_model,
            "temperature": 0.3,
        }

        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url

        self._chat = ChatOpenAI(**kwargs)

    def complete(self, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        response = self._chat.invoke(
            [
                SystemMessage(content=system),
                HumanMessage(content=user),
            ]
        )

        return validate_llm_response(
            response.content,
            "hosted LLM",
        )


class GeminiLLM:
    """Optional Google Gemini provider."""

    def __init__(self, settings: Settings) -> None:
        if not settings.google_api_key:
            raise LLMConfigurationError(
                "LLM_PROVIDER=gemini requires GOOGLE_API_KEY in your "
                "`.env` file. Get a free key from Google AI Studio "
                "(https://aistudio.google.com/apikey), add "
                "GOOGLE_API_KEY=<your key> and optionally "
                "MODEL_NAME=<model> to `.env`, then run again. "
                "Or switch back to the default LLM_PROVIDER=ollama, "
                "which needs no key."
            )

        self._settings = settings

        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

        except ImportError as exc:
            raise LLMConfigurationError(
                "The `langchain-google-genai` package is not installed. "
                "Run `pip install -r requirements.txt`."
            ) from exc

        self._chat = ChatGoogleGenerativeAI(
            model=settings.model_name,
            google_api_key=settings.google_api_key,
            temperature=0.3,
        )

    def complete(self, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        response = self._chat.invoke(
            [
                SystemMessage(content=system),
                HumanMessage(content=user),
            ]
        )

        return validate_llm_response(
            response.content,
            "Gemini",
        )


def create_llm(settings: Settings) -> TextGenerator:
    """Create the generator for the configured provider."""
    if settings.llm_provider == "ollama":
        return OllamaLLM(settings)

    if settings.llm_provider == "gemini":
        return GeminiLLM(settings)

    if not settings.llm_api_key:
        raise LLMConfigurationError(
            "LLM_PROVIDER=openai-compatible requires LLM_API_KEY in "
            "your `.env` file (or switch back to the default "
            "LLM_PROVIDER=ollama, which needs no key)."
        )

    return OpenAICompatibleLLM(settings)