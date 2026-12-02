"""Tests for llm_factory.py. Zero real providers; no network.

Provider packages are mocked via ``sys.modules`` so the factory can be
exercised without installing or calling any real provider.
"""

import sys
from unittest.mock import MagicMock

import pytest

from llm_task_layer.errors import ProviderError, SettingsError
from llm_task_layer.llm_factory import (
    FakeLLM,
    LLMProvider,
    LangChainAdapter,
    get_llm_provider,
)
from llm_task_layer.settings import LLMSettings


def _settings(provider="fake", **env_overrides):
    return LLMSettings(
        provider=provider,
        route_models={
            "extraction": "m-ext",
            "grading": "m-grad",
            "tutoring": "m-tutor",
        },
        openai_api_key=env_overrides.get("OPENAI_API_KEY"),
        google_api_key=env_overrides.get("GOOGLE_API_KEY"),
        temperature=0.0,
        max_tokens=None,
        timeout_seconds=60.0,
        max_retries=3,
    )


def _mock_provider_module(monkeypatch, name):
    mock_module = MagicMock()
    mock_module.ChatOpenAI.return_value = MagicMock() if name == "langchain_openai" else None
    mock_module.ChatGoogleGenerativeAI.return_value = MagicMock() if name == "langchain_google_genai" else None
    monkeypatch.setitem(sys.modules, name, mock_module)
    return mock_module


def test_factory_fake_returns_fakellm_no_keys():
    provider = get_llm_provider("extraction", _settings("fake"))
    assert isinstance(provider, FakeLLM)
    assert isinstance(provider, LLMProvider)


def test_factory_openai_returns_adapter(monkeypatch):
    mock_module = _mock_provider_module(monkeypatch, "langchain_openai")
    s = _settings("openai", OPENAI_API_KEY="sk-test")
    provider = get_llm_provider("extraction", s)
    assert isinstance(provider, LangChainAdapter)
    mock_module.ChatOpenAI.assert_called_once()
    kwargs = mock_module.ChatOpenAI.call_args.kwargs
    assert kwargs["model"] == "m-ext"
    assert kwargs["api_key"] == "sk-test"


def test_factory_gemini_returns_adapter(monkeypatch):
    mock_module = _mock_provider_module(monkeypatch, "langchain_google_genai")
    s = _settings("gemini", GOOGLE_API_KEY="google-key")
    provider = get_llm_provider("tutoring", s)
    assert isinstance(provider, LangChainAdapter)
    mock_module.ChatGoogleGenerativeAI.assert_called_once()
    kwargs = mock_module.ChatGoogleGenerativeAI.call_args.kwargs
    assert kwargs["model"] == "m-tutor"
    assert kwargs["google_api_key"] == "google-key"


def test_factory_route_model_mapping(monkeypatch):
    mock_module = _mock_provider_module(monkeypatch, "langchain_openai")
    s = _settings("openai", OPENAI_API_KEY="sk-test")
    get_llm_provider("extraction", s)
    get_llm_provider("grading", s)
    get_llm_provider("tutoring", s)
    calls = mock_module.ChatOpenAI.call_args_list
    assert calls[0].kwargs["model"] == "m-ext"
    assert calls[1].kwargs["model"] == "m-grad"
    assert calls[2].kwargs["model"] == "m-tutor"


def test_factory_unknown_provider_raises():
    s = _settings("bedrock")  # bypasses load_settings validation
    with pytest.raises((SettingsError, ProviderError)):
        get_llm_provider("extraction", s)


def test_factory_missing_openai_key_raises():
    s = _settings("openai")  # no key
    with pytest.raises(SettingsError) as exc:
        get_llm_provider("extraction", s)
    assert "OPENAI_API_KEY" in str(exc.value)


def test_factory_missing_gemini_key_raises():
    s = _settings("gemini")
    with pytest.raises(SettingsError) as exc:
        get_llm_provider("extraction", s)
    assert "GOOGLE_API_KEY" in str(exc.value)


def test_factory_unknown_route_raises():
    s = _settings("fake")
    with pytest.raises(SettingsError):
        get_llm_provider("no_such_route", s)


def test_fakellm_implements_interface_and_records_calls():
    llm = FakeLLM(["first", "second"])
    assert isinstance(llm, LLMProvider)
    r1 = llm.invoke([object()])
    r2 = llm.invoke([object()])
    assert r1 == "first"
    assert r2 == "second"
    assert len(llm.calls) == 2


def test_fakellm_runs_out_of_responses():
    llm = FakeLLM(["only one"])
    llm.invoke([object()])
    with pytest.raises(AssertionError):
        llm.invoke([object()])
