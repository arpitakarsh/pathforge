# COMPONENT.md - stage_00_shared_foundation/02_deterministic_logic

## Purpose and Responsibilities

stage_00_shared_foundation/02_deterministic_logic is the deterministic algorithm engine of PATHFORGE. It owns every computation that must run without an LLM: graph validity (DAG cycle detection, cycle repair, topological ordering), deterministic mastery updates (confidence thresholds + hysteresis), priority scoring, time-budget scheduling and feasibility, and spaced-repetition interval scheduling.

Responsibilities:
- Detect cycles in the prerequisite graph (concepts + edges) and report each cycle as a list of concept ids.
- Repair cyclic graphs by removing the lowest-confidence edge in each cycle, and flagging below-threshold-confidence edges for review.
- Topologically order concepts so that every prerequisite precedes its dependents (stable, deterministic tie-breaking by concept id).
- Compute deterministic mastery updates from learner evidence and performance (BKT-style), clamped to [0, 1], with confidence thresholds and hysteresis to prevent status flip-flopping.
- Score concept priority from mastery, difficulty, and deadline proximity.
- Pack concepts into a day-by-day schedule under a daily time budget, in topological order, with a feasibility check (total estimated workload vs available budget).
- Compute spaced-repetition intervals (SM-2 style) for revision queues.
- Zero LLM calls. Zero database access. Receives concept/edge/profile data as plain Python objects from callers; callers fetch source data from 01_knowledge_store via its HTTP/JSON contract. Outputs are returned to callers, who persist them via 01_knowledge_store.

## Tech Stack and Justification

- Language/Runtime: pure Python 3.11+ (CPython), standard library only for core logic.
- Libraries: `networkx` (graph algorithms). No numpy, no pydantic — schemas are stdlib dataclasses with validation in `__post_init__`.
- No web framework, no database driver, no LLM client. This component makes zero LLM calls and performs no persistence — all persistence is owned by 01_knowledge_store.
- Testing: pytest + pytest-cov.
- Consumption model: a pure-Python package importable directly by Python stages (02-05). TypeScript stages reach deterministic logic only through the stage_00 knowledge store contract or a separate documented HTTP/JSON wrapper — never by importing this package.

Justification:
- STAGE.md recommends "pure Python (standard library, NetworkX, NumPy)" for 02_deterministic_logic with "ZERO LLM calls"; this implementation uses standard library + NetworkX (numpy omitted per build rule "standard library plus NetworkX only").
- AGENTS.md: deterministic components (cycle removal, topological sorting, mastery probability math, schedule packing) run without any LLM; pure Python is an allowed stack; no other framework may be introduced.
- AGENTS.md Shared Foundation Boundary: all DB access goes through stage_00_shared_foundation/01_knowledge_store — this component never touches PostgreSQL directly.

## Module Structure

```
deterministic_logic/   # importable package
  __init__.py
  errors.py              # DeterministicLogicError, InvalidInputError, InvalidGraphError,
                         # CycleDetectedError, InfeasibleScheduleError, MasteryError
  models.py              # stdlib dataclass schemas (see Data Schemas) + model_to_dict/model_from_dict
  graph.py               # detect_cycles(), repair_cycles(), topological_sort()
  mastery.py             # update_mastery(), hysteresis checks
  scheduling.py          # compute_priority(), feasibility_check(), schedule_concepts()
  spaced_repetition.py   # next_interval() (SM-2 style)
tests/
  test_models.py, test_graph.py, test_mastery.py, test_scheduling.py, test_spaced_repetition.py,
  test_integration.py
```

## Data Schemas (stdlib dataclasses, validated in `__post_init__`)

