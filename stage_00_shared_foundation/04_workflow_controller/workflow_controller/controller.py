"""Deterministic pipeline state machine for PATHFORGE stage 00.

The controller owns stage transitions, bounded stage retries, pause/resume, and
feedback-loop routing. It performs no LLM calls, no database access, and no
graph/mastery/scheduling math. All state is saved through ``WorkflowStateStore``.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from .constants import (
    AUTO_EXIT_ON_STAGE_COMPLETE,
    EXPLICIT_EXIT_REQUIRED,
    STAGE_IDS,
    STAGE_ORDER,
    STAGE_TRANSITIONS,
    LoopName,
    RunStatus,
    StageId,
)
from .errors import (
    InvalidStateError,
    LoopLimitExceededError,
    RunAlreadyExistsError,
    StageExecutionError,
    StageRetryExhaustedError,
    TransitionLimitExceededError,
    ValidationError,
)
from .models import (
    CreateRunRequest,
    LoopDecision,
    StageAttempt,
    StageContext,
    StageError,
    StageHandler,
    StageResult,
    WorkflowConfig,
    WorkflowEvent,
    WorkflowRun,
)
from .store import InMemoryWorkflowStateStore, WorkflowStateStore
from .transitions import assert_loop_allowed, initial_loop_states


def utc_now() -> datetime:
    """Production clock: timezone-aware UTC."""
    return datetime.now(timezone.utc)


def default_id() -> str:
    """Production id factory: UUID4 string."""
    return str(uuid.uuid4())


def _to_iso(value: datetime) -> str:
    if not isinstance(value, datetime):
        raise ValidationError("clock must return a datetime")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_artifacts(artifacts: object) -> dict[str, str]:
    if not isinstance(artifacts, dict):
        raise ValidationError("artifacts must be a dict[str, str]")
    normalized: dict[str, str] = {}
    for key, value in artifacts.items():
        if not isinstance(key, str) or not key.strip():
            raise ValidationError("artifact kind must be a non-empty string")
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                f"artifact id for {key!r} must be a non-empty string"
            )
        normalized[key] = value
    return normalized


class WorkflowController:
    """Explicit, deterministic stage machine with loop guards."""

    def __init__(
        self,
        store: WorkflowStateStore | None = None,
        *,
        clock: Callable[[], datetime] = utc_now,
        id_factory: Callable[[], str] = default_id,
    ) -> None:
        if store is None:
            store = InMemoryWorkflowStateStore()
        if not callable(clock):
            raise ValidationError("clock must be callable")
        if not callable(id_factory):
            raise ValidationError("id_factory must be callable")
        for method in ("save", "load", "exists", "delete", "list_ids"):
            if not callable(getattr(store, method, None)):
                raise ValidationError(
                    f"store must implement {method}(); got {type(store).__name__}"
                )
        self._store = store
        self._clock = clock
        self._id_factory = id_factory

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _now_iso(self) -> str:
        return _to_iso(self._clock())

    def _load(self, run_id: str) -> WorkflowRun:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("run_id must be a non-empty string")
        return self._store.load(run_id)

    def _append_event(
        self,
        run: WorkflowRun,
        event_type: str,
        *,
        stage_id: Optional[StageId] = None,
        loop_name: Optional[LoopName] = None,
        payload: Optional[dict] = None,
    ) -> None:
        sequence = run.events[-1].sequence + 1 if run.events else 1
        run.events.append(
            WorkflowEvent(
                sequence=sequence,
                event_type=event_type,
                stage_id=stage_id,
                loop_name=loop_name,
                payload=payload or {},
                at=self._now_iso(),
            )
        )

    def _commit(self, run: WorkflowRun) -> WorkflowRun:
        """Increment version, stamp the clock, persist, and return the run."""
        run.version += 1
        run.updated_at = self._now_iso()
        self._store.save(run)
        return run

    def _require_not_terminal(self, run: WorkflowRun) -> None:
        if run.status in ("completed", "failed"):
            raise InvalidStateError(
                f"run {run.run_id!r} is terminal (status={run.status!r})"
            )

    def _require_current_stage(self, run: WorkflowRun, stage_id: str) -> None:
        if not isinstance(stage_id, str) or stage_id not in STAGE_IDS:
            raise ValidationError(f"unknown stage id: {stage_id!r}")
        if run.current_stage != stage_id:
            raise InvalidStateError(
                f"run {run.run_id!r} current_stage is {run.current_stage!r}, "
                f"not {stage_id!r}"
            )

    def _in_flight_attempt(
        self, run: WorkflowRun, stage_id: str
    ) -> StageAttempt:
        attempts = run.stage_attempts.get(stage_id, [])
        if not attempts:
            raise InvalidStateError(
                f"stage {stage_id!r} has not been started for run {run.run_id!r}"
            )
        attempt = attempts[-1]
        if attempt.outcome is not None:
            raise InvalidStateError(
                f"stage {stage_id!r} has no in-flight attempt "
                f"(last outcome={attempt.outcome!r})"
            )
        return attempt

    def _require_running(self, run: WorkflowRun, operation: str) -> None:
        if run.status != "running":
            raise InvalidStateError(
                f"cannot {operation} on run {run.run_id!r} with "
                f"status {run.status!r}"
            )

    def _abandon_in_flight(self, run: WorkflowRun) -> None:
        now = self._now_iso()
        for attempts in run.stage_attempts.values():
            if not attempts:
                continue
            attempt = attempts[-1]
            if attempt.outcome is None:
                attempt.outcome = "failed"
                attempt.finished_at = now
                attempt.error_code = "ABANDONED_BY_LOOP"
                attempt.error_message = "Stage abandoned by loop request"

    def _invalidate_from(self, run: WorkflowRun, stage_id: StageId) -> list[str]:
        start = STAGE_ORDER.index(stage_id)
        invalidated = [
            stage for stage in STAGE_ORDER[start:] if stage in run.artifacts
        ]
        for stage in STAGE_ORDER[start:]:
            run.artifacts.pop(stage, None)
        run.completed_stages = run.completed_stages[:start]
        return invalidated

    def _guard_request_transition(
        self, run: WorkflowRun, stage_id: StageId
    ) -> None:
        if run.transition_count + 1 > run.config.max_transitions:
            run.status = "failed"
            run.failed_stage = stage_id
            run.failure_reason = (
                f"transition_limit:{run.config.max_transitions}"
            )
            self._append_event(
                run,
                "run_failed",
                stage_id=stage_id,
                payload={"reason": run.failure_reason},
            )
            self._commit(run)
            raise TransitionLimitExceededError(run.config.max_transitions)

    def _fail_loop_limit(
        self,
        run: WorkflowRun,
        loop_name: LoopName,
        stage_id: StageId,
        next_iteration: int,
    ) -> None:
        state = run.loops[loop_name]
        state.active = False
        state.exit_reason = "max_iterations"
        run.status = "failed"
        run.failed_stage = stage_id
        run.failure_reason = f"loop_limit:{loop_name}"
        self._append_event(
            run,
            "loop_limit_exceeded",
            stage_id=stage_id,
            loop_name=loop_name,
            payload={
                "iteration": next_iteration,
                "max_iterations": state.max_iterations,
            },
        )
        self._append_event(
            run,
            "run_failed",
            stage_id=stage_id,
            payload={"reason": run.failure_reason},
        )
        self._commit(run)
        raise LoopLimitExceededError(loop_name, state.max_iterations)

    def _loop_state(self, run: WorkflowRun, loop_name: LoopName):
        state = run.loops.get(loop_name)
        if state is None:
            raise InvalidStateError(
                f"run {run.run_id!r} has no loop state for {loop_name!r}"
            )
        return state

    # ------------------------------------------------------------------
    # Run lifecycle
    # ------------------------------------------------------------------

    def create_run(self, request: CreateRunRequest) -> WorkflowRun:
        if not isinstance(request, CreateRunRequest):
            raise ValidationError("request must be a CreateRunRequest")
        run_id = request.run_id or self._id_factory()
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("id_factory must return a non-empty string")
        if self._store.exists(run_id):
            raise RunAlreadyExistsError(run_id)
        config = request.config or WorkflowConfig()
        now = self._now_iso()
        run = WorkflowRun(
            run_id=run_id,
            learner_id=request.learner_id,
            goal_id=request.goal_id,
            status="pending",
            current_stage="ingestion",
            config=config,
            version=1,
            transition_count=0,
            completed_stages=[],
            stage_attempts={},
            loops=initial_loop_states(config),
            artifacts={},
            events=[],
            created_at=now,
            updated_at=now,
        )
        self._append_event(run, "run_created", stage_id="ingestion")
        self._store.save(run)
        return run

    def get_run(self, run_id: str) -> WorkflowRun:
        return self._load(run_id)

    def list_runs(
        self, *, status: Optional[RunStatus] = None
    ) -> list[WorkflowRun]:
        if status is not None and status not in (
            "pending",
            "running",
            "paused",
            "completed",
            "failed",
        ):
            raise ValidationError(f"unknown run status: {status!r}")
        runs = [self._store.load(run_id) for run_id in self._store.list_ids()]
        if status is not None:
            runs = [run for run in runs if run.status == status]
        return sorted(runs, key=lambda run: run.run_id)

    def pause_run(self, run_id: str, reason: Optional[str] = None) -> WorkflowRun:
        run = self._load(run_id)
        if run.status not in ("pending", "running"):
            raise InvalidStateError(
                f"cannot pause run {run_id!r} with status {run.status!r}"
            )
        if reason is not None and (
            not isinstance(reason, str) or not reason.strip()
        ):
            raise ValidationError("reason must be a non-empty string or None")
        run.status = "paused"
        payload = {"reason": reason} if reason is not None else {}
        self._append_event(
            run, "run_paused", stage_id=run.current_stage, payload=payload
        )
        return self._commit(run)

    def resume_run(self, run_id: str) -> WorkflowRun:
        run = self._load(run_id)
        if run.status != "paused":
            raise InvalidStateError(
                f"cannot resume run {run_id!r} with status {run.status!r}"
            )
        run.status = "running"
        self._append_event(run, "run_resumed", stage_id=run.current_stage)
        return self._commit(run)

    # ------------------------------------------------------------------
    # Stage lifecycle
    # ------------------------------------------------------------------

    def start_stage(self, run_id: str, stage_id: StageId) -> WorkflowRun:
        run = self._load(run_id)
        self._require_not_terminal(run)
        if run.status not in ("pending", "running"):
            raise InvalidStateError(
                f"cannot start stage on run {run_id!r} with status {run.status!r}"
            )
        self._require_current_stage(run, stage_id)
        attempts = run.stage_attempts.setdefault(stage_id, [])
        if attempts and attempts[-1].outcome is None:
            raise InvalidStateError(
                f"stage {stage_id!r} is already in flight for run {run_id!r}"
            )
        attempt = StageAttempt(
            attempt=len(attempts) + 1, started_at=self._now_iso()
        )
        attempts.append(attempt)
        run.status = "running"
        self._append_event(
            run,
            "stage_started",
            stage_id=stage_id,
            payload={"attempt": attempt.attempt},
        )
        return self._commit(run)

    def complete_stage(
        self,
        run_id: str,
        stage_id: StageId,
        artifacts: Optional[dict[str, str]] = None,
    ) -> WorkflowRun:
        run = self._load(run_id)
        if run.status != "running":
            raise InvalidStateError(
                f"cannot complete stage on run {run_id!r} with "
                f"status {run.status!r}"
            )
        self._require_current_stage(run, stage_id)
        attempt = self._in_flight_attempt(run, stage_id)

        for name in EXPLICIT_EXIT_REQUIRED:
            state = run.loops.get(name)
            if state is not None and state.active:
                raise InvalidStateError(
                    f"loop {name!r} is still active; exit it before "
                    f"completing stage {stage_id!r}"
                )
        for name in AUTO_EXIT_ON_STAGE_COMPLETE:
            state = run.loops.get(name)
            if state is not None and state.active:
                state.active = False
                state.exit_reason = "stage_completed"
                self._append_event(
                    run,
                    "loop_exited",
                    stage_id=stage_id,
                    loop_name=name,
                    payload={
                        "iteration": state.iteration,
                        "exit_reason": "stage_completed",
                    },
                )

        now = self._now_iso()
        if run.transition_count + 1 > run.config.max_transitions:
            attempt.outcome = "failed"
            attempt.finished_at = now
            attempt.error_code = "TRANSITION_LIMIT"
            attempt.error_message = (
                "Transition limit exceeded before stage completion"
            )
            run.status = "failed"
            run.failed_stage = stage_id
            run.failure_reason = (
                f"transition_limit:{run.config.max_transitions}"
            )
            self._append_event(
                run,
                "run_failed",
                stage_id=stage_id,
                payload={
                    "reason": run.failure_reason,
                    "max_transitions": run.config.max_transitions,
                },
            )
            self._commit(run)
            raise TransitionLimitExceededError(run.config.max_transitions)

        normalized = (
            _validate_artifacts(artifacts) if artifacts is not None else {}
        )
        attempt.outcome = "succeeded"
        attempt.finished_at = now
        if normalized:
            run.artifacts.setdefault(stage_id, {}).update(normalized)
        self._append_event(
            run,
            "stage_succeeded",
            stage_id=stage_id,
            payload={"attempt": attempt.attempt},
        )
        self._append_event(run, "stage_completed", stage_id=stage_id)

        run.transition_count += 1
        run.completed_stages.append(stage_id)
        target = STAGE_TRANSITIONS[stage_id]
        if target is None:
            run.status = "completed"
            run.current_stage = None
            self._append_event(
                run,
                "transitioned",
                stage_id=stage_id,
                payload={"from": stage_id, "to": "completed"},
            )
            self._append_event(run, "run_completed", payload={"run_id": run_id})
        else:
            run.current_stage = target
            self._append_event(
                run,
                "transitioned",
                stage_id=stage_id,
                payload={"from": stage_id, "to": target},
            )
        return self._commit(run)

    def fail_stage(
        self, run_id: str, stage_id: StageId, error: StageError
    ) -> WorkflowRun:
        run = self._load(run_id)
        if run.status != "running":
            raise InvalidStateError(
                f"cannot fail stage on run {run_id!r} with status {run.status!r}"
            )
        self._require_current_stage(run, stage_id)
        if not isinstance(error, StageError):
            raise ValidationError("error must be a StageError")
        attempt = self._in_flight_attempt(run, stage_id)

        now = self._now_iso()
        attempt.outcome = "failed"
        attempt.finished_at = now
        attempt.error_code = error.code
        attempt.error_message = error.message
        failures = sum(
            1
            for item in run.stage_attempts.get(stage_id, [])
            if item.outcome == "failed"
        )
        will_retry = (
            error.retryable and failures <= run.config.max_stage_retries
        )
        self._append_event(
            run,
            "stage_failed",
            stage_id=stage_id,
            payload={
                "attempt": attempt.attempt,
                "code": error.code,
                "retryable": error.retryable,
                "will_retry": will_retry,
            },
        )
        if will_retry:
            self._append_event(
                run,
                "stage_retry_scheduled",
                stage_id=stage_id,
                payload={"attempt": attempt.attempt + 1},
            )
        else:
            run.status = "failed"
            run.failed_stage = stage_id
            run.failure_reason = f"{stage_id}:{error.code}"
            self._append_event(
                run,
                "run_failed",
                stage_id=stage_id,
                payload={"reason": run.failure_reason},
            )
        return self._commit(run)

    # ------------------------------------------------------------------
    # Loop routing
    # ------------------------------------------------------------------

    def start_loop(self, run_id: str, loop_name: LoopName) -> WorkflowRun:
        run = self._load(run_id)
        self._require_not_terminal(run)
        self._require_running(run, f"start loop {loop_name!r}")
        assert_loop_allowed(loop_name, run.current_stage)
        state = self._loop_state(run, loop_name)
        if state.active:
            return run
        state.active = True
        state.exit_reason = None
        self._append_event(
            run,
            "loop_started",
            stage_id=run.current_stage,
            loop_name=loop_name,
            payload={
                "iteration": state.iteration,
                "max_iterations": state.max_iterations,
            },
        )
        return self._commit(run)

    def advance_loop(
        self,
        run_id: str,
        loop_name: LoopName,
        continue_loop: bool,
        exit_reason: Optional[str] = None,
    ) -> LoopDecision:
        run = self._load(run_id)
        self._require_not_terminal(run)
        self._require_running(run, f"advance loop {loop_name!r}")
        stage_id = run.current_stage
        assert_loop_allowed(loop_name, stage_id)
        state = self._loop_state(run, loop_name)

        if not state.active:
            if state.exit_reason is not None or state.iteration > 0:
                raise InvalidStateError(
                    f"loop {loop_name!r} has exited; call start_loop() first"
                )
            state.active = True
            state.exit_reason = None
            self._append_event(
                run,
                "loop_started",
                stage_id=stage_id,
                loop_name=loop_name,
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                },
            )

        if continue_loop:
            next_iteration = state.iteration + 1
            if next_iteration > state.max_iterations:
                self._fail_loop_limit(
                    run, loop_name, stage_id, next_iteration
                )
            state.iteration = next_iteration
            self._append_event(
                run,
                "loop_iteration",
                stage_id=stage_id,
                loop_name=loop_name,
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                },
            )
            self._commit(run)
            return LoopDecision(
                loop_name=loop_name,
                iteration=state.iteration,
                max_iterations=state.max_iterations,
                should_continue=True,
            )

        state.active = False
        state.exit_reason = exit_reason or "condition_met"
        self._append_event(
            run,
            "loop_exited",
            stage_id=stage_id,
            loop_name=loop_name,
            payload={
                "iteration": state.iteration,
                "exit_reason": state.exit_reason,
            },
        )
        self._commit(run)
        return LoopDecision(
            loop_name=loop_name,
            iteration=state.iteration,
            max_iterations=state.max_iterations,
            should_continue=False,
            exit_reason=state.exit_reason,
        )

    def request_edit(self, run_id: str, stage_id: StageId) -> WorkflowRun:
        run = self._load(run_id)
        self._require_not_terminal(run)
        if run.status not in ("running", "paused"):
            raise InvalidStateError(
                f"cannot request edit on run {run_id!r} with "
                f"status {run.status!r}"
            )
        assert_loop_allowed("edit", stage_id, request=True)
        current_index = STAGE_ORDER.index(run.current_stage)
        target_index = STAGE_ORDER.index(stage_id)
        if target_index > current_index:
            raise InvalidStateError(
                f"cannot edit forward: current={run.current_stage!r}, "
                f"target={stage_id!r}"
            )
        state = self._loop_state(run, "edit")
        next_iteration = state.iteration + 1
        if next_iteration > state.max_iterations:
            self._fail_loop_limit(run, "edit", stage_id, next_iteration)

        self._guard_request_transition(run, stage_id)
        was_active = state.active
        invalidated = self._invalidate_from(run, stage_id)
        self._abandon_in_flight(run)
        run.current_stage = stage_id
        run.transition_count += 1
        state.iteration = next_iteration
        state.active = True
        state.exit_reason = None
        self._append_event(
            run,
            "artifacts_invalidated",
            stage_id=stage_id,
            payload={"invalidated_stages": invalidated},
        )
        if was_active:
            self._append_event(
                run,
                "loop_iteration",
                stage_id=stage_id,
                loop_name="edit",
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                },
            )
        else:
            self._append_event(
                run,
                "loop_started",
                stage_id=stage_id,
                loop_name="edit",
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                },
            )
        return self._commit(run)

    def request_replan(
        self, run_id: str, reason: str = "end_of_day"
    ) -> WorkflowRun:
        run = self._load(run_id)
        self._require_not_terminal(run)
        if run.status not in ("running", "paused"):
            raise InvalidStateError(
                f"cannot request replan on run {run_id!r} with "
                f"status {run.status!r}"
            )
        if run.current_stage != "learning_adaptation":
            raise InvalidStateError(
                f"replan can only be requested from 'learning_adaptation'; "
                f"current_stage={run.current_stage!r}"
            )
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError("reason must be a non-empty string")

        state = self._loop_state(run, "replan")
        next_iteration = state.iteration + 1
        if next_iteration > state.max_iterations:
            self._fail_loop_limit(
                run, "replan", "learning_adaptation", next_iteration
            )

        self._guard_request_transition(run, "study_planner")
        was_active = state.active
        invalidated = self._invalidate_from(run, "study_planner")
        self._abandon_in_flight(run)
        run.current_stage = "study_planner"
        run.transition_count += 1
        state.iteration = next_iteration
        state.active = True
        state.exit_reason = None
        self._append_event(
            run,
            "artifacts_invalidated",
            stage_id="study_planner",
            payload={
                "invalidated_stages": invalidated,
                "reason": reason,
            },
        )
        if was_active:
            self._append_event(
                run,
                "loop_iteration",
                stage_id="study_planner",
                loop_name="replan",
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                    "reason": reason,
                },
            )
        else:
            self._append_event(
                run,
                "loop_started",
                stage_id="study_planner",
                loop_name="replan",
                payload={
                    "iteration": state.iteration,
                    "max_iterations": state.max_iterations,
                    "reason": reason,
                },
            )
        return self._commit(run)

    # ------------------------------------------------------------------
    # Stage execution driver
    # ------------------------------------------------------------------

    def _build_context(
        self, run: WorkflowRun, stage_id: StageId, attempt: StageAttempt
    ) -> StageContext:
        return StageContext(
            run_id=run.run_id,
            learner_id=run.learner_id,
            goal_id=run.goal_id,
            stage_id=stage_id,
            artifacts={
                stage: dict(kinds) for stage, kinds in run.artifacts.items()
            },
            attempt=attempt.attempt,
        )

    def execute_stage(
        self,
        run_id: str,
        handler: StageHandler,
        *,
        stage_id: Optional[StageId] = None,
    ) -> WorkflowRun:
        """Start a stage, drive its handler, and record the outcome.

        Retryable failures are retried within ``config.max_stage_retries``;
        loop instructions from ``StageResult.loop`` are routed through
        :meth:`advance_loop` and re-invoke the handler without completing the
        stage. Terminal failure state is persisted before raising.
        """
        if not callable(handler):
            raise ValidationError("handler must be callable")
        run = self._load(run_id)
        self._require_not_terminal(run)
        target = run.current_stage if stage_id is None else stage_id
        if not isinstance(target, str) or target not in STAGE_IDS:
            raise ValidationError(f"unknown stage id: {target!r}")

        run = self.start_stage(run_id, target)
        collected: dict[str, str] = {}
        while True:
            attempt = self._in_flight_attempt(run, target)
            context = self._build_context(run, target, attempt)
            try:
                result = handler(context)
            except Exception as exc:  # handler failures follow the retry budget
                result = StageResult(
                    outcome="failed",
                    error=StageError(
                        code="HANDLER_EXCEPTION",
                        message=str(exc) or type(exc).__name__,
                        retryable=True,
                    ),
                )

            if not isinstance(result, StageResult):
                result = StageResult(
                    outcome="failed",
                    error=StageError(
                        code="INVALID_HANDLER_RESULT",
                        message=(
                            "StageHandler must return a StageResult, got "
                            f"{type(result).__name__}"
                        ),
                        retryable=False,
                    ),
                )

            if result.outcome == "failed":
                error = result.error
                if error is None:  # pragma: no cover - StageResult guards this
                    raise ValidationError("failed StageResult requires an error")
                run = self.fail_stage(run_id, target, error)
                if run.status == "failed":
                    attempts = len(run.stage_attempts.get(target, []))
                    if error.retryable:
                        raise StageRetryExhaustedError(target, attempts)
                    raise StageExecutionError(target, error)
                run = self.start_stage(run_id, target)
                continue

            collected.update(result.artifacts)

            if result.loop is not None:
                decision = self.advance_loop(
                    run_id,
                    result.loop.loop_name,
                    result.loop.continue_loop,
                    result.loop.exit_reason,
                )
                run = self._load(run_id)
                if decision.should_continue:
                    continue

            return self.complete_stage(run_id, target, collected)
