"""Part 3 tests: run lifecycle, stage lifecycle, retries, guards."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from workflow_controller.constants import STAGE_ORDER
from workflow_controller.controller import WorkflowController
from workflow_controller.errors import (
    InvalidStateError,
    RunAlreadyExistsError,
    RunNotFoundError,
    TransitionLimitExceededError,
    ValidationError,
)
from workflow_controller.models import (
    CreateRunRequest,
    StageError,
    WorkflowConfig,
)
from workflow_controller.store import InMemoryWorkflowStateStore

FIXED = datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc)


class StepClock:
    def __init__(self) -> None:
        self.current = FIXED

    def __call__(self) -> datetime:
        self.current = self.current + timedelta(seconds=1)
        return self.current


def make_controller(
    config: WorkflowConfig | None = None,
    store: InMemoryWorkflowStateStore | None = None,
    clock=None,
) -> WorkflowController:
    return WorkflowController(
        store=store,
        clock=clock or (lambda: FIXED),
        id_factory=lambda: "generated-run-id",
    )


def create(controller: WorkflowController, config: WorkflowConfig | None = None):
    return controller.create_run(
        CreateRunRequest(
            learner_id="learner-1",
            goal_id="goal-1",
            run_id="run-1",
            config=config,
        )
    )


def advance(controller: WorkflowController, stage: str):
    controller.start_stage("run-1", stage)
    return controller.complete_stage(
        "run-1", stage, {f"{stage}_artifact": f"id-{stage}"}
    )


def run_through(controller: WorkflowController, count: int) -> None:
    for stage in STAGE_ORDER[:count]:
        advance(controller, stage)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_full_forward_lifecycle() -> None:
    controller = make_controller()
    run = create(controller)
    assert run.status == "pending"
    assert run.current_stage == "ingestion"
    assert run.version == 1
    assert run.transition_count == 0

    for index, stage in enumerate(STAGE_ORDER):
        run = controller.start_stage("run-1", stage)
        assert run.status == "running"
        assert run.current_stage == stage

        run = controller.complete_stage(
            "run-1", stage, {f"{stage}_artifact": f"id-{stage}"}
        )
        assert run.completed_stages == list(STAGE_ORDER[: index + 1])
        assert run.transition_count == index + 1
        assert run.artifacts[stage] == {
            f"{stage}_artifact": f"id-{stage}"
        }
        if index < len(STAGE_ORDER) - 1:
            assert run.status == "running"
            assert run.current_stage == STAGE_ORDER[index + 1]

    assert run.status == "completed"
    assert run.current_stage is None
    assert run.completed_stages == list(STAGE_ORDER)
    assert run.transition_count == 5
    assert run.failure_reason is None
    assert run.failed_stage is None
    assert [event.sequence for event in run.events] == list(
        range(1, len(run.events) + 1)
    )
    assert run.events[-1].event_type == "run_completed"
    assert sum(1 for e in run.events if e.event_type == "stage_completed") == 5


def test_version_increments_once_per_mutation_and_timestamps_advance() -> None:
    clock = StepClock()
    controller = make_controller(clock=clock)
    run = create(controller)
    assert run.version == 1

    versions = [run.version]
    timestamps = [run.updated_at]
    for stage in STAGE_ORDER:
        run = controller.start_stage("run-1", stage)
        versions.append(run.version)
        timestamps.append(run.updated_at)
        run = controller.complete_stage("run-1", stage)
        versions.append(run.version)
        timestamps.append(run.updated_at)

    assert versions == list(range(1, 12))
    assert timestamps == sorted(timestamps)
    assert len(set(timestamps)) == len(timestamps)


def test_pause_and_resume_preserve_in_flight_attempt() -> None:
    controller = make_controller()
    create(controller)
    run = controller.start_stage("run-1", "ingestion")
    attempt = run.stage_attempts["ingestion"][-1]
    assert attempt.outcome is None

    run = controller.pause_run("run-1", reason="review")
    assert run.status == "paused"
    assert run.stage_attempts["ingestion"][-1].outcome is None
    assert run.events[-1].event_type == "run_paused"
    assert run.events[-1].payload == {"reason": "review"}

    run = controller.resume_run("run-1")
    assert run.status == "running"
    assert run.stage_attempts["ingestion"][-1].outcome is None
    assert run.events[-1].event_type == "run_resumed"

    run = controller.complete_stage("run-1", "ingestion")
    assert run.stage_attempts["ingestion"][-1].outcome == "succeeded"


def test_list_runs_filters_and_sorts() -> None:
    controller = make_controller()
    create(controller)
    run = controller.create_run(
        CreateRunRequest(learner_id="l2", goal_id="g2", run_id="run-0")
    )
    assert run.run_id == "run-0"

    all_runs = controller.list_runs()
    assert [item.run_id for item in all_runs] == ["run-0", "run-1"]
    assert [item.run_id for item in controller.list_runs(status="pending")] == [
        "run-0",
        "run-1",
    ]
    assert controller.list_runs(status="completed") == []


# ---------------------------------------------------------------------------
# Invalid input
# ---------------------------------------------------------------------------


def test_start_rejects_wrong_stage() -> None:
    controller = make_controller()
    create(controller)
    with pytest.raises(InvalidStateError):
        controller.start_stage("run-1", "knowledge_construction")


def test_start_rejects_duplicate_in_flight_stage() -> None:
    controller = make_controller()
    create(controller)
    controller.start_stage("run-1", "ingestion")
    with pytest.raises(InvalidStateError):
        controller.start_stage("run-1", "ingestion")


def test_complete_rejects_unstarted_or_wrong_stage() -> None:
    controller = make_controller()
    create(controller)
    with pytest.raises(InvalidStateError):
        controller.complete_stage("run-1", "ingestion")

    controller.start_stage("run-1", "ingestion")
    with pytest.raises(InvalidStateError):
        controller.complete_stage("run-1", "knowledge_construction")


def test_terminal_runs_reject_mutations() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 5)

    for operation in (
        lambda: controller.start_stage("run-1", "learning_adaptation"),
        lambda: controller.complete_stage("run-1", "learning_adaptation"),
        lambda: controller.pause_run("run-1"),
        lambda: controller.resume_run("run-1"),
    ):
        with pytest.raises(InvalidStateError):
            operation()


def test_invalid_pause_resume_and_unknown_status_filter() -> None:
    controller = make_controller()
    create(controller)
    with pytest.raises(InvalidStateError):
        controller.resume_run("run-1")

    controller.pause_run("run-1")
    with pytest.raises(InvalidStateError):
        controller.pause_run("run-1")

    with pytest.raises(ValidationError):
        controller.list_runs(status="exploded")


def test_duplicate_and_unknown_run_ids() -> None:
    controller = make_controller()
    create(controller)
    with pytest.raises(RunAlreadyExistsError):
        create(controller)

    with pytest.raises(RunNotFoundError):
        controller.get_run("missing")
    with pytest.raises(RunNotFoundError):
        controller.start_stage("missing", "ingestion")


def test_controller_rejects_invalid_dependencies() -> None:
    with pytest.raises(ValidationError):
        WorkflowController(clock="not-callable")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        WorkflowController(id_factory=42)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        WorkflowController(store=object())  # type: ignore[arg-type]
    controller = WorkflowController(store=InMemoryWorkflowStateStore())
    with pytest.raises(ValidationError):
        controller.create_run("not-a-request")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Retries and failure handling
# ---------------------------------------------------------------------------


def test_retryable_failure_then_success() -> None:
    controller = make_controller()
    create(controller)
    controller.start_stage("run-1", "ingestion")

    run = controller.fail_stage(
        "run-1",
        "ingestion",
        StageError(code="TEMPORARY", message="try again", retryable=True),
    )
    assert run.status == "running"
    assert run.stage_attempts["ingestion"][-1].outcome == "failed"
    assert run.events[-2].event_type == "stage_failed"
    assert run.events[-1].event_type == "stage_retry_scheduled"

    controller.start_stage("run-1", "ingestion")
    run = controller.complete_stage("run-1", "ingestion")

    attempts = run.stage_attempts["ingestion"]
    assert [attempt.attempt for attempt in attempts] == [1, 2]
    assert [attempt.outcome for attempt in attempts] == ["failed", "succeeded"]
    assert attempts[0].error_code == "TEMPORARY"
    assert run.current_stage == "knowledge_construction"


def test_retry_budget_exhaustion_fails_run_without_raising() -> None:
    config = WorkflowConfig(max_stage_retries=1)
    controller = make_controller(config=config)
    create(controller, config=config)
    controller.start_stage("run-1", "ingestion")

    run = controller.fail_stage(
        "run-1", "ingestion", StageError("TEMPORARY", "first")
    )
    assert run.status == "running"

    controller.start_stage("run-1", "ingestion")
    run = controller.fail_stage(
        "run-1", "ingestion", StageError("TEMPORARY", "second")
    )
    assert run.status == "failed"
    assert run.failed_stage == "ingestion"
    assert run.failure_reason == "ingestion:TEMPORARY"
    assert len(run.stage_attempts["ingestion"]) == 2
    assert run.events[-1].event_type == "run_failed"


def test_non_retryable_failure_fails_immediately() -> None:
    controller = make_controller()
    create(controller)
    controller.start_stage("run-1", "ingestion")
    run = controller.fail_stage(
        "run-1",
        "ingestion",
        StageError("FATAL", "cannot continue", retryable=False),
    )
    assert run.status == "failed"
    assert len(run.stage_attempts["ingestion"]) == 1
    assert run.events[-2].payload["will_retry"] is False


def test_failure_in_final_stage_ends_failed_not_completed() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 4)
    controller.start_stage("run-1", "learning_adaptation")
    run = controller.fail_stage(
        "run-1",
        "learning_adaptation",
        StageError("FATAL", "end of day failed", retryable=False),
    )
    assert run.status == "failed"
    assert run.failed_stage == "learning_adaptation"
    assert run.completed_stages == list(STAGE_ORDER[:4])


def test_transition_limit_marks_run_failed_before_raising() -> None:
    config = WorkflowConfig(max_transitions=3)
    controller = make_controller(config=config)
    create(controller, config=config)
    run_through(controller, 3)

    controller.start_stage("run-1", STAGE_ORDER[3])
    with pytest.raises(TransitionLimitExceededError) as excinfo:
        controller.complete_stage("run-1", STAGE_ORDER[3])
    assert excinfo.value.max_transitions == 3

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failure_reason == "transition_limit:3"
    assert run.failed_stage == STAGE_ORDER[3]
    assert run.completed_stages == list(STAGE_ORDER[:3])
    assert run.events[-1].event_type == "run_failed"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_completing_with_active_explicit_loop_is_rejected() -> None:
    store = InMemoryWorkflowStateStore()
    controller = make_controller(store=store)
    create(controller)
    run_through(controller, 4)
    controller.start_stage("run-1", "learning_adaptation")

    run = controller.get_run("run-1")
    run.loops["next_question"].active = True
    store.save(run)

    with pytest.raises(InvalidStateError):
        controller.complete_stage("run-1", "learning_adaptation")

    unchanged = controller.get_run("run-1")
    assert unchanged.status == "running"
    assert unchanged.stage_attempts["learning_adaptation"][-1].outcome is None


def test_persist_failure_does_not_commit_in_memory_change() -> None:
    class ExplodingStore(InMemoryWorkflowStateStore):
        def save(self, run):
            if run.version > 1:
                raise RuntimeError("disk full")
            super().save(run)

    store = ExplodingStore()
    controller = make_controller(store=store)
    create(controller)
    with pytest.raises(RuntimeError):
        controller.start_stage("run-1", "ingestion")
    assert controller.get_run("run-1").version == 1


def test_created_run_is_isolated_from_store_mutation() -> None:
    controller = make_controller()
    run = create(controller)
    run.events.clear()
    restored = controller.get_run("run-1")
    assert len(restored.events) == 1
    assert restored.events[0].event_type == "run_created"
