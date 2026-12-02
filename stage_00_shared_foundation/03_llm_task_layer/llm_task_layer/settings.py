"""Application settings for the LLM task layer.

This is the ONLY module that reads provider names, route model names, and API
keys from the environment. Every other module depends on the
:class:`LLMSettings` dataclass only, never on a concrete provider or model
name.
"""

import os
from dataclasses import dataclass
from typing import Final

from dotenv import load_dotenv

from .errors import SettingsError

load_dotenv()

VALID_PROVIDERS: Final = ("openai", "gemini", "fake")

_DEFAULT_ROUTE_MODELS: Final = {
    "extraction": "gpt-4o-mini",
    "grading": "gpt-4o-mini",
    "tutoring": "gpt-4o-mini",
}

_VALID_ROUTES: Final = frozenset(_DEFAULT_ROUTE_MODELS)

# Map each task type to a logical route name.
TASK_ROUTE_MAP: Final = {
    "concept_extraction": "extraction",
    "question_generation": "extraction",
    "rubric_evaluation": "grading",
    "grounded_tutoring": "tutoring",
    "practice_grading": "grading",
    "custom": "extraction",
}


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise SettingsError(
            f"Invalid value for {name}: {raw!r} (must be a float)."
        ) from exc


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise SettingsError(
            f"Invalid value for {name}: {raw!r} (must be an int)."
        ) from exc


def _get_route_models() -> dict[str, str]:
    return {
        route: os.getenv(env_name, default)
        for route, (env_name, default) in {
            "extraction": ("MODEL_EXTRACTION", _DEFAULT_ROUTE_MODELS["extraction"]),
            "grading": ("MODEL_GRADING", _DEFAULT_ROUTE_MODELS["grading"]),
            "tutoring": ("MODEL_TUTORING", _DEFAULT_ROUTE_MODELS["tutoring"]),
        }.items()
    }


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    route_models: dict[str, str]
    openai_api_key: str | None
    google_api_key: str | None
    temperature: float
    max_tokens: int | None
    timeout_seconds: float
    max_retries: int

    def model_for_route(self, route: str) -> str:
        if route not in _VALID_ROUTES:
            raise SettingsError(
                f"Unknown route: {route!r}. Valid: {sorted(_VALID_ROUTES)}"
            )
        return self.route_models[route]

    def require_key(self) -> None:
        """Raise a clear error if the selected real provider lacks an API key."""
        if self.provider == "openai" and not self.openai_api_key:
            raise SettingsError(
                "LLM_PROVIDER=openai but OPENAI_API_KEY is not set. "
                "Set OPENAI_API_KEY or switch LLM_PROVIDER=fake."
            )
        if self.provider == "gemini" and not self.google_api_key:
            raise SettingsError(
                "LLM_PROVIDER=gemini but GOOGLE_API_KEY is not set. "
                "Set GOOGLE_API_KEY or switch LLM_PROVIDER=fake."
            )


def load_settings() -> LLMSettings:
    """Build :class:`LLMSettings` from environment variables.

    Raises:
        SettingsError: if ``LLM_PROVIDER`` is invalid or a real provider is
            selected without its API key.
    """
    provider = os.getenv("LLM_PROVIDER", "fake").lower().strip()
    if provider not in VALID_PROVIDERS:
        raise SettingsError(
            f"Invalid LLM_PROVIDER {provider!r}. Valid: {', '.join(VALID_PROVIDERS)}"
        )

    max_tokens_raw = os.getenv("LLM_MAX_TOKENS")
    max_tokens = int(max_tokens_raw) if max_tokens_raw else None

    return LLMSettings(
        provider=provider,
        route_models=_get_route_models(),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        google_api_key=os.getenv("GOOGLE_API_KEY"),
        temperature=_float_env("LLM_TEMPERATURE", 0.0),
        max_tokens=max_tokens,
        timeout_seconds=_float_env("LLM_TIMEOUT_SECONDS", 60.0),
        max_retries=_int_env("LLM_MAX_RETRIES", 3),
    )
