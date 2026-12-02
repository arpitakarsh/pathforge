"""Priority scoring, time-budget scheduling, and feasibility.

Pure standard library + NetworkX (via topological_sort from graph). Zero LLM
calls, zero persistence. Same input always produces the same output (uses a
fixed reference date for deadline computations).
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from .errors import InfeasibleScheduleError, InvalidInputError
from .graph import topological_sort
from .models import (
    ConceptNode,
    DayPlan,
    PrerequisiteEdge,
    ScheduleInput,
    ScheduleResult,
)

# Fixed reference date so deadline computations are deterministic.
_REFERENCE_DATE = date(2026, 12, 2)

# Priority weights.
_MASTERY_WEIGHT = 0.4
_DIFFICULTY_WEIGHT = 0.4
_DEADLINE_WEIGHT = 0.2

# Days lookahead for deadline proximity scoring.
_DEADLINE_LOOKAHEAD_DAYS = 14.0


def _parse_date(value: Optional[str]) -> Optional[date]:
    if value is None:
        return None
    return date.fromisoformat(value)


def _days_until(deadline: Optional[str]) -> Optional[int]:
    """Days from the fixed reference date to the deadline (None if no deadline)."""
    d = _parse_date(deadline)
    if d is None:
        return None
    return (d - _REFERENCE_DATE).days


def _deadline_proximity(deadline: Optional[str]) -> float:
    """Deadline proximity in [0, 1]: closer deadline (or overdue) -> higher."""
    if deadline is None:
        return 0.0
    days = _days_until(deadline)
    if days is None or days <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - days / _DEADLINE_LOOKAHEAD_DAYS))


def _tier(score: float) -> str:
    if score >= 0.7:
        return "critical"
    if score >= 0.5:
        return "high"
    if score >= 0.3:
        return "medium"
    return "low"


def compute_priority(input) -> object:  # PriorityInput
    """Score concept priority and assign a tier.

    score = 0.4 * (1 - mastery_confidence) + 0.4 * difficulty
            + 0.2 * deadline_proximity
    """
    mastery_component = 1.0 - float(input.mastery_confidence)
    difficulty_component = float(input.difficulty)
    deadline_component = _deadline_proximity(input.deadline)

    score = (
        _MASTERY_WEIGHT * mastery_component
        + _DIFFICULTY_WEIGHT * difficulty_component
        + _DEADLINE_WEIGHT * deadline_component
    )
    score = max(0.0, min(1.0, score))

    from .models import PriorityResult

    return PriorityResult(
        concept_id=input.concept_id,
        priority_score=round(score, 4),
        tier=_tier(score),
    )


def feasibility_check(
    concepts, edges, profiles, available_minutes_per_day, deadline,
    estimated_minutes_per_concept,
) -> dict:
    """Return a feasibility dict.

    {feasible, total_estimated_minutes, available_minutes, days_available, reason?}

    Infeasible when any concept lacks an estimate, any single estimate exceeds
    the daily budget, or (with a deadline) total estimated minutes exceed the
    available budget over the days until the deadline.
    """
    if int(available_minutes_per_day) < 1:
        raise InvalidInputError(
            f"available_minutes_per_day must be >= 1, got {available_minutes_per_day}"
        )
    concept_ids = [c.concept_id for c in concepts]
    total_estimated = 0
    missing = []
    too_big = []

    for cid in concept_ids:
        est = estimated_minutes_per_concept.get(cid)
        if est is None:
            missing.append(cid)
        else:
            total_estimated += int(est)
            if int(est) > int(available_minutes_per_day):
                too_big.append(cid)

    days_available: Optional[int] = _days_until(deadline)
    if days_available is None:
        # No deadline: unlimited days; only per-concept daily fit matters.
        available_minutes = None
        feasible = len(missing) == 0 and len(too_big) == 0
        reason = None
        if missing:
            reason = f"Missing estimate for concepts: {missing}"
        elif too_big:
            reason = f"Concept estimate exceeds daily budget: {too_big}"
    else:
        if days_available < 1:
            days_available = 1
        available_minutes = int(available_minutes_per_day) * int(days_available)
        feasible = (
            len(missing) == 0
            and len(too_big) == 0
            and total_estimated <= available_minutes
        )
        reason = None
        if missing:
            reason = f"Missing estimate for concepts: {missing}"
        elif too_big:
            reason = f"Concept estimate exceeds daily budget: {too_big}"
        elif total_estimated > available_minutes:
            reason = (
                f"Total estimated minutes ({total_estimated}) exceed available "
                f"budget ({available_minutes}) over {days_available} day(s)"
            )

    return {
        "feasible": feasible,
        "total_estimated_minutes": total_estimated,
        "available_minutes": available_minutes,
        "days_available": days_available,
        "reason": reason,
    }


def schedule_concepts(input) -> ScheduleResult:  # ScheduleInput
    """Pack concepts into day-by-day plans within the daily time budget.

    Concepts are topologically ordered (prerequisites first). Each day is
    packed greedily with largest-first fit among eligible concepts (all
    prerequisites already scheduled). If a deadline is set, scheduling stops
    at the deadline day and the remainder goes to ``unscheduled`` with
    ``feasible=False``.
    """
    concepts = input.concepts
    edges = input.edges
    daily_budget = int(input.available_minutes_per_day)
    if daily_budget < 1:
        raise InvalidInputError(
            f"available_minutes_per_day must be >= 1, got {daily_budget}"
        )
    estimates = dict(input.estimated_minutes_per_concept)
    deadline = input.deadline

    concepts_by_id = {c.concept_id: c for c in concepts}
    # Prerequisite map: concept_id -> set of prerequisite concept ids.
    prereqs = {cid: set() for cid in concepts_by_id}
    for e in edges:
        prereqs[e.to_concept_id].add(e.from_concept_id)

    # Topological order (raises CycleDetectedError if cyclic).
    topo_order = topological_sort(concepts, edges)

    scheduled: set[str] = set()
    day_plans: list[DayPlan] = []
    day = 1

    # Determine the last day allowed by the deadline.
    last_day: Optional[int] = None
    if deadline is not None:
        days_available = _days_until(deadline)
        if days_available is None or days_available < 1:
            days_available = 1
        last_day = days_available

    while True:
        if last_day is not None and day > last_day:
            break

        # Eligible: unscheduled concepts whose prerequisites are all scheduled.
        eligible = [
            cid
            for cid in topo_order
            if cid not in scheduled and prereqs[cid] <= scheduled
        ]
        if not eligible:
            break

        # Largest-first fit among eligible concepts.
        eligible.sort(key=lambda cid: estimates.get(cid, -1), reverse=True)

        day_concepts: list[str] = []
        budget = daily_budget
        for cid in eligible:
            est = estimates.get(cid)
            if est is None:
                continue  # cannot schedule without an estimate
            est = int(est)
            if est <= budget:
                day_concepts.append(cid)
                scheduled.add(cid)
                budget -= est

        if not day_concepts:
            # No eligible concept fits today's budget; stop to avoid infinite loop.
            break

        estimated_minutes = sum(int(estimates[cid]) for cid in day_concepts)
        day_plans.append(
            DayPlan(
                day=day,
                concept_ids=list(day_concepts),
                estimated_minutes=estimated_minutes,
            )
        )
        day += 1

    all_ids = set(concepts_by_id)
    unscheduled = sorted(all_ids - scheduled)
    feasible = len(unscheduled) == 0

    reason: Optional[str] = None
    if not feasible:
        reason = f"Unscheduled concepts: {unscheduled}"

    return ScheduleResult(
        feasible=feasible,
        day_plans=day_plans,
        unscheduled=unscheduled,
        reason=reason,
    )


__all__ = ["compute_priority", "feasibility_check", "schedule_concepts"]
