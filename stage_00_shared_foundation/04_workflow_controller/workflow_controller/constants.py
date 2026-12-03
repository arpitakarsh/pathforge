"""Immutable constants for the workflow controller state machine."""

from __future__ import annotations

from typing import Literal

WORKFLOW_SCHEMA_VERSION = "1"

StageId = Literal[
    "ingestion",
    "knowledge_construction",
    "adaptive_assessment",
    "study_planner",
    "learning_adaptation",
]
RunStatus = Literal["pending", "running", "paused", "completed", "failed"]
LoopName = Literal["next_question", "adjust", "edit", "replan"]
StageOutcome = Literal["succeeded", "failed"]
AttemptOutcome = Literal["succeeded", "failed"]
EventType = Literal[
    "run_created",
    "run_paused",
    "run_resumed",
    "stage_started",
    "stage_succeeded",
    "stage_failed",
    "stage_retry_scheduled",
    "stage_completed",
    "loop_started",
    "loop_iteration",
    "loop_exited",
    "loop_limit_exceeded",
    "artifacts_invalidated",
    "transitioned",
    "run_completed",
    "run_failed",
]

STAGE_ORDER: tuple[StageId, ...] = (
    "ingestion",
    "knowledge_construction",
    "adaptive_assessment",
    "study_planner",
    "learning_adaptation",
)

STAGE_TRANSITIONS: dict[StageId, StageId | None] = {
    "ingestion": "knowledge_construction",
    "knowledge_construction": "adaptive_assessment",
    "adaptive_assessment": "study_planner",
    "study_planner": "learning_adaptation",
    "learning_adaptation": None,
}

# Where a loop is allowed to run (advance_loop / start_loop).
LOOP_RUN_STAGES: dict[LoopName, tuple[StageId, ...]] = {
    "next_question": ("adaptive_assessment",),
    "adjust": ("study_planner",),
    "edit": ("knowledge_construction", "study_planner"),
    "replan": ("study_planner",),
}

# Where a loop request is legal.
LOOP_REQUEST_STAGES: dict[LoopName, tuple[StageId, ...]] = {
    "next_question": ("adaptive_assessment",),
    "adjust": ("study_planner",),
    "edit": ("knowledge_construction", "study_planner"),
    "replan": ("learning_adaptation",),
}

# Loops that end automatically when their stage completes successfully.
AUTO_EXIT_ON_STAGE_COMPLETE: tuple[LoopName, ...] = ("edit", "replan")

# Loops that must be exited explicitly before their stage may complete.
EXPLICIT_EXIT_REQUIRED: tuple[LoopName, ...] = ("next_question", "adjust")

DEFAULT_LOOP_LIMITS: dict[str, int] = {
    "next_question": 20,
    "adjust": 5,
    "edit": 5,
    "replan": 10,
}

STAGE_IDS: frozenset[str] = frozenset(STAGE_ORDER)
RUN_STATUSES: frozenset[str] = frozenset(
    ("pending", "running", "paused", "completed", "failed")
)
LOOP_ORDER: tuple[LoopName, ...] = ("next_question", "adjust", "edit", "replan")
LOOP_NAMES: frozenset[str] = frozenset(LOOP_ORDER)
EVENT_TYPES: frozenset[str] = frozenset(
    (
        "run_created",
        "run_paused",
        "run_resumed",
        "stage_started",
        "stage_succeeded",
        "stage_failed",
        "stage_retry_scheduled",
        "stage_completed",
        "loop_started",
        "loop_iteration",
        "loop_exited",
        "loop_limit_exceeded",
        "artifacts_invalidated",
        "transitioned",
        "run_completed",
        "run_failed",
    )
)
STAGE_OUTCOMES: frozenset[str] = frozenset(("succeeded", "failed"))
ATTEMPT_OUTCOMES: frozenset[str] = frozenset(("succeeded", "failed"))
