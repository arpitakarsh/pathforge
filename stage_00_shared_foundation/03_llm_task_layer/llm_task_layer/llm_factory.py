"""Provider factory for the LLM task layer.

This is the ONLY module that imports provider packages (langchain-openai,
langchain-google-genai). All provider imports are lazy (inside factory
functions), so a missing provider package never breaks imports or tests.

Every provider exposes the provider-neutral :class:`LLMProvider` interface.
"""

from __future__ import annotations

from typing import List, Protocol, runtime_checkable

from .errors import ProviderError, SettingsError
from .settings import LLMSettings, TASK_ROUTE_MAP


class LangChainAdapter:
    """Wraps a LangChain chat model to expose :meth:`invoke` returning :class:`str`."""

    def __init__(self, client) -> None:
        self._client = client

    def invoke(self, messages: List) -> str:
        response = self._client.invoke(messages)
        content = getattr(response, "content", None)
        if content is None:
            content = str(response)
        return content


@runtime_checkable
class LLMProvider(Protocol):
    """Provider-neutral interface with a single method: ``invoke``.

    Any object with ``invoke(messages) -> str`` satisfies this interface. The
    runner, prompt templates, and guardrails depend only on this protocol,
    never on a concrete provider class.
    """

    def invoke(self, messages: List) -> str:
        """Call the model with ``messages`` and return the completion text."""


class FakeLLM:
    """Deterministic fake LLM implementing :class:`LLMProvider`.

    Needs no API keys and makes no network calls. Used in tests and when
    ``LLM_PROVIDER=fake``.
    """

    def __init__(self, responses=None) -> None:
        self.responses = list(responses or [])
        self.calls: List[List] = []

    def invoke(self, messages: List) -> str:
        self.calls.append(list(messages))
        if not self.responses:
            raise AssertionError("FakeLLM ran out of queued responses.")
        return self.responses.pop(0)


def get_llm_provider(route: str, settings: LLMSettings) -> LLMProvider:
    """Return an LLM provider for the given logical route.

    The provider type and model name come from ``settings``. Switching
    ``LLM_PROVIDER`` (or a route's model name) requires no changes anywhere
    else in the codebase.
    """
    if route not in TASK_ROUTE_MAP.values():
        raise SettingsError(f"Unknown route: {route!r}")

    settings.require_key()
    model_name = settings.model_for_route(route)

    if settings.provider == "fake":
        return FakeLLM()

    if settings.provider == "openai":
        return _openai_provider(model_name, settings)

    if settings.provider == "gemini":
        return _gemini_provider(model_name, settings)

    raise ProviderError(f"Unsupported provider: {settings.provider!r}")


def _openai_provider(model_name: str, settings: LLMSettings) -> LLMProvider:
    # Lazy import: langchain-openai is optional.
    from langchain_openai import ChatOpenAI  # noqa: PLC0415

    client = ChatOpenAI(
        model=model_name,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        request_timeout=settings.timeout_seconds,
        max_retries=settings.max_retries,
        api_key=settings.openai_api_key,
    )
    return LangChainAdapter(client)


def _gemini_provider(model_name: str, settings: LLMSettings) -> LLMProvider:
    # Lazy import: langchain-google-genai is optional.
    from langchain_google_genai import ChatGoogleGenerativeAI  # noqa: PLC0415

    client = ChatGoogleGenerativeAI(
        model=model_name,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        timeout=settings.timeout_seconds,
        max_retries=settings.max_retries,
        google_api_key=settings.google_api_key,
    )
    return LangChainAdapter(client)
