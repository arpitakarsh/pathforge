"""Part 4 tests: feedback loops, max-iteration guards, edit/replan routing."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from workflow_controller.constants import STAGE_ORDER
from workflow_controller.controller import WorkflowController
from workflow_controller.errors import (
    InvalidStateError,
    LoopLimitExceededError,
    ValidationError,
)
from workflow_controller.models import CreateRunRequest, WorkflowConfig
from workflow_controller.store import InMemoryWorkflowStateStore

FIXED = datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc)


def make_controller(
    config: WorkflowConfig | None = None,
    store: InMemoryWorkflowStateStore | None = None,
) -> WorkflowController:
    return WorkflowController(
        store=store,
        clock=lambda: FIXED,
        id_factory=lambda: "generated-run-id",
    )


def create(
    controller: WorkflowController, config: WorkflowConfig | None = None
):
    return controller.create_run(
        CreateRunRequest(
            learner_id="learner-1",
            goal_id="goal-1",
            run_id="run-1",
            config=config,
        )
    )


def run_through(controller: WorkflowController, count: int) -> None:
    for stage in STAGE_ORDER[:count]:
        controller.start_stage("run-1", stage)
        controller.complete_stage(
            "run-1", stage, {f"{stage}_artifact": f"id-{stage}"}
        )


# ---------------------------------------------------------------------------
# Happy path: next_question and adjust
# ---------------------------------------------------------------------------


def test_next_question_loop_iterates_then_advances() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)  # current stage: adaptive_assessment
    controller.start_stage("run-1", "adaptive_assessment")

    for expected in (1, 2, 3):
        decision = controller.advance_loop(
            "run-1", "next_question", continue_loop=True
        )
        assert decision.should_continue is True
        assert decision.iteration == expected

    decision = controller.advance_loop(
        "run-1", "next_question", continue_loop=False
    )
    assert decision.should_continue is False
    assert decision.exit_reason == "condition_met"

    run = controller.complete_stage("run-1", "adaptive_assessment")
    assert run.current_stage == "study_planner"
    assert run.loops["next_question"].active is False
    assert run.loops["next_question"].iteration == 3
    assert run.loops["next_question"].exit_reason == "condition_met"


def test_adjust_loop_iterates_then_advances() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 3)  # current stage: study_planner
    controller.start_stage("run-1", "study_planner")

    assert (
        controller.advance_loop("run-1", "adjust", True).iteration == 1
    )
    assert (
        controller.advance_loop("run-1", "adjust", True).iteration == 2
    )
    decision = controller.advance_loop(
        "run-1", "adjust", False, exit_reason="feasible"
    )
    assert decision.should_continue is False
    assert decision.exit_reason == "feasible"

    run = controller.complete_stage("run-1", "study_planner")
    assert run.current_stage == "learning_adaptation"
    assert run.loops["adjust"].active is False


def test_start_loop_is_idempotent_for_active_loop() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)
    controller.start_stage("run-1", "adaptive_assessment")

    first = controller.start_loop("run-1", "next_question")
    started_events = sum(
        1 for event in first.events if event.event_type == "loop_started"
    )
    version = first.version

    second = controller.start_loop("run-1", "next_question")
    assert second.version == version
    assert sum(
        1 for event in second.events if event.event_type == "loop_started"
    ) == started_events


# ---------------------------------------------------------------------------
# Happy path: edit and replan routing
# ---------------------------------------------------------------------------


def test_request_edit_at_stage_02_invalidates_downstream_and_preserves_01() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 4)  # all but learning_adaptation
    before = controller.get_run("run-1")
    assert list(before.artifacts) == list(STAGE_ORDER[:4])

    run = controller.request_edit("run-1", "knowledge_construction")
    assert run.current_stage == "knowledge_construction"
    assert run.completed_stages == ["ingestion"]
    assert run.artifacts == {"ingestion": {"ingestion_artifact": "id-ingestion"}}
    assert run.loops["edit"].active is True
    assert run.loops["edit"].iteration == 1
    assert run.transition_count == 5

    run = controller.start_stage("run-1", "knowledge_construction")
    run = controller.complete_stage(
        "run-1", "knowledge_construction", {"concept_graph": "graph-2"}
    )
    assert run.current_stage == "adaptive_assessment"
    assert run.loops["edit"].active is False
    assert run.loops["edit"].exit_reason == "stage_completed"
    assert run.completed_stages == ["ingestion", "knowledge_construction"]
    assert run.artifacts["knowledge_construction"] == {"concept_graph": "graph-2"}


def test_request_edit_at_stage_04_clears_only_04_downstream() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 4)

    run = controller.request_edit("run-1", "study_planner")
    assert run.current_stage == "study_planner"
    assert run.completed_stages == list(STAGE_ORDER[:3])
    assert list(run.artifacts) == list(STAGE_ORDER[:3])
    assert run.loops["edit"].iteration == 1

    controller.start_stage("run-1", "study_planner")
    run = controller.complete_stage(
        "run-1", "study_planner", {"study_plan": "plan-2"}
    )
    assert run.current_stage == "learning_adaptation"
    assert run.loops["edit"].active is False


def test_request_replan_moves_back_then_returns_to_stage_05() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 4)

    run = controller.request_replan("run-1", reason="end_of_day")
    assert run.current_stage == "study_planner"
    assert run.completed_stages == list(STAGE_ORDER[:3])
    assert list(run.artifacts) == list(STAGE_ORDER[:3])
    assert run.loops["replan"].active is True
    assert run.loops["replan"].iteration == 1
    assert run.events[-1].payload["reason"] == "end_of_day"

    controller.start_stage("run-1", "study_planner")
    run = controller.complete_stage(
        "run-1", "study_planner", {"study_plan": "plan-replanned"}
    )
    assert run.current_stage == "learning_adaptation"
    assert run.loops["replan"].active is False
    assert run.loops["replan"].exit_reason == "stage_completed"


def test_loop_counters_survive_store_round_trip() -> None:
    store = InMemoryWorkflowStateStore()
    controller = make_controller(store=store)
    create(controller)
    run_through(controller, 2)
    controller.start_stage("run-1", "adaptive_assessment")
    controller.advance_loop("run-1", "next_question", True)
    controller.advance_loop("run-1", "next_question", True)

    other = WorkflowController(
        store=store, clock=lambda: FIXED, id_factory=lambda: "x"
    )
    restored = other.get_run("run-1")
    assert restored.loops["next_question"].iteration == 2
    assert restored.loops["next_question"].active is True


# ---------------------------------------------------------------------------
# Invalid input
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage", ["ingestion", "study_planner"])
def test_start_and_advance_loop_at_wrong_stage_rejected(stage: str) -> None:
    controller = make_controller()
    create(controller)
    if stage != "ingestion":
        run_through(controller, 3)
    # current stage is now either ingestion or study_planner
    with pytest.raises(InvalidStateError):
        controller.start_loop("run-1", "next_question")
    with pytest.raises(InvalidStateError):
        controller.advance_loop("run-1", "next_question", True)


def test_advance_after_exit_requires_new_start() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)
    controller.start_stage("run-1", "adaptive_assessment")
    controller.advance_loop("run-1", "next_question", True)
    controller.advance_loop("run-1", "next_question", False)

    with pytest.raises(InvalidStateError):
        controller.advance_loop("run-1", "next_question", True)

    controller.start_loop("run-1", "next_question")
    decision = controller.advance_loop("run-1", "next_question", True)
    assert decision.iteration == 2


def test_advance_loop_requires_running_state() -> None:
    controller = make_controller()
    create(controller)
    controller.pause_run("run-1")
    run_through(controller, 0)  # no-op; keep state paused
    with pytest.raises(InvalidStateError):
        controller.advance_loop("run-1", "next_question", True)


def test_edit_and_replan_requests_rejected_from_wrong_stage() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)  # current: adaptive_assessment
    with pytest.raises(InvalidStateError):
        controller.request_edit("run-1", "adaptive_assessment")
    with pytest.raises(InvalidStateError):
        controller.request_replan("run-1")

    controller = make_controller()
    create(controller)
    run_through(controller, 3)  # current: study_planner
    with pytest.raises(InvalidStateError):
        controller.request_replan("run-1")


def test_edit_requests_rejected_on_terminal_run() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 5)
    with pytest.raises(InvalidStateError):
        controller.request_edit("run-1", "knowledge_construction")
    with pytest.raises(InvalidStateError):
        controller.request_replan("run-1")


def test_request_replan_rejects_blank_reason() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 4)
    with pytest.raises(ValidationError):
        controller.request_replan("run-1", reason="  ")


def test_advance_unknown_loop_rejected() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)
    with pytest.raises(ValidationError):
        controller.advance_loop("run-1", "forever", True)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Edge cases: iteration limits and zero-iteration exits
# ---------------------------------------------------------------------------


def test_next_question_limit_marks_run_failed_and_raises() -> None:
    config = WorkflowConfig(
        loop_limits={
            "next_question": 2,
            "adjust": 5,
            "edit": 5,
            "replan": 10,
        }
    )
    controller = make_controller(config=config)
    create(controller, config=config)
    run_through(controller, 2)
    controller.start_stage("run-1", "adaptive_assessment")

    assert controller.advance_loop("run-1", "next_question", True).iteration == 1
    assert controller.advance_loop("run-1", "next_question", True).iteration == 2

    with pytest.raises(LoopLimitExceededError) as excinfo:
        controller.advance_loop("run-1", "next_question", True)
    assert excinfo.value.loop_name == "next_question"
    assert excinfo.value.max_iterations == 2

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failed_stage == "adaptive_assessment"
    assert run.failure_reason == "loop_limit:next_question"
    assert run.loops["next_question"].active is False
    assert run.loops["next_question"].exit_reason == "max_iterations"
    assert run.events[-2].event_type == "loop_limit_exceeded"
    assert run.events[-1].event_type == "run_failed"


def test_exit_at_iteration_zero_has_no_iteration_event() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 2)
    controller.start_stage("run-1", "adaptive_assessment")

    decision = controller.advance_loop(
        "run-1", "next_question", continue_loop=False
    )
    assert decision.iteration == 0
    assert decision.exit_reason == "condition_met"

    run = controller.get_run("run-1")
    assert run.loops["next_question"].active is False
    assert not any(
        event.event_type == "loop_iteration" for event in run.events
    )
    assert [event.event_type for event in run.events[-2:]] == [
        "loop_started",
        "loop_exited",
    ]


def test_repeated_replans_are_bounded() -> None:
    config = WorkflowConfig(
        loop_limits={
            "next_question": 20,
            "adjust": 5,
            "edit": 5,
            "replan": 2,
        }
    )
    controller = make_controller(config=config)
    create(controller, config=config)
    run_through(controller, 4)

    for expected in (1, 2):
        run = controller.request_replan("run-1")
        assert run.loops["replan"].iteration == expected
        controller.start_stage("run-1", "study_planner")
        run = controller.complete_stage("run-1", "study_planner")
        assert run.current_stage == "learning_adaptation"

    with pytest.raises(LoopLimitExceededError):
        controller.request_replan("run-1")

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failure_reason == "loop_limit:replan"
    assert run.loops["replan"].exit_reason == "max_iterations"


def test_repeated_edits_while_active_are_bounded() -> None:
    config = WorkflowConfig(
        loop_limits={
            "next_question": 20,
            "adjust": 5,
            "edit": 2,
            "replan": 10,
        }
    )
    controller = make_controller(config=config)
    create(controller, config=config)
    run_through(controller, 4)

    first = controller.request_edit("run-1", "study_planner")
    assert first.loops["edit"].iteration == 1
    second = controller.request_edit("run-1", "study_planner")
    assert second.loops["edit"].iteration == 2
    assert second.current_stage == "study_planner"

    with pytest.raises(LoopLimitExceededError):
        controller.request_edit("run-1", "study_planner")

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failure_reason == "loop_limit:edit"
    assert run.loops["edit"].exit_reason == "max_iterations"


def test_completing_stage_with_active_adjust_loop_is_rejected() -> None:
    controller = make_controller()
    create(controller)
    run_through(controller, 3)
    controller.start_stage("run-1", "study_planner")
    controller.advance_loop("run-1", "adjust", True)

    with pytest.raises(InvalidStateError):
        controller.complete_stage("run-1", "study_planner")

    run = controller.get_run("run-1")
    assert run.status == "running"
    assert run.loops["adjust"].active is True
    assert run.stage_attempts["study_planner"][-1].outcome is None
