"""Data models for deterministic logic (stdlib dataclasses).

Mirrors the versioned v1 schemas defined in COMPONENT.md. Validation is
performed in ``__post_init__`` so every constructed instance is guaranteed
valid. No pydantic, no numpy: pure standard library only.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional

from .errors import InvalidInputError

ConceptStatus = Literal["known", "weak", "unknown"]


def _validate_confidence(value: object, field_name: str) -> float:
    """Validate and coerce a 0-1 confidence/difficulty/rating value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidInputError(
            f"{field_name} must be a number, got {type(value).__name__}"
        )
    value = float(value)
    if not (0.0 <= value <= 1.0):
        raise InvalidInputError(
            f"{field_name} must be between 0 and 1, got {value}"
        )
    return value


def _validate_non_empty_string(value: object, field_name: str) -> str:
    """Validate a non-empty string field."""
    if not isinstance(value, str) or not value.strip():
        raise InvalidInputError(
            f"{field_name} must be a non-empty string, got {type(value).__name__}"
        )
    return value


def _validate_status(value: object, field_name: str) -> ConceptStatus:
    """Validate a concept status literal."""
    if value not in ("known", "weak", "unknown"):
        raise InvalidInputError(
            f"{field_name} must be one of known/weak/unknown, got {value!r}"
        )
    return value  # type: ignore[return-value]


@dataclass
class ConceptNode:
    concept_id: str
    source_id: str
    name: str
    definition: str
    difficulty: float
    status: ConceptStatus

    def __post_init__(self) -> None:
        self.concept_id = _validate_non_empty_string(self.concept_id, "concept_id")
        self.source_id = _validate_non_empty_string(self.source_id, "source_id")
        self.name = _validate_non_empty_string(self.name, "name")
        self.definition = _validate_non_empty_string(self.definition, "definition")
        self.difficulty = _validate_confidence(self.difficulty, "difficulty")
        self.status = _validate_status(self.status, "status")


@dataclass
class PrerequisiteEdge:
    edge_id: str
    from_concept_id: str
    to_concept_id: str
    confidence: float

    def __post_init__(self) -> None:
        self.edge_id = _validate_non_empty_string(self.edge_id, "edge_id")
        self.from_concept_id = _validate_non_empty_string(
            self.from_concept_id, "from_concept_id"
        )
        self.to_concept_id = _validate_non_empty_string(
            self.to_concept_id, "to_concept_id"
        )
        self.confidence = _validate_confidence(self.confidence, "confidence")


@dataclass
class KnowledgeProfile:
    learner_id: str
    concept_id: str
    status: ConceptStatus
    confidence: float
    evidence: list[str] = field(default_factory=list)
    misconceptions: list[str] = field(default_factory=list)
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.learner_id = _validate_non_empty_string(self.learner_id, "learner_id")
        self.concept_id = _validate_non_empty_string(self.concept_id, "concept_id")
        self.status = _validate_status(self.status, "status")
        self.confidence = _validate_confidence(self.confidence, "confidence")
        if not isinstance(self.evidence, list) or not all(
            isinstance(e, str) for e in self.evidence
        ):
            raise InvalidInputError("evidence must be a list of strings")
        if not isinstance(self.misconceptions, list) or not all(
            isinstance(m, str) for m in self.misconceptions
        ):
            raise InvalidInputError("misconceptions must be a list of strings")


@dataclass
class MasteryUpdateInput:
    learner_id: str
    concept_id: str
    current_status: ConceptStatus
    current_confidence: float
    new_evidence: list[str] = field(default_factory=list)
    performance_score: float = 0.0
    response_time_seconds: Optional[float] = None

    def __post_init__(self) -> None:
        self.learner_id = _validate_non_empty_string(self.learner_id, "learner_id")
        self.concept_id = _validate_non_empty_string(self.concept_id, "concept_id")
        self.current_status = _validate_status(self.current_status, "current_status")
        self.current_confidence = _validate_confidence(
            self.current_confidence, "current_confidence"
        )
        if not isinstance(self.new_evidence, list) or not all(
            isinstance(e, str) for e in self.new_evidence
        ):
            raise InvalidInputError("new_evidence must be a list of strings")
        self.performance_score = _validate_confidence(
            self.performance_score, "performance_score"
        )
        if self.response_time_seconds is not None:
            if isinstance(self.response_time_seconds, bool) or not isinstance(
                self.response_time_seconds, (int, float)
            ):
                raise InvalidInputError(
                    "response_time_seconds must be a number or None"
                )
            if float(self.response_time_seconds) < 0:
                raise InvalidInputError("response_time_seconds must be non-negative")


@dataclass
class MasteryUpdateResult:
    concept_id: str
    new_status: ConceptStatus
    new_confidence: float
    changed: bool
    reason: str
    updated_at: str


@dataclass
class PriorityInput:
    concept_id: str
    difficulty: float
    mastery_confidence: float
    status: ConceptStatus
    deadline: Optional[str] = None


@dataclass
class PriorityResult:
    concept_id: str
    priority_score: float
    tier: Literal["critical", "high", "medium", "low"]


@dataclass
class DayPlan:
    day: int
    concept_ids: list[str]
    estimated_minutes: int


@dataclass
class ScheduleInput:
    concepts: list[ConceptNode]
    edges: list[PrerequisiteEdge]
    profiles: dict[str, KnowledgeProfile] = field(default_factory=dict)
    available_minutes_per_day: int = 480
    deadline: Optional[str] = None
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
    current_interval_days: int = 0
    ease_factor: float = 2.5
    performance_rating: float = 0.0
    reference_date: Optional[str] = None


@dataclass
class SpacedRepetitionResult:
    concept_id: str
    next_interval_days: int
    next_due_date: str
    new_ease_factor: float


@dataclass
class CycleRepairResult:
    is_dag: bool
    removed_edges: list[PrerequisiteEdge] = field(default_factory=list)
    flagged_edges: list[PrerequisiteEdge] = field(default_factory=list)
    cycles_broken: int = 0


# ---------------------------------------------------------------------------
# Knowledge-store JSON normalization helpers
# ---------------------------------------------------------------------------


def model_to_dict(model: object) -> dict:
    """Serialize a dataclass model to a plain dict (recursively)."""
    return asdict(model)


def model_from_dict(cls: type, data: dict) -> object:
    """Construct a dataclass model from a dict (knowledge-store JSON normalization).

    Extra keys in ``data`` that are not model fields will raise TypeError,
    which surfaces as a missing/unknown-field error at the call site.
    """
    return cls(**data)


__all__ = [
    "ConceptStatus",
    "ConceptNode",
    "PrerequisiteEdge",
    "KnowledgeProfile",
    "MasteryUpdateInput",
    "MasteryUpdateResult",
    "PriorityInput",
    "PriorityResult",
    "DayPlan",
    "ScheduleInput",
    "ScheduleResult",
    "SpacedRepetitionInput",
    "SpacedRepetitionResult",
    "CycleRepairResult",
    "model_to_dict",
    "model_from_dict",
    "InvalidInputError",
]
