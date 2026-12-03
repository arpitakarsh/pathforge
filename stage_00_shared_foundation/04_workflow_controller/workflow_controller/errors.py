"""Typed domain errors for the deterministic workflow controller.

Every error raised by this package derives from :class:`WorkflowError` so callers
can catch the whole family without importing implementation modules. None of the
errors imply HTTP status; a future HTTP wrapper maps them explicitly.
"""

from __future__ import annotations


class WorkflowError(Exception):
    """Base class for all workflow controller errors."""


class ValidationError(WorkflowError):
    """Invalid request, configuration, model, or serialized state payload."""


class InvalidTransitionError(WorkflowError):
    """A forward stage handoff is not allowed by the transition table."""

    def __init__(self, from_stage: str, to_stage: str) -> None:
        self.from_stage = from_stage
        self.to_stage = to_stage
        super().__init__(f"Invalid stage transition: {from_stage!r} -> {to_stage!r}")


class InvalidStateError(WorkflowError):
    """The run or loop is not in a state that permits the requested operation."""


class LoopLimitExceededError(WorkflowError):
    """A feedback loop exceeded its configured max-iteration guard."""

    def __init__(self, loop_name: str, max_iterations: int) -> None:
        self.loop_name = loop_name
        self.max_iterations = max_iterations
        super().__init__(
            f"Loop {loop_name!r} exceeded max_iterations={max_iterations}"
        )


class TransitionLimitExceededError(WorkflowError):
    """The global stage-transition guard was exceeded."""

    def __init__(self, max_transitions: int) -> None:
        self.max_transitions = max_transitions
        super().__init__(
            f"Transition limit exceeded: max_transitions={max_transitions}"
        )


class StageRetryExhaustedError(WorkflowError):
    """A stage handler failed and the retry budget is exhausted."""

    def __init__(self, stage_id: str, attempts: int) -> None:
        self.stage_id = stage_id
        self.attempts = attempts
        super().__init__(
            f"Stage {stage_id!r} retries exhausted after {attempts} attempt(s)"
        )


class StageExecutionError(WorkflowError):
    """A stage handler raised a non-retryable or unexpected error."""

    def __init__(self, stage_id: str, cause: object) -> None:
        self.stage_id = stage_id
        self.cause = cause
        super().__init__(f"Stage {stage_id!r} execution failed: {cause}")


class RunNotFoundError(WorkflowError):
    """No workflow run exists for the given id."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        super().__init__(f"Workflow run not found: {run_id!r}")


class RunAlreadyExistsError(WorkflowError):
    """A workflow run with the given id already exists."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        super().__init__(f"Workflow run already exists: {run_id!r}")


class StateConflictError(WorkflowError):
    """Optimistic-concurrency conflict when persisting run state."""

    def __init__(self, run_id: str, expected_version: int) -> None:
        self.run_id = run_id
        self.expected_version = expected_version
        super().__init__(
            f"State conflict for run {run_id!r} at version {expected_version}"
        )


class PersistenceError(WorkflowError):
    """The state store failed to read or write run state."""
