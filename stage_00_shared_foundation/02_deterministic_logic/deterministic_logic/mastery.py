"""Deterministic mastery updates with confidence thresholds and hysteresis.

Pure standard library. Zero LLM calls, zero persistence. Same input always
produces the same output (uses a fixed timestamp constant for determinism).
"""

from __future__ import annotations

from typing import Optional

from .errors import MasteryError
from .models import (
    ConceptStatus,
    MasteryUpdateInput,
    MasteryUpdateResult,
)

_STATUS_RANK = {"unknown": 0, "weak": 1, "known": 2}
_KNOWN_THRESHOLD = 0.8
_WEAK_THRESHOLD = 0.4
_HYSTERESIS_THRESHOLD = 0.10
_LEARNING_RATE = 0.4
_EVIDENCE_BONUS_PER_ITEM = 0.05
_MAX_EVIDENCE_BONUS = 0.15

# Fixed timestamp so the same input always yields the same output.
_UPDATED_AT = "2026-12-02T00:00:00Z"


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _status_from_confidence(confidence: float) -> ConceptStatus:
    if confidence >= _KNOWN_THRESHOLD:
        return "known"  # type: ignore[return-value]
    if confidence >= _WEAK_THRESHOLD:
        return "weak"  # type: ignore[return-value]
    return "unknown"


def hysteresis_blocks(
    current_confidence: float,
    new_confidence: float,
    threshold: float = _HYSTERESIS_THRESHOLD,
) -> bool:
    """Return True if a status change should be blocked by hysteresis.

    A change is blocked when the confidence delta is within the threshold
    (<= threshold), preventing status flip-flopping on small updates.
    """
    return abs(new_confidence - current_confidence) <= threshold


def update_mastery(input: MasteryUpdateInput) -> MasteryUpdateResult:
    """BKT-style deterministic mastery update.

    new_confidence = clamp(0.6 * current + 0.4 * performance + evidence_bonus)
    where evidence_bonus = min(0.05 * len(new_evidence), 0.15).

    Status thresholds: known >= 0.8, weak >= 0.4, else unknown.
    Hysteresis: a status change occurs only when the confidence delta exceeds
    0.10 in the direction of the change; otherwise the current status is
    retained and ``changed`` is False.

    Raises MasteryError on invalid confidence/performance inputs.
    """
    current = float(input.current_confidence)
    performance = float(input.performance_score)

    if not (0.0 <= current <= 1.0):
        raise MasteryError(
            f"current_confidence must be between 0 and 1, got {current}"
        )
    if not (0.0 <= performance <= 1.0):
        raise MasteryError(
            f"performance_score must be between 0 and 1, got {performance}"
        )

    evidence_bonus = min(
        _EVIDENCE_BONUS_PER_ITEM * len(input.new_evidence), _MAX_EVIDENCE_BONUS
    )
    new_confidence = _clamp(
        (1.0 - _LEARNING_RATE) * current
        + _LEARNING_RATE * performance
        + evidence_bonus
    )

    candidate_status = _status_from_confidence(new_confidence)
    current_status = input.current_status

    changed = False
    new_status = candidate_status

    if candidate_status != current_status:
        if hysteresis_blocks(current, new_confidence, _HYSTERESIS_THRESHOLD):
            # Change blocked by hysteresis; retain current status.
            new_status = current_status
            changed = False
        else:
            new_status = candidate_status
            changed = True
    else:
        changed = False

    if new_status == "known":
        reason = "mastery reached known threshold"
    elif new_status == "weak":
        reason = "mastery reached weak threshold"
    else:
        reason = "mastery below weak threshold"

    return MasteryUpdateResult(
        concept_id=input.concept_id,
        new_status=new_status,
        new_confidence=new_confidence,
        changed=changed,
        reason=reason,
        updated_at=_UPDATED_AT,
    )


__all__ = ["update_mastery", "hysteresis_blocks"]
