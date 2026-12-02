"""Tests for settings.py. Zero real providers; no network."""

import pytest

from llm_task_layer.errors import SettingsError
from llm_task_layer.settings import (
    LLMSettings,
    TASK_ROUTE_MAP,
    VALID_PROVIDERS,
    load_settings,
)


def _setenv(monkeypatch, **kwargs):
    for k, v in kwargs.items():
        monkeypatch.setenv(k, v)


def _delenv(monkeypatch, *keys):
    for k in keys:
        monkeypatch.delenv(k, raising=False)


def test_load_settings_defaults(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="fake")
    _delenv(monkeypatch, "OPENAI_API_KEY", "GOOGLE_API_KEY", "LLM_MODEL")
    s = load_settings()
    assert s.provider == "fake"
    assert s.route_models["extraction"] == "gpt-4o-mini"
    assert s.route_models["grading"] == "gpt-4o-mini"
    assert s.route_models["tutoring"] == "gpt-4o-mini"
    assert s.openai_api_key is None
    assert s.google_api_key is None
    assert s.temperature == 0.0
    assert s.max_tokens is None
    assert s.timeout_seconds == 60.0
    assert s.max_retries == 3


def test_load_settings_openai_from_env(monkeypatch):
    _setenv(
        monkeypatch,
        LLM_PROVIDER="openai",
        OPENAI_API_KEY="sk-test",
        MODEL_EXTRACTION="gpt-4",
        MODEL_GRADING="gpt-4",
        MODEL_TUTORING="gpt-4",
        LLM_TEMPERATURE="0.7",
        LLM_MAX_TOKENS="512",
        LLM_MAX_RETRIES="2",
    )
    s = load_settings()
    assert s.provider == "openai"
    assert s.openai_api_key == "sk-test"
    assert s.model_for_route("extraction") == "gpt-4"
    assert s.model_for_route("grading") == "gpt-4"
    assert s.model_for_route("tutoring") == "gpt-4"
    assert s.temperature == 0.7
    assert s.max_tokens == 512
    assert s.max_retries == 2


def test_load_settings_gemini_from_env(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="gemini", GOOGLE_API_KEY="google-test-key")
    s = load_settings()
    assert s.provider == "gemini"
    assert s.google_api_key == "google-test-key"


def test_load_settings_invalid_provider_raises(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="bedrock")
    with pytest.raises(SettingsError):
        load_settings()


def test_require_key_openai_missing(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="openai")
    _delenv(monkeypatch, "OPENAI_API_KEY")
    s = load_settings()
    with pytest.raises(SettingsError) as exc:
        s.require_key()
    assert "OPENAI_API_KEY" in str(exc.value)


def test_require_key_gemini_missing(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="gemini")
    _delenv(monkeypatch, "GOOGLE_API_KEY")
    s = load_settings()
    with pytest.raises(SettingsError) as exc:
        s.require_key()
    assert "GOOGLE_API_KEY" in str(exc.value)


def test_require_key_fake_ok_without_keys(monkeypatch):
    _setenv(monkeypatch, LLM_PROVIDER="fake")
    _delenv(monkeypatch, "OPENAI_API_KEY", "GOOGLE_API_KEY")
    s = load_settings()
    s.require_key()  # no error for fake provider


def test_valid_providers():
    assert "openai" in VALID_PROVIDERS
    assert "gemini" in VALID_PROVIDERS
    assert "fake" in VALID_PROVIDERS


def test_task_route_map_covers_all_types():
    for route in TASK_ROUTE_MAP.values():
        assert route in ("extraction", "grading", "tutoring")


def test_llm_settings_is_frozen():
    s = LLMSettings(
        provider="fake",
        route_models={"extraction": "m", "grading": "m", "tutoring": "m"},
        openai_api_key=None,
        google_api_key=None,
        temperature=0.0,
        max_tokens=None,
        timeout_seconds=60.0,
        max_retries=3,
    )
    with pytest.raises(Exception):
        s.provider = "openai"


def test_model_for_route_unknown_route_raises():
    s = LLMSettings(
        provider="fake",
        route_models={"extraction": "m", "grading": "m", "tutoring": "m"},
        openai_api_key=None,
        google_api_key=None,
        temperature=0.0,
        max_tokens=None,
        timeout_seconds=60.0,
        max_retries=3,
    )
    with pytest.raises(SettingsError):
        s.model_for_route("no_such_route")
