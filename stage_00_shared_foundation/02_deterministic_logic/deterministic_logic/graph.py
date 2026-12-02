"""DAG algorithms: cycle detection, cycle repair, topological ordering.

Pure standard library + NetworkX. Deterministic: tie-breaking always by
concept id. No LLM calls, no persistence.
"""

from __future__ import annotations

import heapq
from typing import Optional

import networkx as nx

from .errors import CycleDetectedError, InvalidGraphError
from .models import (
    ConceptNode,
    CycleRepairResult,
    PrerequisiteEdge,
)

_DEFAULT_MIN_CONFIDENCE = 0.4


def _validate_graph(
    concepts: list[ConceptNode], edges: list[PrerequisiteEdge]
) -> set[str]:
    """Validate that all edge endpoints reference known concepts and no self-loops.

    Returns the set of concept ids. Raises InvalidGraphError on violation.
    """
    concept_ids = {c.concept_id for c in concepts}
    for e in edges:
        if e.from_concept_id not in concept_ids:
            raise InvalidGraphError(
                f"edge {e.edge_id} references unknown from_concept_id "
                f"{e.from_concept_id!r}"
            )
        if e.to_concept_id not in concept_ids:
            raise InvalidGraphError(
                f"edge {e.edge_id} references unknown to_concept_id "
                f"{e.to_concept_id!r}"
            )
        if e.from_concept_id == e.to_concept_id:
            raise InvalidGraphError(
                f"edge {e.edge_id} is a self-loop on {e.from_concept_id!r}"
            )
    return concept_ids


def _build_graph(
    concept_ids: set[str], edges: list[PrerequisiteEdge]
) -> nx.DiGraph:
    """Build a networkx DiGraph from concepts and edges."""
    G = nx.DiGraph()
    G.add_nodes_from(concept_ids)
    for e in edges:
        G.add_edge(
            e.from_concept_id,
            e.to_concept_id,
            edge_id=e.edge_id,
            confidence=e.confidence,
        )
    return G


def _normalize_cycle(cycle: list[str]) -> list[str]:
    """Rotate a cycle so its smallest node id is first, for determinism."""
    if not cycle:
        return cycle
    min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
    return cycle[min_idx:] + cycle[:min_idx]


def detect_cycles(
    concepts: list[ConceptNode], edges: list[PrerequisiteEdge]
) -> list[list[str]]:
    """Return each cycle as a list of concept ids forming a closed loop.

    Empty list iff the graph is a DAG. Raises InvalidGraphError if any edge
    references an unknown concept id or if a self-loop exists.
    """
    concept_ids = _validate_graph(concepts, edges)
    G = _build_graph(concept_ids, edges)
    raw_cycles = list(nx.simple_cycles(G))
    normalized = sorted(_normalize_cycle(c) for c in raw_cycles)
    return normalized


def topological_sort(
    concepts: list[ConceptNode], edges: list[PrerequisiteEdge]
) -> list[str]:
    """Return concept ids in topological order (prerequisites before dependents).

    Uses Kahn's algorithm with a min-heap so ties are broken by concept id.
    Raises CycleDetectedError listing the detected cycles if the graph is cyclic.
    """
    concept_ids = _validate_graph(concepts, edges)
    sorted_ids = sorted(concept_ids)

    in_degree = {cid: 0 for cid in sorted_ids}
    adj: dict[str, list[str]] = {cid: [] for cid in sorted_ids}
    for e in edges:
        adj[e.from_concept_id].append(e.to_concept_id)
        in_degree[e.to_concept_id] += 1

    ready = [cid for cid in sorted_ids if in_degree[cid] == 0]
    heapq.heapify(ready)

    order: list[str] = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for neighbor in adj[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                heapq.heappush(ready, neighbor)

    if len(order) != len(sorted_ids):
        cycles = detect_cycles(concepts, edges)
        raise CycleDetectedError(cycles)

    return order


def _cycle_edges(
    cycle: list[str], edge_by_pair: dict[tuple[str, str], PrerequisiteEdge]
) -> list[PrerequisiteEdge]:
    """Return the edge objects that form the given cycle (consecutive pairs)."""
    found: list[PrerequisiteEdge] = []
    n = len(cycle)
    for i in range(n):
        src = cycle[i]
        dst = cycle[(i + 1) % n]
        edge = edge_by_pair.get((src, dst))
        if edge is not None:
            found.append(edge)
    return found


def repair_cycles(
    concepts: list[ConceptNode],
    edges: list[PrerequisiteEdge],
    min_confidence: float = _DEFAULT_MIN_CONFIDENCE,
) -> CycleRepairResult:
    """Repair a cyclic graph into a DAG.

    While cycles exist, removes the lowest-confidence edge in each cycle
    (ties broken by edge id). Edges with confidence below ``min_confidence``
    that remain are flagged (kept, not removed).

    Returns a CycleRepairResult with is_dag always True after repair.
    """
    concept_ids = _validate_graph(concepts, edges)
    edge_by_pair: dict[tuple[str, str], PrerequisiteEdge] = {}
    for e in edges:
        edge_by_pair[(e.from_concept_id, e.to_concept_id)] = e

    current_edges = list(edges)
    edge_by_id = {e.edge_id: e for e in current_edges}
    removed_edges: list[PrerequisiteEdge] = []
    cycles_broken = 0

    while True:
        cycles = detect_cycles(concepts, current_edges)
        if not cycles:
            break
        edges_to_remove: set[str] = set()
        for cycle in cycles:
            cycle_edges = _cycle_edges(cycle, edge_by_pair)
            if not cycle_edges:
                continue
            # Lowest confidence; ties broken by edge id.
            min_edge = min(cycle_edges, key=lambda e: (e.confidence, e.edge_id))
            edges_to_remove.add(min_edge.edge_id)
        if not edges_to_remove:
            # Defensive: should not happen for a real cycle, but avoid infinite loop.
            break
        for eid in sorted(edges_to_remove):
            e = edge_by_id[eid]
            current_edges = [ee for ee in current_edges if ee.edge_id != eid]
            # Rebuild edge_by_pair to reflect removals (edges unique by pair).
            edge_by_pair = {
                (ee.from_concept_id, ee.to_concept_id): ee for ee in current_edges
            }
            removed_edges.append(e)
            cycles_broken += 1

    # Flag remaining edges below the confidence threshold (kept, not removed).
    flagged_edges = [e for e in current_edges if e.confidence < min_confidence]

    return CycleRepairResult(
        is_dag=True,
        removed_edges=removed_edges,
        flagged_edges=flagged_edges,
        cycles_broken=cycles_broken,
    )


__all__ = ["detect_cycles", "repair_cycles", "topological_sort"]
