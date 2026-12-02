"""Tests for guardrails.py. No LLM, no network."""

import pytest

from llm_task_layer.errors import GroundingError
from llm_task_layer.guardrails import validate_grounding
from llm_task_layer.models import GroundingRequirement


AVAILABLE_CHUNKS = {
    "chunk-1": {"text": "alpha", "page_number": 1},
    "chunk-2": {"text": "beta", "page_number": 2},
    "chunk-3": {"text": "gamma", "page_number": 3},
}


def _requirement(**kwargs):
    return GroundingRequirement(**kwargs)


def test_grounding_happy_path_all_cited_and_valid():
    parsed = {
        "explanation": "x",
        "citations": [
            {"chunk_id": "chunk-1", "page_number": 1, "quote": "q1"},
            {"chunk_id": "chunk-2", "page_number": 2, "quote": "q2"},
        ],
    }
    req = _requirement(
        required=True,
        required_chunk_ids=["chunk-1", "chunk-2"],
        require_page_citations=True,
    )
    assert validate_grounding(parsed, req, AVAILABLE_CHUNKS) is True


def test_grounding_required_but_missing_citation_raises():
    parsed = {
        "explanation": "x",
        "citations": [{"chunk_id": "chunk-1", "page_number": 1}],
    }
    req = _requirement(
        required=True,
        required_chunk_ids=["chunk-1", "chunk-9"],
        require_page_citations=True,
    )
    with pytest.raises(GroundingError) as exc:
        validate_grounding(parsed, req, AVAILABLE_CHUNKS)
    assert "chunk-9" in str(exc.value)


def test_grounding_require_page_citations_missing_page_raises():
    parsed = {
        "explanation": "x",
        "citations": [{"chunk_id": "chunk-1"}],  # no page_number
    }
    req = _requirement(
        required=True,
        required_chunk_ids=["chunk-1"],
        require_page_citations=True,
    )
    with pytest.raises(GroundingError) as exc:
        validate_grounding(parsed, req, AVAILABLE_CHUNKS)
    assert "page" in str(exc.value).lower()


def test_grounding_page_number_zero_or_negative_raises():
    for page in (0, -1):
        parsed = {
            "explanation": "x",
            "citations": [{"chunk_id": "chunk-1", "page_number": page}],
        }
        req = _requirement(
            required=True,
            required_chunk_ids=["chunk-1"],
            require_page_citations=True,
        )
        with pytest.raises(GroundingError):
            validate_grounding(parsed, req, AVAILABLE_CHUNKS)


def test_grounding_cited_chunk_not_in_available_raises():
    parsed = {
        "explanation": "x",
        "citations": [{"chunk_id": "unknown-chunk", "page_number": 1}],
    }
    req = _requirement(
        required=True,
        required_chunk_ids=["unknown-chunk"],
        require_page_citations=True,
    )
    with pytest.raises(GroundingError) as exc:
        validate_grounding(parsed, req, AVAILABLE_CHUNKS)
    assert "available_chunks" in str(exc.value).lower()


def test_grounding_required_false_returns_true_no_enforcement():
    parsed = {"explanation": "x"}  # no citations at all
    req = _requirement(
        required=False,
        required_chunk_ids=["chunk-1"],
        require_page_citations=True,
    )
    assert validate_grounding(parsed, req, AVAILABLE_CHUNKS) is True


def test_grounding_required_true_empty_required_chunk_ids_passes():
    parsed = {"explanation": "x", "citations": []}
    req = _requirement(
        required=True,
        required_chunk_ids=[],
        require_page_citations=True,
    )
    assert validate_grounding(parsed, req, AVAILABLE_CHUNKS) is True


def test_grounding_extra_citations_ok_if_valid():
    parsed = {
        "explanation": "x",
        "citations": [
            {"chunk_id": "chunk-1", "page_number": 1},
            {"chunk_id": "chunk-2", "page_number": 2},
            {"chunk_id": "chunk-3", "page_number": 3},
        ],
    }
    req = _requirement(
        required=True,
        required_chunk_ids=["chunk-1"],
        require_page_citations=True,
    )
    assert validate_grounding(parsed, req, AVAILABLE_CHUNKS) is True


def test_grounding_non_dict_citations_ignored():
    parsed = {"explanation": "x", "citations": ["not-a-dict", 42, None]}
    req = _requirement(
        required=True,
        required_chunk_ids=["chunk-1"],
        require_page_citations=True,
    )
    # chunk-1 not cited -> missing required -> GroundingError
    with pytest.raises(GroundingError):
        validate_grounding(parsed, req, AVAILABLE_CHUNKS)
