"""Part 6 tests: stage execution driver, end-to-end integration, determinism."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from workflow_controller.constants import STAGE_ORDER
from workflow_controller.controller import WorkflowController
from workflow_controller.errors import (
    LoopLimitExceededError,
    StageExecutionError,
    StageRetryExhaustedError,
)
from workflow_controller.models import (
    CreateRunRequest,
    LoopControl,
    StageContext,
    StageError,
    StageResult,
    WorkflowConfig,
    run_to_dict,
)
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
    controller: WorkflowController,
    config: WorkflowConfig | None = None,
    run_id: str = "run-1",
):
    return controller.create_run(
        CreateRunRequest(
            learner_id="learner-1",
            goal_id="goal-1",
            run_id=run_id,
            config=config,
        )
    )


def success_handler(stage: str, calls: list[StageContext] | None = None):
    def handler(context: StageContext) -> StageResult:
        if calls is not None:
            calls.append(context)
        return StageResult(
            outcome="succeeded",
            artifacts={f"{stage}_artifact": f"id-{stage}"},
        )

    return handler


def simple_handlers(calls: dict[str, list[StageContext]] | None = None):
    handlers = {}
    for stage in STAGE_ORDER:
        handlers[stage] = success_handler(
            stage, None if calls is None else calls.setdefault(stage, [])
        )
    return handlers


def execute_pipeline(controller: WorkflowController, run_id: str = "run-1") -> None:
    for stage, handler in simple_handlers().items():
        controller.execute_stage(run_id, handler)


# ---------------------------------------------------------------------------
# Happy path: full pipeline
# ---------------------------------------------------------------------------


def test_end_to_end_pipeline_completes_with_all_artifacts() -> None:
    controller = make_controller()
    create(controller)

    contexts: dict[str, list[StageContext]] = {stage: [] for stage in STAGE_ORDER}
    handlers = simple_handlers(contexts)

    for stage in STAGE_ORDER:
        controller.execute_stage("run-1", handlers[stage])

    run = controller.get_run("run-1")
    assert run.status == "completed"
    assert run.current_stage is None
    assert run.completed_stages == list(STAGE_ORDER)
    assert run.failure_reason is None
    assert run.failed_stage is None
    assert run.artifacts == {
        stage: {f"{stage}_artifact": f"id-{stage}"} for stage in STAGE_ORDER
    }
    assert all(not state.active for state in run.loops.values())

    # Each handler saw its own stage and an immutable snapshot of prior artifacts.
    assert [contexts[stage][0].stage_id for stage in STAGE_ORDER] == list(
        STAGE_ORDER
    )
    assert contexts["ingestion"][0].artifacts == {}
    assert contexts["knowledge_construction"][0].artifacts == {
        "ingestion": {"ingestion_artifact": "id-ingestion"}
    }

    sequences = [event.sequence for event in run.events]
    assert sequences == list(range(1, len(sequences) + 1))
    assert len(sequences) == len(set(sequences))
    assert run.events[-1].event_type == "run_completed"
    assert sum(
        1 for event in run.events if event.event_type == "stage_completed"
    ) == len(STAGE_ORDER)


def test_handler_context_artifact_snapshot_is_isolated() -> None:
    controller = make_controller()
    create(controller)
    captured: list[StageContext] = []

    def handler(context: StageContext) -> StageResult:
        captured.append(context)
        # Mutating the context copy must never touch persisted run state.
        context.artifacts.setdefault("injected", {})["x"] = "y"
        return StageResult(
            outcome="succeeded", artifacts={"ingestion_artifact": "id"}
        )

    controller.execute_stage("run-1", handler)
    run = controller.get_run("run-1")
    assert run.artifacts == {"ingestion": {"ingestion_artifact": "id"}}


# ---------------------------------------------------------------------------
# Happy path: retries and loops inside execute_stage
# ---------------------------------------------------------------------------


def test_execute_stage_retries_transient_failure_then_succeeds() -> None:
    controller = make_controller()
    create(controller)
    invocations: list[StageContext] = []

    def handler(context: StageContext) -> StageResult:
        invocations.append(context)
        if len(invocations) == 1:
            return StageResult(
                outcome="failed",
                error=StageError("TEMPORARY", "try again", retryable=True),
            )
        return StageResult(
            outcome="succeeded", artifacts={"source_chunks": "chunk-1"}
        )

    run = controller.execute_stage("run-1", handler)

    assert len(invocations) == 2
    assert [context.attempt for context in invocations] == [1, 2]
    attempts = run.stage_attempts["ingestion"]
    assert [attempt.outcome for attempt in attempts] == ["failed", "succeeded"]
    assert attempts[0].error_code == "TEMPORARY"
    assert run.current_stage == "knowledge_construction"
    assert run.artifacts["ingestion"] == {"source_chunks": "chunk-1"}


def test_execute_stage_next_question_loop_reinvokes_handler() -> None:
    controller = make_controller()
    create(controller)
    execute_pipeline_stages = simple_handlers()
    controller.execute_stage("run-1", execute_pipeline_stages["ingestion"])
    controller.execute_stage(
        "run-1", execute_pipeline_stages["knowledge_construction"]
    )

    calls: list[int] = []

    def handler(context: StageContext) -> StageResult:
        calls.append(context.attempt)
        continue_loop = len(calls) < 3
        return StageResult(
            outcome="succeeded",
            artifacts={"question_bank": f"bank-{len(calls)}"},
            loop=LoopControl(
                loop_name="next_question",
                continue_loop=continue_loop,
                exit_reason=None if continue_loop else "mastered",
            ),
        )

    run = controller.execute_stage("run-1", handler)

    assert len(calls) == 3
    # Loop iterations reuse the same in-flight stage attempt.
    assert calls == [1, 1, 1]
    assert len(run.stage_attempts["adaptive_assessment"]) == 1
    assert run.current_stage == "study_planner"
    assert run.completed_stages == list(STAGE_ORDER[:3])
    assert run.loops["next_question"].iteration == 2
    assert run.loops["next_question"].active is False
    assert run.loops["next_question"].exit_reason == "mastered"
    assert run.artifacts["adaptive_assessment"] == {"question_bank": "bank-3"}
    event_types = [event.event_type for event in run.events]
    assert event_types.count("loop_iteration") == 2
    assert sum(
        1
        for event in run.events
        if event.event_type == "stage_completed"
        and event.stage_id == "adaptive_assessment"
    ) == 1


def test_full_flow_with_adjust_and_replan_ends_completed() -> None:
    controller = make_controller()
    create(controller)
    handlers = simple_handlers()

    for stage in STAGE_ORDER[:3]:
        controller.execute_stage("run-1", handlers[stage])

    adjust_calls: list[int] = []

    def planner(context: StageContext) -> StageResult:
        adjust_calls.append(context.attempt)
        if len(adjust_calls) == 1:
            return StageResult(
                outcome="succeeded",
                artifacts={"study_plan": "plan-draft"},
                loop=LoopControl(loop_name="adjust", continue_loop=True),
            )
        return StageResult(
            outcome="succeeded",
            artifacts={"study_plan": "plan-feasible"},
            loop=LoopControl(
                loop_name="adjust", continue_loop=False, exit_reason="feasible"
            ),
        )

    run = controller.execute_stage("run-1", planner)
    assert run.current_stage == "learning_adaptation"
    assert run.artifacts["study_planner"] == {"study_plan": "plan-feasible"}
    assert run.loops["adjust"].iteration == 1
    assert run.loops["adjust"].active is False

    run = controller.request_replan("run-1", reason="end_of_day")
    assert run.current_stage == "study_planner"
    assert "study_planner" not in run.artifacts
    assert "learning_adaptation" not in run.artifacts
    assert list(run.artifacts) == list(STAGE_ORDER[:3])
    assert run.loops["replan"].iteration == 1
    assert run.loops["replan"].active is True

    run = controller.execute_stage("run-1", handlers["study_planner"])
    assert run.current_stage == "learning_adaptation"
    assert run.artifacts["study_planner"] == {
        "study_planner_artifact": "id-study_planner"
    }
    assert run.loops["replan"].active is False
    assert run.loops["replan"].exit_reason == "stage_completed"

    run = controller.execute_stage("run-1", handlers["learning_adaptation"])
    assert run.status == "completed"
    assert run.completed_stages == list(STAGE_ORDER)
    assert set(run.artifacts) == set(STAGE_ORDER)
    assert all(not state.active for state in run.loops.values())


# ---------------------------------------------------------------------------
# Invalid input: non-retryable and exhausted handlers
# ---------------------------------------------------------------------------


def test_non_retryable_handler_result_raises_stage_execution_error() -> None:
    controller = make_controller()
    create(controller)
    calls: list[int] = []

    def handler(context: StageContext) -> StageResult:
        calls.append(context.attempt)
        return StageResult(
            outcome="failed",
            error=StageError("FATAL", "cannot continue", retryable=False),
        )

    with pytest.raises(StageExecutionError) as excinfo:
        controller.execute_stage("run-1", handler)

    assert excinfo.value.stage_id == "ingestion"
    assert isinstance(excinfo.value.cause, StageError)
    assert len(calls) == 1

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failed_stage == "ingestion"
    assert run.failure_reason == "ingestion:FATAL"
    assert len(run.stage_attempts["ingestion"]) == 1
    assert run.events[-1].event_type == "run_failed"


def test_handler_always_raises_exhausts_retry_budget() -> None:
    controller = make_controller()
    create(controller)
    calls: list[int] = []

    def handler(context: StageContext) -> StageResult:
        calls.append(context.attempt)
        raise RuntimeError("provider exploded")

    with pytest.raises(StageRetryExhaustedError) as excinfo:
        controller.execute_stage("run-1", handler)

    assert excinfo.value.stage_id == "ingestion"
    assert excinfo.value.attempts == 1 + WorkflowConfig().max_stage_retries
    assert len(calls) == 1 + WorkflowConfig().max_stage_retries

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert len(run.stage_attempts["ingestion"]) == 1 + run.config.max_stage_retries
    assert all(
        attempt.error_code == "HANDLER_EXCEPTION"
        for attempt in run.stage_attempts["ingestion"]
    )
    assert run.events[-1].event_type == "run_failed"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_loop_limit_inside_execute_stage_fails_without_completion() -> None:
    config = WorkflowConfig(
        loop_limits={
            "next_question": 1,
            "adjust": 5,
            "edit": 5,
            "replan": 10,
        }
    )
    controller = make_controller(config=config)
    create(controller, config=config)
    handlers = simple_handlers()
    controller.execute_stage("run-1", handlers["ingestion"])
    controller.execute_stage("run-1", handlers["knowledge_construction"])

    calls: list[int] = []

    def handler(context: StageContext) -> StageResult:
        calls.append(context.attempt)
        return StageResult(
            outcome="succeeded",
            loop=LoopControl(loop_name="next_question", continue_loop=True),
        )

    with pytest.raises(LoopLimitExceededError) as excinfo:
        controller.execute_stage("run-1", handler)

    assert excinfo.value.loop_name == "next_question"
    assert len(calls) == 2

    run = controller.get_run("run-1")
    assert run.status == "failed"
    assert run.failure_reason == "loop_limit:next_question"
    assert run.loops["next_question"].exit_reason == "max_iterations"
    assert not any(
        event.event_type == "stage_completed"
        and event.stage_id == "adaptive_assessment"
        for event in run.events
    )
    assert run.completed_stages == list(STAGE_ORDER[:2])
    assert run.events[-1].event_type == "run_failed"


def test_identical_inputs_produce_identical_snapshots() -> None:
    def snapshot() -> dict:
        controller = WorkflowController(
            store=InMemoryWorkflowStateStore(),
            clock=lambda: FIXED,
            id_factory=lambda: "fixed-run-id",
        )
        controller.create_run(
            CreateRunRequest(learner_id="learner-1", goal_id="goal-1")
        )
        execute_pipeline(controller, "fixed-run-id")
        return run_to_dict(controller.get_run("fixed-run-id"))

    first = snapshot()
    second = snapshot()

    assert first == second
    assert json.loads(json.dumps(first)) == second
    assert first["run_id"] == "fixed-run-id"


def test_event_sequences_strictly_increase_across_retries_and_loops() -> None:
    controller = make_controller()
    create(controller)

    def flaky(context: StageContext) -> StageResult:
        if context.attempt == 1:
            return StageResult(
                outcome="failed",
                error=StageError("TEMPORARY", "retry", retryable=True),
            )
        return StageResult(outcome="succeeded", artifacts={"chunk": "c1"})

    controller.execute_stage("run-1", flaky)
    controller.execute_stage("run-1", simple_handlers()["knowledge_construction"])

    calls: list[int] = []

    def looped(context: StageContext) -> StageResult:
        calls.append(context.attempt)
        return StageResult(
            outcome="succeeded",
            loop=LoopControl(
                loop_name="next_question", continue_loop=len(calls) < 3
            ),
        )

    controller.execute_stage("run-1", looped)
    run = controller.get_run("run-1")

    sequences = [event.sequence for event in run.events]
    assert sequences == list(range(1, len(sequences) + 1))
    assert len(sequences) == len(set(sequences))
    assert sum(
        1 for event in run.events if event.event_type == "stage_retry_scheduled"
    ) == 1
    assert sum(
        1 for event in run.events if event.event_type == "loop_iteration"
    ) == 2


def test_no_banned_llm_or_database_imports() -> None:
    package_dir = Path(__file__).resolve().parents[1] / "workflow_controller"
    banned = ("langchain", "openai", "psycopg", "asyncpg", "pg", "sqlite3")
    pattern = re.compile(
        r"^\s*(?:import|from)\s+(" + "|".join(banned) + r")\b",
        re.MULTILINE,
    )

    offenders: list[str] = []
    for path in sorted(package_dir.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for match in pattern.finditer(source):
            offenders.append(f"{path.name}: {match.group(0).strip()}")

    assert offenders == []
