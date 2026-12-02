"""Unit tests for deterministic_logic.spaced_repetition (Part 5).

Covers SM-2 interval updates, ease-factor clamping, due-date computation,
happy path, invalid input, and edge cases.
"""

from __future__ import annotations

import pytest

from deterministic_logic.errors import InvalidInputError
from deterministic_logic.models import SpacedRepetitionInput
from deterministic_logic.spaced_repetition import next_interval


def _inp(
    concept_id="c1",
    current_interval_days=0,
    ease_factor=2.5,
    performance_rating=4.0,
    reference_date=None,
):
    return SpacedRepetitionInput(
        concept_id=concept_id,
        current_interval_days=current_interval_days,
        ease_factor=ease_factor,
        performance_rating=performance_rating,  # type: ignore[arg-type]
        reference_date=reference_date,
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_next_interval_happy_path():
    result = next_interval(
        _inp(current_interval_days=0, ease_factor=2.5, performance_rating=4.0)
    )
    assert result.next_interval_days == 1
    assert result.new_ease_factor >= 1.3


def test_next_interval_rating_below_three_resets_to_one():
    # First review with a low rating resets interval to 1.
    result = next_interval(
        _inp(current_interval_days=10, ease_factor=2.5, performance_rating=2.0)
    )
    assert result.next_interval_days == 1


def test_next_interval_first_review_is_one_day():
    result = next_interval(
        _inp(current_interval_days=0, ease_factor=2.5, performance_rating=4.0)
    )
    assert result.next_interval_days == 1


def test_next_interval_second_review_is_six_days():
    result = next_interval(
        _inp(current_interval_days=1, ease_factor=2.5, performance_rating=4.0)
    )
    assert result.next_interval_days == 6


def test_next_interval_repeated_high_ratings_compound_growth():
    # interval 1 -> 6 -> round(6 * 2.5) = 15
    r1 = next_interval(_inp(current_interval_days=0, ease_factor=2.5, performance_rating=4.0))
    assert r1.next_interval_days == 1
    r2 = next_interval(_inp(current_interval_days=1, ease_factor=2.5, performance_rating=4.0))
    assert r2.next_interval_days == 6
    r3 = next_interval(_inp(current_interval_days=6, ease_factor=2.5, performance_rating=4.0))
    assert r3.next_interval_days == round(6 * 2.5)


# ---------------------------------------------------------------------------
# Invalid input
# ---------------------------------------------------------------------------

def test_next_interval_rating_outside_range_rejected():
    with pytest.raises(InvalidInputError):
        next_interval(_inp(performance_rating=5.1))
    with pytest.raises(InvalidInputError):
        next_interval(_inp(performance_rating=-0.1))


def test_next_interval_negative_interval_rejected():
    with pytest.raises(InvalidInputError):
        next_interval(_inp(current_interval_days=-1))


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

def test_next_interval_ease_factor_clamps_at_minimum():
    # Very low rating repeatedly drives ease down; clamped at 1.3.
    result = next_interval(
        _inp(current_interval_days=6, ease_factor=1.3, performance_rating=0.0)
    )
    assert result.new_ease_factor == 1.3


def test_next_interval_due_date_from_fixed_reference_date():
    # reference_date defaults to 2026-12-02; interval 6 -> due 2026-12-08.
    result = next_interval(
        _inp(current_interval_days=1, ease_factor=2.5, performance_rating=4.0)
    )
    assert result.next_due_date == "2026-12-08"


def test_next_interval_due_date_from_custom_reference_date():
    result = next_interval(
        _inp(
            current_interval_days=3,
            ease_factor=2.5,
            performance_rating=4.0,
            reference_date="2026-01-10",
        )
    )
    assert result.next_due_date == "2026-01-18"


def test_next_interval_interval_never_below_one():
    result = next_interval(
        _inp(current_interval_days=0, ease_factor=1.3, performance_rating=4.0)
    )
    assert result.next_interval_days >= 1


def test_next_interval_result_fields():
    result = next_interval(_inp(concept_id="c9"))
    assert result.concept_id == "c9"
    assert isinstance(result.next_interval_days, int)
    assert isinstance(result.next_due_date, str)
    assert isinstance(result.new_ease_factor, float)
