"""Integration tests for the full run_structured_task flow with grounding.

Zero real LLM calls; uses FakeLLM (LLM_PROVIDER=fake), no keys, no network.
"""

import pytest

from llm_task_layer.errors import RetryExhaustedError
from llm_task_layer.llm_factory import FakeLLM
from llm_task_layer.models import GroundingRequirement
from llm_task_layer.runner import run_structured_task
from llm_task_layer.settings import load_settings


class GroundedSchema:
    """Not used directly; we use plain dict validation via Pydantic inline."""

    pass


def _settings(monkeypatch, max_retries=3):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_MAX_RETRIES", str(max_retries))
    return load_settings()


from pydantic import BaseModel, Field  # noqa: E402


class ExplanationSchema(BaseModel):
    explanation: str
    citations: list[dict] = Field(default_factory=list)


def test_integration_grounded_json_returns_grounded_true(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(
        [
            '{"explanation": "The heart pumps blood.", '
            '"citations": [{"chunk_id": "c1", "page_number": 1, "quote": "pumps blood"}]}'
        ]
    )
    available = {"c1": {"text": "The heart pumps blood.", "page_number": 1}}
    grounding = GroundingRequirement(
        required=True,
        required_chunk_ids=["c1"],
        require_page_citations=True,
    )
    result = run_structured_task(
        task_type="grounded_tutoring",
        template_id="grounded_tutoring",
        variables={"question": "Q", "chunks": "chunks"},
        output_schema=ExplanationSchema,
        grounding=grounding,
        settings=settings,
        llm=llm,
        available_chunks=available,
    )
    assert result.grounded is True
    assert len(result.citations) == 1
    assert result.citations[0].chunk_id == "c1"
    assert result.retry_count == 0
    assert result.parsed["explanation"] == "The heart pumps blood."


def test_integration_ungrounded_then_grounded_retry(monkeypatch):
    settings = _settings(monkeypatch, max_retries=3)
    available = {"c1": {"text": "The heart pumps blood.", "page_number": 1}}
    grounding = GroundingRequirement(
        required=True,
        required_chunk_ids=["c1"],
        require_page_citations=True,
    )
    llm = FakeLLM(
        [
            '{"explanation": "The heart pumps blood."}',  # no citations -> ungrounded
            '{"explanation": "The heart pumps blood.", '
            '"citations": [{"chunk_id": "c1", "page_number": 1}]}',
        ]
    )
    result = run_structured_task(
        task_type="grounded_tutoring",
        template_id="grounded_tutoring",
        variables={"question": "Q", "chunks": "chunks"},
        output_schema=ExplanationSchema,
        grounding=grounding,
        settings=settings,
        llm=llm,
        available_chunks=available,
    )
    assert result.grounded is True
    assert result.retry_count == 1


def test_integration_grounding_fails_all_retries_exhausted(monkeypatch):
    settings = _settings(monkeypatch, max_retries=2)
    available = {"c1": {"text": "x", "page_number": 1}}
    grounding = GroundingRequirement(
        required=True,
        required_chunk_ids=["c1"],
        require_page_citations=True,
    )
    # Always returns ungrounded JSON.
    llm = FakeLLM(['{"explanation": "no citations"}'] * 5)
    with pytest.raises(RetryExhaustedError) as exc_info:
        run_structured_task(
            task_type="grounded_tutoring",
            template_id="grounded_tutoring",
            variables={"question": "Q", "chunks": "chunks"},
            output_schema=ExplanationSchema,
            grounding=grounding,
            settings=settings,
            llm=llm,
            available_chunks=available,
        )
    assert exc_info.value.retry_count == 2
