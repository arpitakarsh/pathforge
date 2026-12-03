"""Typed, versioned state models for the deterministic workflow controller.

Schemas are standard-library dataclasses validated in ``__post_init__`` so the
package has zero runtime dependencies. Serialization helpers produce JSON-safe
dictionaries with an explicit ``schema_version`` and round-trip losslessly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol

from .constants import (
    ATTEMPT_OUTCOMES,
    DEFAULT_LOOP_LIMITS,
    EVENT_TYPES,
    LOOP_NAMES,
    RUN_STATUSES,
    STAGE_IDS,
    STAGE_ORDER,
    WORKFLOW_SCHEMA_VERSION,
    EventType,
    LoopName,
    RunStatus,
    StageId,
    StageOutcome,
    AttemptOutcome,
)
from .errors import ValidationError

# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_non_empty_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")
    return value


def _require_optional_str(value: object, field_name: str) -> Optional[str]:
    if value is None:
        return None
    return _require_non_empty_str(value, field_name)


def _require_int(value: object, field_name: str, *, minimum: int) -> int:
    if not _is_int(value) or value < minimum:  # type: ignore[operator]
        raise ValidationError(f"{field_name} must be an integer >= {minimum}")
    return value  # type: ignore[return-value]


def _require_bool(value: object, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a boolean")
    return value


def _require_stage(value: object, field_name: str) -> str:
    if not isinstance(value, str) or value not in STAGE_IDS:
        raise ValidationError(f"{field_name} must be a known stage id")
    return value


def _require_optional_stage(value: object, field_name: str) -> Optional[str]:
    if value is None:
        return None
    return _require_stage(value, field_name)


def _require_status(value: object, field_name: str) -> str:
    if not isinstance(value, str) or value not in RUN_STATUSES:
        raise ValidationError(f"{field_name} must be a known run status")
    return value


def _require_loop_name(value: object, field_name: str) -> str:
    if not isinstance(value, str) or value not in LOOP_NAMES:
        raise ValidationError(f"{field_name} must be a known loop name")
    return value


def _require_artifact_map(value: object, field_name: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValidationError(f"{field_name} must be a dict[str, str]")
    result: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip():
            raise ValidationError(f"{field_name} keys must be non-empty strings")
        if not isinstance(item, str) or not item.strip():
            raise ValidationError(
                f"{field_name}[{key!r}] must be a non-empty string"
            )
        result[key] = item
    return result


def _reject_unknown_keys(data: object, allowed: set[str], field_name: str) -> dict:
    if not isinstance(data, dict):
        raise ValidationError(f"{field_name} must be a dict")
    unknown = set(data) - allowed
    if unknown:
        raise ValidationError(
            f"{field_name} has unknown keys: {sorted(unknown)}"
        )
    return data


def _require_key(data: dict, key: str, field_name: str) -> Any:
    if key not in data:
        raise ValidationError(f"{field_name} is missing required key {key!r}")
    return data[key]


# ---------------------------------------------------------------------------
# Request / configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowConfig:
    """Bounded retry, transition, and loop limits for a run."""

    max_stage_retries: int = 2
    max_transitions: int = 50
    loop_limits: dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_LOOP_LIMITS)
    )

    def __post_init__(self) -> None:
        _require_int(self.max_stage_retries, "max_stage_retries", minimum=0)
        _require_int(self.max_transitions, "max_transitions", minimum=1)
        if not isinstance(self.loop_limits, dict):
            raise ValidationError("loop_limits must be a dict[str, int]")
        unknown = set(self.loop_limits) - LOOP_NAMES
        missing = LOOP_NAMES - set(self.loop_limits)
        if unknown:
            raise ValidationError(
                f"loop_limits has unknown loop names: {sorted(unknown)}"
            )
        if missing:
            raise ValidationError(
                f"loop_limits is missing loop names: {sorted(missing)}"
            )
        normalized: dict[str, int] = {}
        for name, limit in self.loop_limits.items():
            normalized[name] = _require_int(
                limit, f"loop_limits[{name!r}]", minimum=1
            )
        object.__setattr__(self, "loop_limits", normalized)


@dataclass(frozen=True)
class CreateRunRequest:
    learner_id: str
    goal_id: str
    run_id: Optional[str] = None
    config: Optional[WorkflowConfig] = None

    def __post_init__(self) -> None:
        _require_non_empty_str(self.learner_id, "learner_id")
        _require_non_empty_str(self.goal_id, "goal_id")
        _require_optional_str(self.run_id, "run_id")
        if self.config is not None and not isinstance(self.config, WorkflowConfig):
            raise ValidationError("config must be a WorkflowConfig or None")


# ---------------------------------------------------------------------------
# Stage / loop / event models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StageError:
    code: str
    message: str
    retryable: bool = True

    def __post_init__(self) -> None:
        _require_non_empty_str(self.code, "error.code")
        _require_non_empty_str(self.message, "error.message")
        _require_bool(self.retryable, "error.retryable")


@dataclass
class StageAttempt:
    attempt: int
    started_at: str
    finished_at: Optional[str] = None
    outcome: Optional[AttemptOutcome] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None

    def __post_init__(self) -> None:
        _require_int(self.attempt, "attempt", minimum=1)
        _require_non_empty_str(self.started_at, "started_at")
        _require_optional_str(self.finished_at, "finished_at")
        if self.outcome is not None and self.outcome not in ATTEMPT_OUTCOMES:
            raise ValidationError("outcome must be 'succeeded', 'failed', or None")
        _require_optional_str(self.error_code, "error_code")
        _require_optional_str(self.error_message, "error_message")


@dataclass
class LoopState:
    loop_name: LoopName
    iteration: int
    max_iterations: int
    active: bool = False
    exit_reason: Optional[str] = None

    def __post_init__(self) -> None:
        _require_loop_name(self.loop_name, "loop_name")
        _require_int(self.iteration, "iteration", minimum=0)
        _require_int(self.max_iterations, "max_iterations", minimum=1)
        if self.iteration > self.max_iterations:
            raise ValidationError("iteration must not exceed max_iterations")
        _require_bool(self.active, "active")
        _require_optional_str(self.exit_reason, "exit_reason")


@dataclass(frozen=True)
class LoopDecision:
    loop_name: LoopName
    iteration: int
    max_iterations: int
    should_continue: bool
    exit_reason: Optional[str] = None

    def __post_init__(self) -> None:
        _require_loop_name(self.loop_name, "loop_name")
        _require_int(self.iteration, "iteration", minimum=0)
        _require_int(self.max_iterations, "max_iterations", minimum=1)
        _require_bool(self.should_continue, "should_continue")
        _require_optional_str(self.exit_reason, "exit_reason")


@dataclass(frozen=True)
class WorkflowEvent:
    sequence: int
    event_type: EventType
    stage_id: Optional[StageId] = None
    loop_name: Optional[LoopName] = None
    payload: dict = field(default_factory=dict)
    at: str = ""

    def __post_init__(self) -> None:
        _require_int(self.sequence, "sequence", minimum=1)
        if self.event_type not in EVENT_TYPES:
            raise ValidationError("event_type must be a known event type")
        _require_optional_stage(self.stage_id, "stage_id")
        if self.loop_name is not None:
            _require_loop_name(self.loop_name, "loop_name")
        if not isinstance(self.payload, dict):
            raise ValidationError("payload must be a dict")
        try:
            json.dumps(self.payload, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"payload must be JSON-serializable: {exc}") from exc
        if self.at is not None and not isinstance(self.at, str):
            raise ValidationError("at must be a string")


@dataclass
class WorkflowRun:
    run_id: str
    learner_id: str
    goal_id: str
    status: RunStatus
    current_stage: Optional[StageId]
    config: WorkflowConfig
    version: int
    transition_count: int
    completed_stages: list[StageId] = field(default_factory=list)
    stage_attempts: dict[str, list[StageAttempt]] = field(default_factory=dict)
    loops: dict[str, LoopState] = field(default_factory=dict)
    artifacts: dict[str, dict[str, str]] = field(default_factory=dict)
    events: list[WorkflowEvent] = field(default_factory=list)
    failure_reason: Optional[str] = None
    failed_stage: Optional[StageId] = None
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        _require_non_empty_str(self.run_id, "run_id")
        _require_non_empty_str(self.learner_id, "learner_id")
        _require_non_empty_str(self.goal_id, "goal_id")
        _require_status(self.status, "status")
        _require_optional_stage(self.current_stage, "current_stage")
        if not isinstance(self.config, WorkflowConfig):
            raise ValidationError("config must be a WorkflowConfig")
        _require_int(self.version, "version", minimum=1)
        _require_int(self.transition_count, "transition_count", minimum=0)

        if not isinstance(self.completed_stages, list):
            raise ValidationError("completed_stages must be a list")
        normalized_stages: list[str] = []
        for stage in self.completed_stages:
            normalized_stages.append(_require_stage(stage, "completed_stages[]"))
        if len(set(normalized_stages)) != len(normalized_stages):
            raise ValidationError("completed_stages must not contain duplicates")
        expected_prefix = list(STAGE_ORDER[: len(normalized_stages)])
        if normalized_stages != expected_prefix:
            raise ValidationError(
                "completed_stages must be a prefix of the stage order"
            )

        if self.status == "completed":
            if self.current_stage is not None:
                raise ValidationError(
                    "completed runs must not have a current_stage"
                )
            if normalized_stages != list(STAGE_ORDER):
                raise ValidationError(
                    "completed runs must have completed every stage"
                )
        elif self.current_stage is None:
            raise ValidationError(
                "non-completed runs must have a current_stage"
            )

        if not isinstance(self.stage_attempts, dict):
            raise ValidationError("stage_attempts must be a dict")
        normalized_attempts: dict[str, list[StageAttempt]] = {}
        for stage, attempts in self.stage_attempts.items():
            _require_stage(stage, "stage_attempts key")
            if not isinstance(attempts, list):
                raise ValidationError(
                    f"stage_attempts[{stage!r}] must be a list"
                )
            for index, attempt in enumerate(attempts, start=1):
                if not isinstance(attempt, StageAttempt):
                    raise ValidationError(
                        f"stage_attempts[{stage!r}] entries must be StageAttempt"
                    )
                if attempt.attempt != index:
                    raise ValidationError(
                        f"stage_attempts[{stage!r}] must be numbered 1..n"
                    )
            normalized_attempts[stage] = list(attempts)

        if not isinstance(self.loops, dict):
            raise ValidationError("loops must be a dict")
        normalized_loops: dict[str, LoopState] = {}
        for name, state in self.loops.items():
            _require_loop_name(name, "loops key")
            if not isinstance(state, LoopState):
                raise ValidationError(f"loops[{name!r}] must be a LoopState")
            if state.loop_name != name:
                raise ValidationError(
                    f"loops[{name!r}].loop_name must match its key"
                )
            normalized_loops[name] = state

        if not isinstance(self.artifacts, dict):
            raise ValidationError("artifacts must be a dict")
        normalized_artifacts: dict[str, dict[str, str]] = {}
        for stage, artifact_map in self.artifacts.items():
            _require_stage(stage, "artifacts key")
            normalized_artifacts[stage] = _require_artifact_map(
                artifact_map, f"artifacts[{stage!r}]"
            )

        if not isinstance(self.events, list):
            raise ValidationError("events must be a list")
        previous_sequence = 0
        for event in self.events:
            if not isinstance(event, WorkflowEvent):
                raise ValidationError("events entries must be WorkflowEvent")
            if event.sequence <= previous_sequence:
                raise ValidationError(
                    "event sequences must be strictly increasing"
                )
            previous_sequence = event.sequence

        _require_optional_str(self.failure_reason, "failure_reason")
        _require_optional_stage(self.failed_stage, "failed_stage")
        if not isinstance(self.created_at, str) or not isinstance(
            self.updated_at, str
        ):
            raise ValidationError("created_at and updated_at must be strings")

        # Store normalized copies so callers cannot alias the input containers.
        self.completed_stages = normalized_stages  # type: ignore[assignment]
        self.stage_attempts = normalized_attempts
        self.loops = normalized_loops
        self.artifacts = normalized_artifacts


# ---------------------------------------------------------------------------
# Stage handler contract
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StageContext:
    run_id: str
    learner_id: str
    goal_id: str
    stage_id: StageId
    artifacts: dict[str, dict[str, str]] = field(default_factory=dict)
    attempt: int = 1

    def __post_init__(self) -> None:
        _require_non_empty_str(self.run_id, "run_id")
        _require_non_empty_str(self.learner_id, "learner_id")
        _require_non_empty_str(self.goal_id, "goal_id")
        _require_stage(self.stage_id, "stage_id")
        _require_int(self.attempt, "attempt", minimum=1)
        if not isinstance(self.artifacts, dict):
            raise ValidationError("artifacts must be a dict")
        for stage, artifact_map in self.artifacts.items():
            _require_stage(stage, "artifacts key")
            _require_artifact_map(artifact_map, f"artifacts[{stage!r}]")


@dataclass(frozen=True)
class LoopControl:
    loop_name: LoopName
    continue_loop: bool
    exit_reason: Optional[str] = None

    def __post_init__(self) -> None:
        _require_loop_name(self.loop_name, "loop_name")
        _require_bool(self.continue_loop, "continue_loop")
        _require_optional_str(self.exit_reason, "exit_reason")


@dataclass(frozen=True)
class StageResult:
    outcome: StageOutcome
    artifacts: dict[str, str] = field(default_factory=dict)
    error: Optional[StageError] = None
    loop: Optional[LoopControl] = None

    def __post_init__(self) -> None:
        if self.outcome not in ("succeeded", "failed"):
            raise ValidationError("outcome must be 'succeeded' or 'failed'")
        _require_artifact_map(self.artifacts, "artifacts")
        if self.outcome == "failed" and self.error is None:
            raise ValidationError("failed StageResult requires an error")
        if self.outcome == "succeeded" and self.error is not None:
            raise ValidationError("succeeded StageResult must not carry an error")
        if self.loop is not None and not isinstance(self.loop, LoopControl):
            raise ValidationError("loop must be a LoopControl or None")


class StageHandler(Protocol):
    def __call__(self, context: StageContext) -> StageResult: ...


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

_CONFIG_KEYS = {"max_stage_retries", "max_transitions", "loop_limits"}
_ATTEMPT_KEYS = {
    "attempt",
    "started_at",
    "finished_at",
    "outcome",
    "error_code",
    "error_message",
}
_LOOP_KEYS = {"loop_name", "iteration", "max_iterations", "active", "exit_reason"}
_EVENT_KEYS = {"sequence", "event_type", "stage_id", "loop_name", "payload", "at"}
_RUN_KEYS = {
    "schema_version",
    "run_id",
    "learner_id",
    "goal_id",
    "status",
    "current_stage",
    "config",
    "version",
    "transition_count",
    "completed_stages",
    "stage_attempts",
    "loops",
    "artifacts",
    "events",
    "failure_reason",
    "failed_stage",
    "created_at",
    "updated_at",
}


def config_to_dict(config: WorkflowConfig) -> dict:
    return {
        "max_stage_retries": config.max_stage_retries,
        "max_transitions": config.max_transitions,
        "loop_limits": dict(config.loop_limits),
    }


def config_from_dict(data: dict) -> WorkflowConfig:
    data = _reject_unknown_keys(data, _CONFIG_KEYS, "config")
    return WorkflowConfig(
        max_stage_retries=data.get("max_stage_retries", 2),
        max_transitions=data.get("max_transitions", 50),
        loop_limits=data.get("loop_limits", dict(DEFAULT_LOOP_LIMITS)),
    )


def attempt_to_dict(attempt: StageAttempt) -> dict:
    return {
        "attempt": attempt.attempt,
        "started_at": attempt.started_at,
        "finished_at": attempt.finished_at,
        "outcome": attempt.outcome,
        "error_code": attempt.error_code,
        "error_message": attempt.error_message,
    }


def attempt_from_dict(data: dict) -> StageAttempt:
    data = _reject_unknown_keys(data, _ATTEMPT_KEYS, "stage_attempt")
    return StageAttempt(
        attempt=_require_key(data, "attempt", "stage_attempt"),
        started_at=_require_key(data, "started_at", "stage_attempt"),
        finished_at=data.get("finished_at"),
        outcome=data.get("outcome"),
        error_code=data.get("error_code"),
        error_message=data.get("error_message"),
    )


def loop_state_to_dict(state: LoopState) -> dict:
    return {
        "loop_name": state.loop_name,
        "iteration": state.iteration,
        "max_iterations": state.max_iterations,
        "active": state.active,
        "exit_reason": state.exit_reason,
    }


def loop_state_from_dict(data: dict) -> LoopState:
    data = _reject_unknown_keys(data, _LOOP_KEYS, "loop_state")
    return LoopState(
        loop_name=_require_key(data, "loop_name", "loop_state"),
        iteration=_require_key(data, "iteration", "loop_state"),
        max_iterations=_require_key(data, "max_iterations", "loop_state"),
        active=data.get("active", False),
        exit_reason=data.get("exit_reason"),
    )


def event_to_dict(event: WorkflowEvent) -> dict:
    return {
        "sequence": event.sequence,
        "event_type": event.event_type,
        "stage_id": event.stage_id,
        "loop_name": event.loop_name,
        "payload": dict(event.payload),
        "at": event.at,
    }


def event_from_dict(data: dict) -> WorkflowEvent:
    data = _reject_unknown_keys(data, _EVENT_KEYS, "event")
    return WorkflowEvent(
        sequence=_require_key(data, "sequence", "event"),
        event_type=_require_key(data, "event_type", "event"),
        stage_id=data.get("stage_id"),
        loop_name=data.get("loop_name"),
        payload=data.get("payload", {}),
        at=data.get("at", ""),
    )


def run_to_dict(run: WorkflowRun) -> dict:
    """Serialize a run to a JSON-safe dict carrying the schema version."""
    return {
        "schema_version": WORKFLOW_SCHEMA_VERSION,
        "run_id": run.run_id,
        "learner_id": run.learner_id,
        "goal_id": run.goal_id,
        "status": run.status,
        "current_stage": run.current_stage,
        "config": config_to_dict(run.config),
        "version": run.version,
        "transition_count": run.transition_count,
        "completed_stages": list(run.completed_stages),
        "stage_attempts": {
            stage: [attempt_to_dict(item) for item in attempts]
            for stage, attempts in run.stage_attempts.items()
        },
        "loops": {
            name: loop_state_to_dict(state) for name, state in run.loops.items()
        },
        "artifacts": {
            stage: dict(artifact_map)
            for stage, artifact_map in run.artifacts.items()
        },
        "events": [event_to_dict(event) for event in run.events],
        "failure_reason": run.failure_reason,
        "failed_stage": run.failed_stage,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
    }


def run_from_dict(data: dict) -> WorkflowRun:
    """Deserialize and validate a run, rejecting unknown schema keys."""
    data = _reject_unknown_keys(data, _RUN_KEYS, "run")
    schema_version = _require_key(data, "schema_version", "run")
    if schema_version != WORKFLOW_SCHEMA_VERSION:
        raise ValidationError(
            f"Unsupported schema_version {schema_version!r}; "
            f"expected {WORKFLOW_SCHEMA_VERSION!r}"
        )
    stage_attempts_data = data.get("stage_attempts", {})
    loops_data = data.get("loops", {})
    artifacts_data = data.get("artifacts", {})
    events_data = data.get("events", [])
    for name in ("stage_attempts", "loops", "artifacts"):
        if not isinstance(data.get(name, {}), dict):
            raise ValidationError(f"{name} must be a dict")
    if not isinstance(events_data, list):
        raise ValidationError("events must be a list")
    return WorkflowRun(
        run_id=_require_key(data, "run_id", "run"),
        learner_id=_require_key(data, "learner_id", "run"),
        goal_id=_require_key(data, "goal_id", "run"),
        status=_require_key(data, "status", "run"),
        current_stage=data.get("current_stage"),
        config=config_from_dict(data.get("config", {})),
        version=data.get("version", 1),
        transition_count=data.get("transition_count", 0),
        completed_stages=data.get("completed_stages", []),
        stage_attempts={
            stage: [attempt_from_dict(item) for item in attempts]
            for stage, attempts in stage_attempts_data.items()
        },
        loops={
            name: loop_state_from_dict(state)
            for name, state in loops_data.items()
        },
        artifacts={
            stage: dict(artifact_map)
            for stage, artifact_map in artifacts_data.items()
        },
        events=[event_from_dict(item) for item in events_data],
        failure_reason=data.get("failure_reason"),
        failed_stage=data.get("failed_stage"),
        created_at=data.get("created_at", ""),
        updated_at=data.get("updated_at", ""),
    )