```python
from typing import Literal, Optional
from dataclasses import dataclass, field

ConceptStatus = Literal["known", "weak", "unknown"]

@dataclass
class ConceptNode:
    concept_id: str
    source_id: str
    name: str
    definition: str
    difficulty: float          # validated 0-1
    status: ConceptStatus

@dataclass
class PrerequisiteEdge:
    edge_id: str
    from_concept_id: str       # prerequisite concept
    to_concept_id: str         # dependent concept
    confidence: float          # validated 0-1

@dataclass
class KnowledgeProfile:
    learner_id: str
    concept_id: str
    status: ConceptStatus
    confidence: float          # validated 0-1
    evidence: list[str] = field(default_factory=list)
    misconceptions: list[str] = field(default_factory=list)
    updated_at: str = ""

@dataclass
class MasteryUpdateInput:
    learner_id: str
    concept_id: str
    current_status: ConceptStatus
    current_confidence: float  # validated 0-1
    new_evidence: list[str] = field(default_factory=list)
    performance_score: float = 0.0   # validated 0-1
    response_time_seconds: Optional[float] = None  # must be >= 0 if set

@dataclass
class MasteryUpdateResult:
    concept_id: str
    new_status: ConceptStatus
    new_confidence: float      # clamped 0-1
    changed: bool
    reason: str
    updated_at: str            # fixed constant "2026-12-02T00:00:00Z"

@dataclass
class PriorityInput:
    concept_id: str
    difficulty: float          # validated 0-1
    mastery_confidence: float  # validated 0-1
    status: ConceptStatus
    deadline: Optional[str] = None   # ISO 8601 date

@dataclass
class PriorityResult:
    concept_id: str
    priority_score: float      # 0-1
    tier: Literal["critical", "high", "medium", "low"]

@dataclass
class DayPlan:
    day: int                   # 1-based
    concept_ids: list[str]
    estimated_minutes: int

@dataclass
class ScheduleInput:
    concepts: list[ConceptNode]
    edges: list[PrerequisiteEdge]
    profiles: dict[str, KnowledgeProfile] = field(default_factory=dict)
    available_minutes_per_day: int = 480   # must be >= 1
    deadline: Optional[str] = None         # ISO 8601 date
    estimated_minutes_per_concept: dict[str, int] = field(default_factory=dict)

@dataclass
class ScheduleResult:
    feasible: bool
    day_plans: list[DayPlan]
    unscheduled: list[str] = field(default_factory=list)
    reason: Optional[str] = None

@dataclass
class SpacedRepetitionInput:
    concept_id: str
    current_interval_days: int = 0    # must be >= 0
    ease_factor: float = 2.5          # must be >= 1.3
    performance_rating: float = 0.0   # validated 0-5
    reference_date: Optional[str] = None  # ISO 8601 date; defaults to 2026-12-02

@dataclass
class SpacedRepetitionResult:
    concept_id: str
    next_interval_days: int           # >= 1
    next_due_date: str                # ISO 8601 date
    new_ease_factor: float            # clamped >= 1.3

@dataclass
class CycleRepairResult:
    is_dag: bool                      # always True after repair
    removed_edges: list[PrerequisiteEdge] = field(default_factory=list)
    flagged_edges: list[PrerequisiteEdge] = field(default_factory=list)
    cycles_broken: int = 0
```

Knowledge-store JSON normalization helpers:
- `model_to_dict(model) -> dict` — serialize a dataclass model to a plain dict (recursively via `asdict`).
- `model_from_dict(cls, data: dict) -> object` — construct a dataclass model from a dict (knowledge-store JSON normalization); extra/unknown keys raise `TypeError`.

## Function Signatures and Contracts

All functions are synchronous, deterministic, and raise typed domain errors (never HTTP statuses — callers map to HTTP if exposed). Same input always produces the same output (fixed timestamps and reference dates; no randomness).

**graph.py**
- `detect_cycles(concepts: list[ConceptNode], edges: list[PrerequisiteEdge]) -> list[list[str]]`
  - Returns each cycle as a list of concept ids forming a closed loop; empty list iff the graph is a DAG.
  - Raises `InvalidGraphError` if any edge references an unknown concept id, or if a self-loop exists (from == to).
- `repair_cycles(concepts: list[ConceptNode], edges: list[PrerequisiteEdge], min_confidence: float = 0.4) -> CycleRepairResult`
  - While cycles exist, removes the lowest-confidence edge in each cycle (ties broken by edge id). Edges with confidence below `min_confidence` that remain are flagged (kept, not removed).
  - Returns `is_dag=True` after repair; `cycles_broken` = number of edges removed.
- `topological_sort(concepts: list[ConceptNode], edges: list[PrerequisiteEdge]) -> list[str]`
  - Kahn's algorithm with a min-heap; ties broken by concept id. Returns concept ids where every prerequisite precedes its dependents.
  - Raises `CycleDetectedError(cycles)` listing detected cycles if the graph is cyclic.

