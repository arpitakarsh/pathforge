"""Tests for models.py (Part 1)."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from llm_task_layer.models import (
    Citation,
    GroundingRequirement,
    LLMModelConfig,
    PromptTemplate,
    StructuredOutputResult,
    TaskType,
)


def test_llm_model_config_happy_path():
    cfg = LLMModelConfig(model_name="gpt-4o")
    assert cfg.provider == "openai"
    assert cfg.model_name == "gpt-4o"
    assert cfg.temperature == 0.0
    assert cfg.max_tokens is None
    assert cfg.timeout_seconds == 60.0
    assert cfg.max_retries == 3


def test_llm_model_config_all_fields():
    cfg = LLMModelConfig(
        provider="openai",
        model_name="gpt-3.5-turbo",
        temperature=0.7,
        max_tokens=256,
        timeout_seconds=30.0,
        max_retries=2,
    )
    assert cfg.model_name == "gpt-3.5-turbo"
    assert cfg.temperature == 0.7
    assert cfg.max_tokens == 256
    assert cfg.timeout_seconds == 30.0
    assert cfg.max_retries == 2


def test_llm_model_config_missing_model_name_raises():
    with pytest.raises(PydanticValidationError):
        LLMModelConfig()


def test_llm_model_config_temperature_out_of_range_raises():
    with pytest.raises(PydanticValidationError):
        LLMModelConfig(model_name="gpt-4o", temperature=2.5)


def test_llm_model_config_temperature_negative_raises():
    with pytest.raises(PydanticValidationError):
        LLMModelConfig(model_name="gpt-4o", temperature=-0.1)


def test_llm_model_config_max_tokens_zero_raises():
    with pytest.raises(PydanticValidationError):
        LLMModelConfig(model_name="gpt-4o", max_tokens=0)


def test_llm_model_config_max_retries_out_of_range_raises():
    with pytest.raises(PydanticValidationError):
        LLMModelConfig(model_name="gpt-4o", max_retries=11)


def test_task_type_literal_values():
    assert "concept_extraction" in TaskType.__args__  # type: ignore[attr-defined]
    assert "grounded_tutoring" in TaskType.__args__  # type: ignore[attr-defined]
    assert "practice_grading" in TaskType.__args__  # type: ignore[attr-defined]


def test_citation_happy_path():
    c = Citation(chunk_id="chunk-1", page_number=3, quote="some quote")
    assert c.chunk_id == "chunk-1"
    assert c.page_number == 3
    assert c.quote == "some quote"


def test_citation_page_number_zero_raises():
    with pytest.raises(PydanticValidationError):
        Citation(chunk_id="chunk-1", page_number=0)


def test_citation_page_number_negative_raises():
    with pytest.raises(PydanticValidationError):
        Citation(chunk_id="chunk-1", page_number=-1)


def test_citation_quote_optional():
    c = Citation(chunk_id="chunk-1", page_number=1)
    assert c.quote is None


def test_grounding_requirement_defaults():
    g = GroundingRequirement()
    assert g.required is False
    assert g.required_chunk_ids == []
    assert g.require_page_citations is True


def test_grounding_requirement_custom():
    g = GroundingRequirement(
        required=True,
        required_chunk_ids=["c1", "c2"],
        require_page_citations=True,
    )
    assert g.required is True
    assert g.required_chunk_ids == ["c1", "c2"]


def test_prompt_template_happy_path():
    t = PromptTemplate(
        template_id="tpl-1",
        task_type="concept_extraction",
        system_prompt="system {x}",
        user_template="user {y}",
        input_variables=["x", "y"],
        version="1",
    )
    assert t.template_id == "tpl-1"
    assert t.task_type == "concept_extraction"
    assert t.input_variables == ["x", "y"]


def test_prompt_template_version_defaults_to_1():
    t = PromptTemplate(
        template_id="tpl-2",
        task_type="question_generation",
        system_prompt="s",
        user_template="u",
    )
    assert t.version == "1"


def test_structured_output_result_happy_path():
    r = StructuredOutputResult(
        task_type="rubric_evaluation",
        template_id="rubric_evaluation",
        raw_completion='{"score": 0.8}',
        parsed={"score": 0.8},
        model_used="gpt-4o",
    )
    assert r.task_type == "rubric_evaluation"
    assert r.raw_completion == '{"score": 0.8}'
    assert r.parsed == {"score": 0.8}
    assert r.retry_count == 0
    assert r.grounded is False
    assert r.citations == []


def test_structured_output_result_with_citations():
    r = StructuredOutputResult(
        task_type="grounded_tutoring",
        template_id="grounded_tutoring",
        raw_completion="...",
        parsed={"explanation": "x"},
        model_used="gpt-4o",
        citations=[
            Citation(chunk_id="c1", page_number=2, quote="q"),
        ],
        grounded=True,
    )
    assert r.grounded is True
    assert len(r.citations) == 1
    assert r.citations[0].chunk_id == "c1"
