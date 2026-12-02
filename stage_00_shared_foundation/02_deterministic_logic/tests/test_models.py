"""Unit tests for deterministic_logic.models (Part 1).

Covers happy path, invalid input, and edge cases for all data models.
"""

from __future__ import annotations

import pytest

from deterministic_logic.errors import InvalidInputError
from deterministic_logic.models import (
    ConceptNode,
    KnowledgeProfile,
    MasteryUpdateInput,
    MasteryUpdateResult,
    PrerequisiteEdge,
    PriorityInput,
    PriorityResult,
    ScheduleInput,
    ScheduleResult,
    SpacedRepetitionInput,
    SpacedRepetitionResult,
    model_from_dict,
    model_to_dict,
)


# ---------------------------------------------------------------------------
# ConceptNode
# ---------------------------------------------------------------------------

def test_concept_node_happy_path():
    c = ConceptNode(
        concept_id="c1",
        source_id="s1",
        name="Photosynthesis",
        definition="Conversion of light energy to chemical energy.",
        difficulty=0.4,
        status="weak",
    )
    assert c.concept_id == "c1"
    assert c.difficulty == 0.4
    assert c.status == "weak"


def test_concept_node_confidence_boundary_zero_and_one():
    # difficulty exactly 0 and exactly 1 must be accepted
    ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=0.0, status="unknown")
    ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=1.0, status="known")


def test_concept_node_difficulty_outside_range_rejected():
    with pytest.raises(InvalidInputError):
        ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=-0.1, status="unknown")
    with pytest.raises(InvalidInputError):
        ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=1.1, status="known")


def test_concept_node_missing_required_field_raises():
    with pytest.raises(TypeError):
        ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=0.5)  # missing status


def test_concept_node_invalid_status_rejected():
    with pytest.raises(InvalidInputError):
        ConceptNode(concept_id="c1", source_id="s1", name="n", definition="d", difficulty=0.5, status="mastered")


def test_concept_node_empty_string_fields_rejected():
    with pytest.raises(InvalidInputError):
        ConceptNode(concept_id="", source_id="s1", name="n", definition="d", difficulty=0.5, status="unknown")


# ---------------------------------------------------------------------------
# PrerequisiteEdge
# ---------------------------------------------------------------------------

def test_prerequisite_edge_happy_path():
    e = PrerequisiteEdge(edge_id="e1", from_concept_id="c1", to_concept_id="c2", confidence=0.7)
    assert e.confidence == 0.7
    assert e.from_concept_id == "c1"
    assert e.to_concept_id == "c2"


def test_prerequisite_edge_confidence_boundary_zero_and_one():
    PrerequisiteEdge(edge_id="e1", from_concept_id="c1", to_concept_id="c2", confidence=0.0)
    PrerequisiteEdge(edge_id="e2", from_concept_id="c1", to_concept_id="c2", confidence=1.0)


def test_prerequisite_edge_confidence_outside_range_rejected():
    with pytest.raises(InvalidInputError):
        PrerequisiteEdge(edge_id="e1", from_concept_id="c1", to_concept_id="c2", confidence=-0.1)
    with pytest.raises(InvalidInputError):
        PrerequisiteEdge(edge_id="e1", from_concept_id="c1", to_concept_id="c2", confidence=1.1)


def test_prerequisite_edge_missing_required_field_raises():
    with pytest.raises(TypeError):
        PrerequisiteEdge(edge_id="e1", from_concept_id="c1", to_concept_id="c2")  # missing confidence


# ---------------------------------------------------------------------------
# KnowledgeProfile
# ---------------------------------------------------------------------------

def test_knowledge_profile_happy_path():
    p = KnowledgeProfile(
        learner_id="l1",
        concept_id="c1",
        status="known",
        confidence=0.9,
        evidence=["chunk1", "chunk2"],
        misconceptions=["misconception A"],
        updated_at="2026-12-02T10:00:00Z",
    )
    assert p.confidence == 0.9
    assert p.evidence == ["chunk1", "chunk2"]


