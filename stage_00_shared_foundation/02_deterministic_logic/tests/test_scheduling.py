"""Unit tests for deterministic_logic.scheduling (Part 4).

Covers priority scoring, feasibility check, and day-by-day scheduling.
"""

from __future__ import annotations

import pytest

from deterministic_logic.errors import CycleDetectedError, InfeasibleScheduleError, InvalidInputError
from deterministic_logic.models import (
    ConceptNode,
    DayPlan,
    KnowledgeProfile,
    PriorityInput,
    PrerequisiteEdge,
    ScheduleInput,
)
from deterministic_logic.scheduling import (
    compute_priority,
    feasibility_check,
    schedule_concepts,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _concept(cid, difficulty=0.5, status="unknown"):
    return ConceptNode(
        concept_id=cid,
        source_id="s1",
        name=f"Concept {cid}",
        definition="A concept.",
        difficulty=difficulty,
        status=status,  # type: ignore[arg-type]
    )


def _edge(eid, frm, to, confidence=0.7):
    return PrerequisiteEdge(edge_id=eid, from_concept_id=frm, to_concept_id=to, confidence=confidence)


def _profile(learner_id="l1", concept_id="c1", status="unknown", confidence=0.0):
    return KnowledgeProfile(
        learner_id=learner_id,
        concept_id=concept_id,
        status=status,  # type: ignore[arg-type]
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# compute_priority
# ---------------------------------------------------------------------------

def test_compute_priority_happy_path():
    inp = PriorityInput(
        concept_id="c1",
        difficulty=0.5,
        mastery_confidence=0.2,
        status="weak",
        deadline="2026-12-05",
    )
    result = compute_priority(inp)
    assert 0.0 <= result.priority_score <= 1.0
    assert result.tier in ("critical", "high", "medium", "low")


def test_compute_priority_lower_mastery_higher_priority():
    a = compute_priority(
        PriorityInput(concept_id="a", difficulty=0.2, mastery_confidence=0.1, status="unknown")
    )
    b = compute_priority(
        PriorityInput(concept_id="b", difficulty=0.2, mastery_confidence=0.9, status="known")
    )
    assert a.priority_score > b.priority_score


def test_compute_priority_higher_difficulty_higher_priority():
    a = compute_priority(
        PriorityInput(concept_id="a", difficulty=0.9, mastery_confidence=0.0, status="unknown")
    )
    b = compute_priority(
        PriorityInput(concept_id="b", difficulty=0.1, mastery_confidence=0.0, status="unknown")
    )
    assert a.priority_score > b.priority_score


def test_compute_priority_closer_deadline_higher_priority():
    a = compute_priority(
        PriorityInput(
            concept_id="a", difficulty=0.2, mastery_confidence=0.0, status="unknown",
            deadline="2026-12-03",
        )
    )
    b = compute_priority(
        PriorityInput(
            concept_id="b", difficulty=0.2, mastery_confidence=0.0, status="unknown",
            deadline="2026-12-20",
        )
    )
    assert a.priority_score > b.priority_score


def test_compute_priority_no_deadline():
    result = compute_priority(
        PriorityInput(concept_id="c1", difficulty=0.5, mastery_confidence=0.0, status="unknown")
    )
    assert 0.0 <= result.priority_score <= 1.0


def test_compute_priority_tiers():
    # near-max score -> critical
    r = compute_priority(
        PriorityInput(concept_id="c", difficulty=1.0, mastery_confidence=0.0, status="unknown", deadline="2026-12-02")
    )
    assert r.tier == "critical"
    # min score -> low
    r = compute_priority(
        PriorityInput(concept_id="c", difficulty=0.0, mastery_confidence=1.0, status="known")
    )
    assert r.tier == "low"


# ---------------------------------------------------------------------------
# feasibility_check
# ---------------------------------------------------------------------------

def test_feasibility_check_feasible():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B")]
    result = feasibility_check(
        concepts, edges, {},
        available_minutes_per_day=120,
        deadline="2026-12-10",
        estimated_minutes_per_concept={"A": 30, "B": 30},
    )
    assert result["feasible"] is True
    assert result["total_estimated_minutes"] == 60
    assert result["reason"] is None


def test_feasibility_check_infeasible_total_exceeds_budget():
    concepts = [_concept("A"), _concept("B")]
    result = feasibility_check(
        concepts, [], {},
        available_minutes_per_day=10,
        deadline="2026-12-03",
        estimated_minutes_per_concept={"A": 100, "B": 100},
    )
    assert result["feasible"] is False
    assert result["reason"] is not None


def test_feasibility_check_missing_estimate():
    concepts = [_concept("A"), _concept("B")]
    result = feasibility_check(
        concepts, [], {},
        available_minutes_per_day=120,
        deadline="2026-12-10",
        estimated_minutes_per_concept={"A": 30},  # B missing
    )
    assert result["feasible"] is False
    assert "B" in result["reason"]


def test_feasibility_check_estimate_exceeds_daily_budget():
    concepts = [_concept("A")]
    result = feasibility_check(
        concepts, [], {},
        available_minutes_per_day=30,
        deadline="2026-12-10",
        estimated_minutes_per_concept={"A": 100},
    )
    assert result["feasible"] is False
    assert result["reason"] is not None


def test_feasibility_check_no_deadline_unlimited_days():
    concepts = [_concept("A"), _concept("B")]
    result = feasibility_check(
        concepts, [], {},
        available_minutes_per_day=30,
        deadline=None,
        estimated_minutes_per_concept={"A": 100, "B": 100},
    )
    # no deadline: each concept fits on its own day? 100 > 30 -> infeasible
    assert result["feasible"] is False
    assert result["available_minutes"] is None


def test_feasibility_check_no_deadline_each_fits_daily():
    concepts = [_concept("A"), _concept("B")]
    result = feasibility_check(
        concepts, [], {},
        available_minutes_per_day=120,
        deadline=None,
        estimated_minutes_per_concept={"A": 30, "B": 30},
    )
    assert result["feasible"] is True


# ---------------------------------------------------------------------------
# schedule_concepts
# ---------------------------------------------------------------------------

def test_schedule_concepts_happy_path():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "C")]
    inp = ScheduleInput(
        concepts=concepts,
        edges=edges,
        available_minutes_per_day=100,
        estimated_minutes_per_concept={"A": 30, "B": 40, "C": 30},
    )
    result = schedule_concepts(inp)
    assert result.feasible is True
    assert result.unscheduled == []
    # topological order respected: A before B before C across days
    all_ordered = [cid for plan in result.day_plans for cid in plan.concept_ids]
    assert all_ordered.index("A") < all_ordered.index("B") < all_ordered.index("C")
    # each day within budget
    for plan in result.day_plans:
        assert plan.estimated_minutes <= 100