**mastery.py**
- `update_mastery(input: MasteryUpdateInput) -> MasteryUpdateResult`
  - BKT-style update: `new_confidence = clamp(0.6 * current + 0.4 * performance + evidence_bonus)`, where `evidence_bonus = min(0.05 * len(new_evidence), 0.15)`. Clamped to [0, 1].
  - Status thresholds: known >= 0.8, weak >= 0.4, else unknown.
  - Hysteresis: a status change occurs only when the confidence delta exceeds 0.10 in the direction of the change; otherwise current status is retained and `changed=False`.
  - Raises `MasteryError` if `current_confidence` or `performance_score` outside [0, 1]. (Dataclass construction also validates these via `InvalidInputError`.)
- `hysteresis_blocks(current_confidence: float, new_confidence: float, threshold: float = 0.10) -> bool`
  - Returns True if `abs(new - current) <= threshold` (change blocked).

**scheduling.py**
- `compute_priority(input: PriorityInput) -> PriorityResult`
  - `score = 0.4 * (1 - mastery_confidence) + 0.4 * difficulty + 0.2 * deadline_proximity`, clamped to [0, 1], rounded to 4 decimals.
  - deadline_proximity: no deadline -> 0.0; overdue -> 1.0; else `max(0, 1 - days_until/14)`.
  - Tier: critical >= 0.7, high >= 0.5, medium >= 0.3, else low.
- `feasibility_check(concepts, edges, profiles, available_minutes_per_day, deadline, estimated_minutes_per_concept) -> dict`
  - Returns `{feasible: bool, total_estimated_minutes: int, available_minutes: int|None, days_available: int|None, reason: str|None}`.
  - `available_minutes` is None when no deadline (unlimited days).
  - Returns `feasible=False` (does NOT raise) when: any concept lacks an estimate, any single estimate exceeds the daily budget, or (with a deadline) total estimated minutes exceed the available budget over days until deadline.
  - Raises `InvalidInputError` if `available_minutes_per_day < 1`.
- `schedule_concepts(input: ScheduleInput) -> ScheduleResult`
  - Topologically orders concepts, then greedily packs day-by-day (largest-first fit among eligible concepts whose prerequisites are all scheduled) within `available_minutes_per_day`.
  - If a deadline is set, scheduling stops at the deadline day; remainder goes to `unscheduled` with `feasible=False`.
  - Raises `CycleDetectedError` if the graph is cyclic; `InvalidInputError` if `available_minutes_per_day < 1`.

**spaced_repetition.py**
- `next_interval(input: SpacedRepetitionInput) -> SpacedRepetitionResult`
  - SM-2 style: rating < 3 resets interval to 1; rating >= 3: first review -> 1 day, second -> 6 days, thereafter `round(current_interval * ease_factor)`.
  - Ease factor updated by standard SM-2 formula, clamped >= 1.3.
  - `next_due_date = reference_date + next_interval_days` (defaults to fixed reference date 2026-12-02).
  - Raises `InvalidInputError` for rating outside [0, 5], negative `current_interval_days`, or `ease_factor < 1.3`.

## Dependencies and Error Handling

Dependencies (runtime): `networkx`. (dev: `pytest`, `pytest-cov`)
Error types: `DeterministicLogicError` (base), `InvalidInputError`, `InvalidGraphError`, `CycleDetectedError`, `InfeasibleScheduleError` (defined, not raised by current code paths), `MasteryError`.
All confidence/difficulty values clamped or validated to [0, 1]; ease factor clamped >= 1.3; intervals clamped >= 1 day. No stack traces leak across module boundaries.

## How it uses stage_00

- Imports NOTHING from Stages 01–05.
- Owns no persistence: no PostgreSQL, no connection pool, no pgvector. All tables (concepts, edges, profiles, plans, sessions) live in `01_knowledge_store`.
- Receives graph/profile data as dataclass models or dicts from callers. Python stages fetch source data from `01_knowledge_store`'s HTTP/JSON contract (`GET /concepts`, `GET /edges`, `GET /profile/:learner_id/:concept_id`) and normalize via `model_from_dict`. TypeScript stages reach it only through `01_knowledge_store`'s contract or a separate documented HTTP/JSON wrapper.
- Outputs (topological order, mastery results, schedule, repetition interval) are returned to callers, who persist via `01_knowledge_store` (`PATCH /profile`, `POST /plans`, `POST /sessions`).
