"""Tests for tasks.py. Zero real LLM calls; uses FakeLLM."""

from unittest.mock import patch

import pytest
from pydantic import BaseModel

from llm_task_layer.errors import LLMTaskError
from llm_task_layer.llm_factory import FakeLLM
from llm_task_layer.models import GroundingRequirement
from llm_task_layer.tasks import (
    ConceptOutput,
    ConceptsOutput,
    GradingOutput,
    QuestionsOutput,
    RubricOutput,
    TutoringOutput,
    evaluate_rubric,
    extract_concepts,
    generate_questions,
    grade_practice,
    grounded_tutoring,
)
from llm_task_layer.settings import load_settings


def _settings(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    return load_settings()


class DummySchema(BaseModel):
    value: str


def test_extract_concepts_calls_runner_with_correct_template(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(['{"concepts": [{"name": "X", "definition": "D", "difficulty": 0.5}]}'])
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {
            "concepts": [{"name": "X", "definition": "D", "difficulty": 0.5}]
        }
        mock_run.return_value.grounded = False
        result = extract_concepts("some chunks", settings, llm=llm)
        mock_run.assert_called_once()
        kwargs = mock_run.call_args.kwargs
        assert kwargs["task_type"] == "concept_extraction"
        assert kwargs["template_id"] == "concept_extraction"
        assert kwargs["variables"] == {"chunks": "some chunks"}
        assert kwargs["output_schema"] == ConceptsOutput
        assert kwargs["settings"] is settings
        assert kwargs["llm"] is llm
        assert result == {"concepts": [{"name": "X", "definition": "D", "difficulty": 0.5}]}


def test_generate_questions_calls_runner_with_correct_template(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(['{"questions": []}'])
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {"questions": []}
        mock_run.return_value.grounded = False
        result = generate_questions("concepts text", settings, llm=llm)
        kwargs = mock_run.call_args.kwargs
        assert kwargs["task_type"] == "question_generation"
        assert kwargs["template_id"] == "question_generation"
        assert kwargs["variables"] == {"concepts": "concepts text"}
        assert kwargs["output_schema"] == QuestionsOutput
        assert result == {"questions": []}


def test_evaluate_rubric_calls_runner_with_correct_template(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(['{"score": 0.8, "feedback": "good", "misconceptions": []}'])
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {
            "score": 0.8,
            "feedback": "good",
            "misconceptions": [],
        }
        mock_run.return_value.grounded = False
        result = evaluate_rubric("q", "a", "r", settings, llm=llm)
        kwargs = mock_run.call_args.kwargs
        assert kwargs["task_type"] == "rubric_evaluation"
        assert kwargs["template_id"] == "rubric_evaluation"
        assert kwargs["variables"] == {"question": "q", "answer": "a", "rubric": "r"}
        assert kwargs["output_schema"] == RubricOutput
        assert kwargs["grounding"] is None
        assert result["score"] == 0.8


def test_grounded_tutoring_sets_grounding_required_true(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(
        ['{"explanation": "x", "citations": [{"chunk_id": "c1", "page_number": 1}]}']
    )
    available = {"c1": {"text": "t", "page_number": 1}}
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {
            "explanation": "x",
            "citations": [{"chunk_id": "c1", "page_number": 1}],
        }
        mock_run.return_value.grounded = True
        result = grounded_tutoring(
            "q", "chunks", settings, llm=llm, available_chunks=available
        )
        kwargs = mock_run.call_args.kwargs
        assert kwargs["task_type"] == "grounded_tutoring"
        assert kwargs["template_id"] == "grounded_tutoring"
        assert kwargs["variables"] == {"question": "q", "chunks": "chunks"}
        assert kwargs["output_schema"] == TutoringOutput
        assert kwargs["grounding"] is not None
        assert kwargs["grounding"].required is True
        assert kwargs["grounding"].require_page_citations is True
        assert kwargs["available_chunks"] is available
        assert result["explanation"] == "x"


def test_grade_practice_calls_runner_with_correct_template(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM('{"score": 0.9, "feedback": "ok", "correct": true}')
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {"score": 0.9, "feedback": "ok", "correct": True}
        mock_run.return_value.grounded = False
        result = grade_practice("q", "a", "r", settings, llm=llm)
        kwargs = mock_run.call_args.kwargs
        assert kwargs["task_type"] == "practice_grading"
        assert kwargs["template_id"] == "practice_grading"
        assert kwargs["output_schema"] == GradingOutput
        assert kwargs["grounding"] is None
        assert result["correct"] is True


def test_grounded_tutoring_ungrounded_raises(monkeypatch):
    settings = _settings(monkeypatch)
    llm = FakeLLM(["ungrounded"])
    with patch(
        "llm_task_layer.tasks.run_structured_task"
    ) as mock_run:
        mock_run.return_value.parsed = {"explanation": "x"}
        mock_run.return_value.grounded = False
        with pytest.raises(LLMTaskError):
            grounded_tutoring("q", "chunks", settings, llm=llm)


def test_adapter_uses_fake_llm_no_keys(monkeypatch):
    """End-to-end: adapter works with FakeLLM, no API keys, no network."""
    settings = _settings(monkeypatch)
    llm = FakeLLM(['{"concepts": [{"name": "X", "definition": "D", "difficulty": 0.5}]}'])
    result = extract_concepts("chunks", settings, llm=llm)
    assert result == {"concepts": [{"name": "X", "definition": "D", "difficulty": 0.5}]}
    assert len(llm.calls) == 1