def test_knowledge_profile_empty_evidence_and_misconceptions_ok():
    p = KnowledgeProfile(learner_id="l1", concept_id="c1", status="unknown", confidence=0.0)
    assert p.evidence == []
    assert p.misconceptions == []


def test_knowledge_profile_confidence_outside_range_rejected():
    with pytest.raises(InvalidInputError):
        KnowledgeProfile(learner_id="l1", concept_id="c1", status="unknown", confidence=1.5)


# ---------------------------------------------------------------------------
# MasteryUpdateInput
# ---------------------------------------------------------------------------

def test_mastery_update_input_happy_path():
    inp = MasteryUpdateInput(
        learner_id="l1",
        concept_id="c1",
        current_status="weak",
        current_confidence=0.5,
        new_evidence=["chunk3"],
        performance_score=0.8,
        response_time_seconds=12.5,
    )
    assert inp.performance_score == 0.8
    assert inp.response_time_seconds == 12.5


def test_mastery_update_input_performance_boundary_zero_and_one():
    MasteryUpdateInput(
        learner_id="l1", concept_id="c1", current_status="unknown",
        current_confidence=0.0, performance_score=0.0,
    )
    MasteryUpdateInput(
        learner_id="l1", concept_id="c1", current_status="known",
        current_confidence=1.0, performance_score=1.0,
    )


def test_mastery_update_input_performance_outside_range_rejected():
    with pytest.raises(InvalidInputError):
        MasteryUpdateInput(
            learner_id="l1", concept_id="c1", current_status="unknown",
            current_confidence=0.5, performance_score=-0.1,
        )
    with pytest.raises(InvalidInputError):
        MasteryUpdateInput(
            learner_id="l1", concept_id="c1", current_status="unknown",
            current_confidence=0.5, performance_score=1.1,
        )


def test_mastery_update_input_negative_response_time_rejected():
    with pytest.raises(InvalidInputError):
        MasteryUpdateInput(
            learner_id="l1", concept_id="c1", current_status="unknown",
            current_confidence=0.5, response_time_seconds=-5.0,
        )


# ---------------------------------------------------------------------------
# Result / input models (output holders, light validation)
# ---------------------------------------------------------------------------

def test_mastery_update_result_construction():
    r = MasteryUpdateResult(
        concept_id="c1", new_status="known", new_confidence=0.85,
        changed=True, reason="high performance", updated_at="2026-12-02T10:00:00Z",
    )
    assert r.new_confidence == 0.85
    assert r.changed is True


def test_priority_result_tiers():
    for tier in ("critical", "high", "medium", "low"):
        r = PriorityResult(concept_id="c1", priority_score=0.5, tier=tier)
        assert r.tier == tier


def test_schedule_result_defaults():
    r = ScheduleResult(feasible=True, day_plans=[])
    assert r.feasible is True
    assert r.day_plans == []
    assert r.unscheduled == []
    assert r.reason is None


def test_spaced_repetition_result_construction():
    r = SpacedRepetitionResult(
        concept_id="c1", next_interval_days=4, next_due_date="2026-12-06",
        new_ease_factor=2.5,
    )
    assert r.next_interval_days == 4


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def test_model_to_dict_and_from_dict_roundtrip():
    original = ConceptNode(
        concept_id="c1", source_id="s1", name="n", definition="d",
        difficulty=0.3, status="weak",
    )
    d = model_to_dict(original)
    assert d["concept_id"] == "c1"
    assert d["difficulty"] == 0.3
    restored = model_from_dict(ConceptNode, d)
    assert restored == original


def test_model_from_dict_rejects_unknown_field():
    with pytest.raises(TypeError):
        model_from_dict(
            ConceptNode,
            {"concept_id": "c1", "source_id": "s1", "name": "n",
             "definition": "d", "difficulty": 0.5, "status": "unknown",
             "not_a_field": 123},
        )
