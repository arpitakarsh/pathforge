"""Integration test for deterministic_logic (Part 6).

End-to-end flow: knowledge-store-shaped JSON -> models -> repair_cycles ->
topological_sort -> update_mastery -> compute_priority -> schedule_concepts ->
next_interval. Confirms the modules compose cleanly and deterministically.
"""

from __future__ import annotations

from deterministic_logic.graph import detect_cycles, repair_cycles, topological_sort
from deterministic_logic.mastery import update_mastery
from deterministic_logic.models import (
    ConceptNode,
    KnowledgeProfile,
    MasteryUpdateInput,
    PriorityInput,
    PrerequisiteEdge,
    ScheduleInput,
    SpacedRepetitionInput,
    model_from_dict,
)
from deterministic_logic.scheduling import (
    compute_priority,
    schedule_concepts,
)
from deterministic_logic.spaced_repetition import next_interval


def _concept_dict(cid, source_id="s1", name=None, definition="A concept.",
                  difficulty=0.5, status="unknown"):
    return {
        "concept_id": cid,
        "source_id": source_id,
        "name": name or f"Concept {cid}",
        "definition": definition,
        "difficulty": difficulty,
        "status": status,
    }


def _edge_dict(eid, frm, to, confidence=0.7):
    return {
        "edge_id": eid,
        "from_concept_id": frm,
        "to_concept_id": to,
        "confidence": confidence,
    }


def test_end_to_end_deterministic_pipeline():
    # --- 1. knowledge-store-shaped JSON (concepts + a cycle A->B->C->A) ---
    concepts_data = [
        _concept_dict("A", difficulty=0.3, status="unknown"),
        _concept_dict("B", difficulty=0.6, status="unknown"),
        _concept_dict("C", difficulty=0.8, status="unknown"),
        _concept_dict("D", difficulty=0.2, status="unknown"),
    ]
    edges_data = [
        _edge_dict("e1", "A", "B", confidence=0.9),
        _edge_dict("e2", "B", "C", confidence=0.9),
        _edge_dict("e3", "C", "A", confidence=0.4),  # cycle, low confidence
        _edge_dict("e4", "A", "D", confidence=0.8),
    ]

    # --- 2. normalize JSON into models ---
    concepts = [model_from_dict(ConceptNode, d) for d in concepts_data]
    edges = [model_from_dict(PrerequisiteEdge, d) for d in edges_data]

    # --- 3. detect and repair cycles ---
    cycles_before = detect_cycles(concepts, edges)
    assert len(cycles_before) == 1  # A->B->C->A present

    repair = repair_cycles(concepts, edges, min_confidence=0.5)
    assert repair.is_dag is True
    # the low-confidence cycle edge e3 should be removed
    removed_ids = {e.edge_id for e in repair.removed_edges}
    assert "e3" in removed_ids
    remaining_edges = [e for e in edges if e.edge_id not in removed_ids]
    assert detect_cycles(concepts, remaining_edges) == []

    # --- 4. topological sort (prerequisites before dependents) ---
    order = topological_sort(concepts, remaining_edges)
    pos = {cid: i for i, cid in enumerate(order)}
    assert pos["A"] < pos["B"]
    assert pos["B"] < pos["C"]
    assert set(order) == {"A", "B", "C", "D"}

    # --- 5. mastery update for concept B ---
    mastery_result = update_mastery(MasteryUpdateInput(
        learner_id="l1",
        concept_id="B",
        current_status="unknown",
        current_confidence=0.3,
        new_evidence=["chunk1"],
        performance_score=0.9,
    ))
    assert 0.0 <= mastery_result.new_confidence <= 1.0
    assert mastery_result.new_status in ("unknown", "weak", "known")

    # --- 6. compute priority for each concept ---
    priorities = {}
    new_conf_by_concept = {"B": mastery_result.new_confidence}
    for c in concepts:
        prof = new_conf_by_concept.get(c.concept_id, 0.0)
        pr = compute_priority(PriorityInput(
            concept_id=c.concept_id,
            difficulty=c.difficulty,
            mastery_confidence=prof,
            status=c.status,
            deadline="2026-12-08",
        ))
        priorities[c.concept_id] = pr
    assert all(0.0 <= p.priority_score <= 1.0 for p in priorities.values())
    assert all(p.tier in ("critical", "high", "medium", "low")
               for p in priorities.values())

    # --- 7. schedule concepts within a daily time budget ---
    schedule_result = schedule_concepts(ScheduleInput(
        concepts=concepts,
        edges=remaining_edges,
        available_minutes_per_day=60,
        deadline="2026-12-08",
        estimated_minutes_per_concept={"A": 20, "B": 20, "C": 20, "D": 20},
    ))
    # every day within budget
    for plan in schedule_result.day_plans:
        assert plan.estimated_minutes <= 60
    # topological order respected across days
    all_ordered = [cid for plan in schedule_result.day_plans for cid in plan.concept_ids]
    assert all_ordered.index("A") < all_ordered.index("B")
    assert all_ordered.index("B") < all_ordered.index("C")

    # --- 8. spaced-repetition next interval for concept A ---
    sr = next_interval(SpacedRepetitionInput(
        concept_id="A",
        current_interval_days=0,
        ease_factor=2.5,
        performance_rating=4.0,
    ))
    assert sr.next_interval_days == 1
    assert sr.next_due_date == "2026-12-03"
    assert sr.new_ease_factor >= 1.3


def test_end_to_end_is_deterministic():
    # Running the same pipeline twice yields identical results.
    def run():
        concepts_data = [
            _concept_dict("A", difficulty=0.3, status="unknown"),
            _concept_dict("B", difficulty=0.6, status="unknown"),
            _concept_dict("C", difficulty=0.8, status="unknown"),
        ]
        edges_data = [
            _edge_dict("e1", "A", "B", confidence=0.9),
            _edge_dict("e2", "B", "C", confidence=0.2),
            _edge_dict("e3", "C", "A", confidence=0.5),
        ]
        concepts = [model_from_dict(ConceptNode, d) for d in concepts_data]
        edges = [model_from_dict(PrerequisiteEdge, d) for d in edges_data]
        repair = repair_cycles(concepts, edges)
        remaining = [e for e in edges if e.edge_id not in {r.edge_id for r in repair.removed_edges}]
        order = topological_sort(concepts, remaining)
        sr = next_interval(SpacedRepetitionInput(
            concept_id="A", current_interval_days=0, ease_factor=2.5, performance_rating=4.0))
        return (tuple(order), sr.next_interval_days, sr.next_due_date)

    assert run() == run()
