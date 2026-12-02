"""Unit tests for deterministic_logic.mastery (Part 3).

Covers BKT-style updates, confidence thresholds, hysteresis, clamps, and
status transitions (happy path, invalid input, edge cases).
"""

from __future__ import annotations

import pytest

from deterministic_logic.errors import InvalidInputError
from deterministic_logic.mastery import hysteresis_blocks, update_mastery
from deterministic_logic.models import MasteryUpdateInput


def _inp(
    learner_id="l1",
    concept_id="c1",
    current_status="unknown",
    current_confidence=0.2,
    new_evidence=None,
    performance_score=0.5,
    response_time_seconds=None,
) -> MasteryUpdateInput:
    return MasteryUpdateInput(
        learner_id=learner_id,
        concept_id=concept_id,
        current_status=current_status,  # type: ignore[arg-type]
        current_confidence=current_confidence,
        new_evidence=new_evidence if new_evidence is not None else [],
        performance_score=performance_score,
        response_time_seconds=response_time_seconds,
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_update_mastery_high_performance_raises_confidence():
    result = update_mastery(
        _inp(current_status="weak", current_confidence=0.5, performance_score=1.0)
    )
    assert result.new_confidence > 0.5
    assert 0.0 <= result.new_confidence <= 1.0


def test_update_mastery_low_performance_lowers_confidence():
    result = update_mastery(
        _inp(current_status="known", current_confidence=0.9, performance_score=0.0)
    )
    assert result.new_confidence < 0.9


def test_update_mastery_new_evidence_increases_confidence():
    base = update_mastery(
        _inp(current_status="weak", current_confidence=0.5, performance_score=0.5, new_evidence=[])
    )
    with_evidence = update_mastery(
        _inp(
            current_status="weak",
            current_confidence=0.5,
            performance_score=0.5,
            new_evidence=["chunk1"],
        )
    )
    assert with_evidence.new_confidence > base.new_confidence


# ---------------------------------------------------------------------------
# Invalid input
# ---------------------------------------------------------------------------

def test_update_mastery_performance_outside_range_rejected_at_construction():
    # Invalid performance is rejected when the input model is built
    # (MasteryUpdateInput validates via __post_init__).
    with pytest.raises(InvalidInputError):
        _inp(performance_score=1.1)
    with pytest.raises(InvalidInputError):
        _inp(performance_score=-0.1)


def test_update_mastery_confidence_outside_range_rejected_at_construction():
    with pytest.raises(InvalidInputError):
        _inp(current_confidence=1.5)
    with pytest.raises(InvalidInputError):
        _inp(current_confidence=-0.1)


def test_update_mastery_receives_only_validated_inputs():
    # update_mastery itself receives already-validated inputs; a valid input
    # produces a well-formed result.
    result = update_mastery(_inp(performance_score=0.5))
    assert 0.0 <= result.new_confidence <= 1.0


# ---------------------------------------------------------------------------
# Confidence clamps
# ---------------------------------------------------------------------------

def test_update_mastery_clamps_at_one():
    result = update_mastery(
        _inp(current_status="known", current_confidence=1.0, performance_score=1.0)
    )
    assert result.new_confidence == 1.0


def test_update_mastery_clamps_at_zero():
    result = update_mastery(
        _inp(current_status="unknown", current_confidence=0.0, performance_score=0.0, new_evidence=[])
    )
    assert result.new_confidence == 0.0


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------

def test_update_mastery_transitions_unknown_to_weak_to_known():
    # unknown -> weak
    r1 = update_mastery(_inp(current_status="unknown", current_confidence=0.2, performance_score=1.0))
    assert r1.new_status == "weak"
    assert r1.changed is True

    # weak -> stays weak (below known threshold)
    r2 = update_mastery(
        _inp(current_status="weak", current_confidence=r1.new_confidence, performance_score=1.0)
    )
    assert r2.new_status == "weak"

    # weak -> known (crosses 0.8 with delta > 0.10)
    r3 = update_mastery(
        _inp(current_status="weak", current_confidence=r2.new_confidence, performance_score=1.0)
    )
    assert r3.new_status == "known"
    assert r3.changed is True


def test_update_mastery_transitions_back_down_known_to_weak_to_unknown():
    # known -> weak
    r1 = update_mastery(
        _inp(current_status="known", current_confidence=0.9, performance_score=0.0)
    )
    assert r1.new_status == "weak"
    assert r1.changed is True

    # weak -> unknown
    r2 = update_mastery(
        _inp(current_status="weak", current_confidence=r1.new_confidence, performance_score=0.0)
    )
    assert r2.new_status == "unknown"
    assert r2.changed is True


# ---------------------------------------------------------------------------
# Hysteresis
# ---------------------------------------------------------------------------

def test_hysteresis_blocks_small_delta():
    assert hysteresis_blocks(0.5, 0.55) is True   # delta 0.05 <= 0.10
    assert hysteresis_blocks(0.5, 0.5) is True     # delta 0.0
    assert hysteresis_blocks(0.8, 0.72) is True    # delta 0.08 <= 0.10


def test_hysteresis_allows_large_delta():
    assert hysteresis_blocks(0.5, 0.7) is False    # delta 0.20 > 0.10
    assert hysteresis_blocks(0.9, 0.5) is False    # delta 0.40 > 0.10


def test_hysteresis_blocks_status_flip_at_boundary():
    # current weak 0.75, performance drives confidence to exactly 0.80 (known)
    # but delta = 0.05 <= 0.10, so flip is blocked; status stays weak.
    result = update_mastery(
        _inp(current_status="weak", current_confidence=0.75, performance_score=0.875)
    )
    assert result.new_status == "weak"   # retained
    assert result.changed is False
    assert result.new_confidence == 0.8   # confidence still updated


def test_hysteresis_allows_status_flip_when_delta_exceeds_threshold():
    # current weak 0.70, performance 1.0 -> new_confidence 0.82, delta 0.12 > 0.10
    result = update_mastery(
        _inp(current_status="weak", current_confidence=0.70, performance_score=1.0)
    )
    assert result.new_status == "known"
    assert result.changed is True


def test_same_status_no_change_flag():
    result = update_mastery(
        _inp(current_status="weak", current_confidence=0.5, performance_score=0.5)
    )
    # confidence may update but status stays weak -> changed False
    assert result.new_status == "weak"
    assert result.changed is False


def test_update_mastery_result_fields():
    result = update_mastery(_inp(concept_id="c9", performance_score=0.5))
    assert result.concept_id == "c9"
    assert isinstance(result.new_confidence, float)
    assert isinstance(result.changed, bool)
    assert isinstance(result.reason, str)
    assert result.updated_at == "2026-12-02T00:00:00Z"
