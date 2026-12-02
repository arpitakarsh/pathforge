"""Unit tests for deterministic_logic.graph (Part 2).

Covers cycle detection, cycle repair, and topological ordering.
"""

from __future__ import annotations

import pytest

from deterministic_logic.errors import CycleDetectedError, InvalidGraphError
from deterministic_logic.graph import detect_cycles, repair_cycles, topological_sort
from deterministic_logic.models import (
    ConceptNode,
    CycleRepairResult,
    PrerequisiteEdge,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _concept(cid: str, difficulty: float = 0.5, status: str = "unknown") -> ConceptNode:
    return ConceptNode(
        concept_id=cid,
        source_id="s1",
        name=f"Concept {cid}",
        definition="A concept.",
        difficulty=difficulty,
        status=status,  # type: ignore[arg-type]
    )


def _edge(eid: str, frm: str, to: str, confidence: float = 0.7) -> PrerequisiteEdge:
    return PrerequisiteEdge(edge_id=eid, from_concept_id=frm, to_concept_id=to, confidence=confidence)


# ---------------------------------------------------------------------------
# detect_cycles
# ---------------------------------------------------------------------------

def test_detect_cycles_dag_returns_empty():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "C")]
    assert detect_cycles(concepts, edges) == []


def test_detect_cycles_empty_graph_returns_empty():
    assert detect_cycles([], []) == []


def test_detect_cycles_single_cycle_reported():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "C"), _edge("e3", "C", "A")]
    cycles = detect_cycles(concepts, edges)
    assert len(cycles) == 1
    assert cycles[0] == ["A", "B", "C"]


def test_detect_cycles_two_cycle():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "A")]
    cycles = detect_cycles(concepts, edges)
    assert len(cycles) == 1
    assert cycles[0] == ["A", "B"]


def test_detect_cycles_disconnected_components():
    concepts = [_concept("A"), _concept("B"), _concept("C"), _concept("D")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "C", "D")]
    assert detect_cycles(concepts, edges) == []


def test_detect_cycles_unknown_concept_raises():
    concepts = [_concept("A")]
    edges = [_edge("e1", "A", "Z")]  # Z unknown
    with pytest.raises(InvalidGraphError):
        detect_cycles(concepts, edges)


def test_detect_cycles_self_loop_raises():
    concepts = [_concept("A")]
    edges = [_edge("e1", "A", "A")]
    with pytest.raises(InvalidGraphError):
        detect_cycles(concepts, edges)


# ---------------------------------------------------------------------------
# topological_sort
# ---------------------------------------------------------------------------

def test_topological_sort_dag_happy_path():
    concepts = [_concept("A"), _concept("B"), _concept("C"), _concept("D")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "A", "C"), _edge("e3", "B", "D")]
    order = topological_sort(concepts, edges)
    # every prerequisite before its dependent
    pos = {cid: i for i, cid in enumerate(order)}
    assert pos["A"] < pos["B"]
    assert pos["A"] < pos["C"]
    assert pos["B"] < pos["D"]
    assert set(order) == {"A", "B", "C", "D"}


def test_topological_sort_empty_returns_empty():
    assert topological_sort([], []) == []


def test_topological_sort_no_edges_returns_sorted_ids():
    concepts = [_concept("C"), _concept("A"), _concept("B")]
    order = topological_sort(concepts, [])
    assert order == ["A", "B", "C"]


def test_topological_sort_deterministic_tie_breaking():
    # A->C, B->C: A and B are independent; A should come before B (id order)
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [_edge("e1", "A", "C"), _edge("e2", "B", "C")]
    order = topological_sort(concepts, edges)
    assert order.index("A") < order.index("B")
    assert order.index("C") == 2  # C last


def test_topological_sort_cyclic_raises_cycle_detected():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "A")]
    with pytest.raises(CycleDetectedError) as exc_info:
        topological_sort(concepts, edges)
    assert exc_info.value.cycles == [["A", "B"]]


# ---------------------------------------------------------------------------
# repair_cycles
# ---------------------------------------------------------------------------

def test_repair_cycles_already_dag():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B")]
    result = repair_cycles(concepts, edges)
    assert result.is_dag is True
    assert result.removed_edges == []
    assert result.flagged_edges == []
    assert result.cycles_broken == 0


def test_repair_cycles_breaks_all_cycles_is_dag_true():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "C"), _edge("e3", "C", "A")]
    result = repair_cycles(concepts, edges)
    assert result.is_dag is True
    assert result.cycles_broken >= 1
    # after repair, no cycles remain
    remaining_ids = {e.edge_id for e in edges} - {e.edge_id for e in result.removed_edges}
    # build remaining edge list
    remaining = [e for e in edges if e.edge_id in remaining_ids]
    assert detect_cycles(concepts, remaining) == []


def test_repair_cycles_removes_lowest_confidence_edge_first():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [
        _edge("e_high", "A", "B", confidence=0.9),
        _edge("e_low", "B", "C", confidence=0.2),
        _edge("e_mid", "C", "A", confidence=0.5),
    ]
    result = repair_cycles(concepts, edges, min_confidence=0.4)
    # lowest confidence edge in the cycle is e_low (0.2)
    assert any(e.edge_id == "e_low" for e in result.removed_edges)
    assert result.cycles_broken >= 1


def test_repair_cycles_tie_broken_by_edge_id():
    concepts = [_concept("A"), _concept("B"), _concept("C")]
    edges = [
        _edge("e_aaa", "A", "B", confidence=0.5),
        _edge("e_zzz", "B", "C", confidence=0.5),
        _edge("e_mmm", "C", "A", confidence=0.5),
    ]
    result = repair_cycles(concepts, edges, min_confidence=0.4)
    # all confidences equal; lowest edge id is e_aaa
    assert any(e.edge_id == "e_aaa" for e in result.removed_edges)


def test_repair_cycles_flags_below_threshold_edges_not_removed():
    concepts = [_concept("A"), _concept("B"), _concept("C"), _concept("D")]
    # A->B->C->A cycle plus a low-confidence D->? Actually make a DAG with low-conf edge
    edges = [
        _edge("e1", "A", "B", confidence=0.9),
        _edge("e2", "B", "C", confidence=0.9),
        _edge("e3", "C", "A", confidence=0.9),  # cycle, all high -> remove one
        _edge("e4", "A", "D", confidence=0.1),  # low confidence, part of no cycle -> flagged
    ]
    result = repair_cycles(concepts, edges, min_confidence=0.4)
    assert result.is_dag is True
    # e4 (0.1) is below threshold and remains (not in a cycle) -> flagged
    assert any(e.edge_id == "e4" for e in result.flagged_edges)
    assert not any(e.edge_id == "e4" for e in result.removed_edges)


def test_repair_cycles_result_is_cycle_repair_result():
    concepts = [_concept("A"), _concept("B")]
    edges = [_edge("e1", "A", "B"), _edge("e2", "B", "A")]
    result = repair_cycles(concepts, edges)
    assert isinstance(result, CycleRepairResult)
