"""Typed domain errors for the LLM task layer.

All errors subclass ``LLMTaskError`` so callers can catch the whole family or a
specific subclass. These are domain exceptions (not HTTP statuses); callers in
Stages 01-05 map them to their own responses as needed.
"""


class LLMTaskError(Exception):
    """Base error for all LLM task layer failures."""


class ConfigurationError(LLMTaskError):
    """Raised when the LLM configuration is missing or invalid."""


class ProviderError(LLMTaskError):
    """Raised when an unsupported or unknown LLM provider is requested."""


class MalformedOutputError(LLMTaskError):
    """Raised when the LLM returns output that cannot be parsed as valid JSON."""


class ValidationError(LLMTaskError):
    """Raised when parsed output fails schema validation or inputs are invalid."""


class GroundingError(LLMTaskError):
    """Raised when a response fails grounding guardrails (missing citations/pages)."""


class RetryExhaustedError(LLMTaskError):
    """Raised when retries are exhausted without producing valid output."""

    def __init__(self, message: str, retry_count: int = 0):
        super().__init__(message)
        self.retry_count = retry_count


class NotFoundError(LLMTaskError):
    """Raised when a requested resource (e.g. prompt template) is not found."""


class SettingsError(LLMTaskError):
    """Raised when LLM settings are missing or invalid."""
