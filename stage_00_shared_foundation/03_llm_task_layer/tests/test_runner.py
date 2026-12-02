"""Tests for runner.py. Zero real LLM calls; no network; LLM_PROVIDER=fake."""

import pytest
from pydantic import BaseModel, Field

from llm_task_layer.errors import RetryExhaustedError, ValidationError
from llm_task_layer.llm_factory import FakeLLM
from llm_task_layer.models import TaskType
from llm_task_layer.runner import run_structured_task
from llm_task_layer.settings import load_settings


class ConceptSchema(BaseModel):
    name: str
    definition: str
    difficulty: float = Field(ge=0, le=1)


class NotPydantic:
    """Not a Pydantic model, used to test invalid output_schema input."""


def _fake_settings(monkeypatch, max_retries=3):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    if max_retries is not None:
        monkeypatch.setenv("LLM_MAX_RETRIES", str(max_retries))
    return load_settings()


def test_runner_happy_path_valid_json(monkeypatch):
    settings = _fake_settings(monkeypatch)
    llm = FakeLLM(
        ['{"name": "Photosynthesis", "definition": "X", "difficulty": 0.4}']
    )
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "some chunk text"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.raw_completion == '{"name": "Photosynthesis", "definition": "X", "difficulty": 0.4}'
    assert result.parsed == {"name": "Photosynthesis", "definition": "X", "difficulty": 0.4}
    assert result.retry_count == 0
    assert result.grounded is False
    assert result.citations == []
    assert result.task_type == "concept_extraction"
    assert result.template_id == "concept_extraction"
    assert len(llm.calls) == 1
    assert any("some chunk text" in m.content for m in llm.calls[0])


def test_runner_handles_fenced_json_block(monkeypatch):
    settings = _fake_settings(monkeypatch)
    llm = FakeLLM(['```json\n{"name": "Y", "definition": "D", "difficulty": 0.9}\n```'])
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.retry_count == 0
    assert result.parsed["name"] == "Y"


def test_runner_handles_json_embedded_in_text(monkeypatch):
    settings = _fake_settings(monkeypatch)
    llm = FakeLLM(
        ['Here is the result: {"name": "Z", "definition": "D", "difficulty": 0.1} done.']
    )
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.retry_count == 0
    assert result.parsed["name"] == "Z"


def test_runner_invalid_output_schema_raises(monkeypatch):
    settings = _fake_settings(monkeypatch)
    llm = FakeLLM(['{}'])
    with pytest.raises(ValidationError):
        run_structured_task(
            task_type="concept_extraction",
            template_id="concept_extraction",
            variables={"chunks": "c"},
            output_schema=NotPydantic,
            settings=settings,
            llm=llm,
        )


def test_runner_malformed_then_valid_retry(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=3)
    llm = FakeLLM(
        ["not json at all", '{"name": "A", "definition": "D", "difficulty": 0.5}']
    )
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.parsed["name"] == "A"
    assert result.retry_count == 1


def test_runner_schema_fail_then_valid_retry(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=3)
    llm = FakeLLM(
        ['{"name": "A", "definition": "D", "difficulty": 9.0}',
         '{"name": "B", "definition": "D", "difficulty": 0.5}']
    )
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.parsed["name"] == "B"
    assert result.retry_count == 1


def test_runner_malformed_exhausts_retries(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=3)
    llm = FakeLLM(["bad", "also bad", "still bad", "nope"])
    with pytest.raises(RetryExhaustedError) as exc_info:
        run_structured_task(
            task_type="concept_extraction",
            template_id="concept_extraction",
            variables={"chunks": "c"},
            output_schema=ConceptSchema,
            settings=settings,
            llm=llm,
        )
    assert exc_info.value.retry_count == 3


def test_runner_max_retries_zero_raises_immediately(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=0)
    llm = FakeLLM(["not json"])
    with pytest.raises(RetryExhaustedError) as exc_info:
        run_structured_task(
            task_type="concept_extraction",
            template_id="concept_extraction",
            variables={"chunks": "c"},
            output_schema=ConceptSchema,
            settings=settings,
            llm=llm,
        )
    assert exc_info.value.retry_count == 0


def test_runner_empty_completion_treated_as_malformed(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=3)
    llm = FakeLLM(["", "   ", '{"name": "A", "definition": "D", "difficulty": 0.5}'])
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.parsed["name"] == "A"
    assert result.retry_count == 2


def test_runner_injectable_sleep_records_calls(monkeypatch):
    settings = _fake_settings(monkeypatch, max_retries=3)
    sleeps = []
    llm = FakeLLM(["bad", '{"name": "A", "definition": "D", "difficulty": 0.5}'])
    run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
        sleep=lambda d: sleeps.append(d),
    )
    assert len(sleeps) == 1


def test_runner_switching_provider_does_not_change_runner(monkeypatch):
    """The same runner call works regardless of provider (fake used here)."""
    settings = _fake_settings(monkeypatch)
    llm = FakeLLM(['{"name": "A", "definition": "D", "difficulty": 0.5}'])
    result = run_structured_task(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": "c"},
        output_schema=ConceptSchema,
        settings=settings,
        llm=llm,
    )
    assert result.parsed["name"] == "A"
    assert result.model_used == "gpt-4o-mini"
