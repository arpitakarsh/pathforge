"""Spaced-repetition interval scheduling (SM-2 style).

Pure standard library. Zero LLM calls, zero persistence. Same input always
produces the same output (uses a fixed reference date by default).
"""

from __future__ import annotations

from datetime import date, timedelta

from .errors import InvalidInputError
from .models import (
    SpacedRepetitionInput,
    SpacedRepetitionResult,
)

# Fixed reference date so due-date computations are deterministic.
_REFERENCE_DATE = date(2026, 12, 2)
_MIN_EASE_FACTOR = 1.3


def _parse_date(value) -> date:
    if value is None:
        return _REFERENCE_DATE
    return date.fromisoformat(value)


def _update_ease_factor(ease_factor: float, rating: float) -> float:
    """SM-2 ease-factor update, clamped to a minimum of 1.3."""
    new_ease = ease_factor + (0.1 - (5.0 - rating) * (0.08 + (5.0 - rating) * 0.02))
    return max(_MIN_EASE_FACTOR, new_ease)


def next_interval(input) -> SpacedRepetitionResult:  # SpacedRepetitionInput
    """Compute the next spaced-repetition interval (SM-2 style).

    - rating < 3: reset interval to 1.
    - rating >= 3: first review -> 1 day, second -> 6 days, thereafter
      round(current_interval * ease_factor).
    - ease factor updated by the standard SM-2 formula, clamped >= 1.3.
    - next_due_date = reference_date + next_interval_days.

    Raises InvalidInputError for rating outside [0, 5] or negative interval.
    """
    rating = float(input.performance_rating)
    if not (0.0 <= rating <= 5.0):
        raise InvalidInputError(
            f"performance_rating must be between 0 and 5, got {rating}"
        )
    if int(input.current_interval_days) < 0:
        raise InvalidInputError(
            f"current_interval_days must be non-negative, got {input.current_interval_days}"
        )
    ease_factor = float(input.ease_factor)
    if ease_factor < _MIN_EASE_FACTOR:
        raise InvalidInputError(
            f"ease_factor must be >= {_MIN_EASE_FACTOR}, got {ease_factor}"
        )

    current_interval = int(input.current_interval_days)

    # Update ease factor first (SM-2).
    new_ease = _update_ease_factor(ease_factor, rating)

    # Compute next interval.
    if rating < 3.0:
        next_interval_days = 1
    elif current_interval == 0:
        next_interval_days = 1
    elif current_interval == 1:
        next_interval_days = 6
    else:
        next_interval_days = max(1, round(current_interval * new_ease))

    reference_date = _parse_date(input.reference_date)
    next_due_date = reference_date + timedelta(days=next_interval_days)

    return SpacedRepetitionResult(
        concept_id=input.concept_id,
        next_interval_days=next_interval_days,
        next_due_date=next_due_date.isoformat(),
        new_ease_factor=round(new_ease, 4),
    )


__all__ = ["next_interval"]