def test_schedule_concepts_empty():
    inp = ScheduleInput(concepts=[], edges=[], available_minutes_per_day=100)
    result = schedule_concepts(inp)
    assert result.feasible is True
    assert result.day_plans == []
    assert result.unscheduled == []


def test_schedule_concepts_respects_daily_budget():
    concepts = [_concept("A"), _concept("B"), _concept("C"), _concept("D")]
    edges = []  # no prereqs
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=50,
        estimated_minutes_per_concept={"A": 30, "B": 30, "C": 30, "D": 30},
    )
    result = schedule_concepts(inp)
    for plan in result.day_plans:
        assert plan.estimated_minutes <= 50


def test_schedule_concepts_infeasible_unscheduled():
    # concept estimate exceeds daily budget -> can never be scheduled
    concepts = [_concept("A")]
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=30,
        estimated_minutes_per_concept={"A": 100},
    )
    result = schedule_concepts(inp)
    assert result.feasible is False
    assert "A" in result.unscheduled


def test_schedule_concepts_deadline_truncates():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = []
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=100,
        deadline="2026-12-03",  # reference 2026-12-02 -> 1 day available
        estimated_minutes_per_concept={"A": 30, "B": 30, "C": 30},
    )
    result = schedule_concepts(inp)
    # only 1 day available, only one concept fits per day with budget 100 -> actually all 3 fit in one day (30+30+30=90<=100)
    # so all scheduled in 1 day, feasible True
    assert result.feasible is True
    assert len(result.day_plans) == 1


def test_schedule_concepts_cyclic_raises():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "A")]
    inp = ScheduleInput(
        concepts=concepts,
        edges=edges,
        available_minutes_per_day=100,
        estimated_minutes_per_concept={"A": 30, "B": 30},
    )
    from deterministic_logic.errors import CycleDetectedError, InvalidInputError
    with pytest.raises(CycleDetectedError):
        schedule_concepts(inp)


def test_schedule_concepts_negative_daily_budget_rejected():
    concepts = [_concept("A")]
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=-10,
        estimated_minutes_per_concept={"A": 30},
    )
    with pytest.raises(InvalidInputError):
        schedule_concepts(inp)


def test_feasibility_check_negative_daily_budget_rejected():
    concepts = [_concept("A")]
    with pytest.raises(InvalidInputError):
        feasibility_check(
            concepts, [], {},
            available_minutes_per_day=-10,
            deadline="2026-12-10",
            estimated_minutes_per_concept={"A": 30},
        )


def test_schedule_concepts_deadline_in_the_past():
    # Reference date is 2026-12-02; a past deadline clamps to 1 available day.
    concepts = [_concept("A"), _concept("B")]
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=30,
        deadline="2026-11-01",
        estimated_minutes_per_concept={"A": 30, "B": 30},
    )
    result = schedule_concepts(inp)
    # only one day available, budget 30 -> only one concept fits
    assert result.feasible is False
    assert len(result.unscheduled) >= 1


def test_schedule_concepts_day_plan_fields():
    concepts = [_concept("A"), _concept("B")]
    edges = []
    inp = ScheduleInput(
        concepts=concepts,
        edges=[],
        available_minutes_per_day=100,
        estimated_minutes_per_concept={"A": 30, "B": 40},
    )
    result = schedule_concepts(inp)
    plan = result.day_plans[0]
    assert isinstance(plan, DayPlan)
    assert plan.day == 1
    assert isinstance(plan.concept_ids, list)
    assert isinstance(plan.estimated_minutes, int)
