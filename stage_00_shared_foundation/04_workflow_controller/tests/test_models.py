"""Part 1 tests: schemas, validation, and lossless serialization."""

from __future__ import annotations

import json

import pytest

from workflow_controller.errors import ValidationError
from workflow_controller.models import (
    LoopState,
    StageAttempt,
    StageError,
    WorkflowConfig,
    WorkflowEvent,
    WorkflowRun,
    run_from_dict,
    run_to_dict,
)

NOW = "2026-12-03T10:00:00Z"


def make_run(**overrides) -> WorkflowRun:
    config = WorkflowConfig()
    values = dict(
        run_id="run-1",
        learner_id="learner-1",
        goal_id="goal-1",
        status="running",
        current_stage="ingestion",
        config=config,
        version=1,
        transition_count=0,
        completed_stages=[],
        stage_attempts={
            "ingestion": [StageAttempt(attempt=1, started_at=NOW)]
        },
        loops={
            "next_question": LoopState(
                loop_name="next_question",
                iteration=0,
                max_iterations=20,
            ),
            "adjust": LoopState(
                loop_name="adjust", iteration=0, max_iterations=5
            ),
            "edit": LoopState(loop_name="edit", iteration=0, max_iterations=5),
            "replan": LoopState(
                loop_name="replan", iteration=0, max_iterations=10
            ),
        },
        artifacts={"ingestion": {"source_chunks": "chunk-set-1"}},
        events=[
            WorkflowEvent(
                sequence=1,
                event_type="run_created",
                stage_id="ingestion",
                payload={"mode": "test"},
                at=NOW,
            ),
            WorkflowEvent(
                sequence=2,
                event_type="stage_started",
                stage_id="ingestion",
                at=NOW,
            ),
        ],
        created_at=NOW,
        updated_at=NOW,
    )
    values.update(overrides)
    return WorkflowRun(**values)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_default_config_values() -> None:
    config = WorkflowConfig()
    assert config.max_stage_retries == 2
    assert config.max_transitions == 50
    assert config.loop_limits == {
        "next_question": 20,
        "adjust": 5,
        "edit": 5,
        "replan": 10,
    }


def test_run_serializes_to_json_and_round_trips_losslessly() -> None:
    run = make_run()

    payload = run_to_dict(run)
    encoded = json.dumps(payload)
    decoded = json.loads(encoded)

    assert payload["schema_version"] == "1"
    assert decoded["run_id"] == "run-1"
    assert decoded["artifacts"]["ingestion"]["source_chunks"] == "chunk-set-1"

    restored = run_from_dict(decoded)
    assert restored == run
    assert run_to_dict(restored) == payload


def test_completed_run_round_trips() -> None:
    run = make_run(
        status="completed",
        current_stage=None,
        completed_stages=[
            "ingestion",
            "knowledge_construction",
            "adaptive_assessment",
            "study_planner",
            "learning_adaptation",
        ],
    )
    assert run_from_dict(run_to_dict(run)) == run


# ---------------------------------------------------------------------------
# Valid boundary values
# ---------------------------------------------------------------------------


def test_valid_boundary_values_are_accepted() -> None:
    config = WorkflowConfig(
        max_stage_retries=0,
        max_transitions=1,
        loop_limits={
            "next_question": 1,
            "adjust": 1,
            "edit": 1,
            "replan": 1,
        },
    )
    run = make_run(
        config=config,
        stage_attempts={},
        artifacts={},
        loops={},
        events=[],
    )
    assert run.config.max_stage_retries == 0
    assert run.artifacts == {}
    assert run_from_dict(run_to_dict(run)) == run


def test_loop_state_iteration_zero_and_max_boundary() -> None:
    assert LoopState("edit", 0, 5).iteration == 0
    assert LoopState("edit", 5, 5).iteration == 5


# ---------------------------------------------------------------------------
# Invalid input: identifiers and configuration
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", ["run_id", "learner_id", "goal_id"])
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_identifiers_rejected(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        make_run(**{field: value})


def test_blank_explicit_request_run_id_rejected() -> None:
    from workflow_controller.models import CreateRunRequest

    with pytest.raises(ValidationError):
        CreateRunRequest(learner_id="l", goal_id="g", run_id="  ")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_stage_retries": -1},
        {"max_transitions": 0},
        {"max_transitions": -5},
        {"loop_limits": {"next_question": 0, "adjust": 5, "edit": 5, "replan": 10}},
        {"loop_limits": {"next_question": -2, "adjust": 5, "edit": 5, "replan": 10}},
        {"loop_limits": {"next_question": 20, "adjust": 5, "edit": 5}},
        {
            "loop_limits": {
                "next_question": 20,
                "adjust": 5,
                "edit": 5,
                "replan": 10,
                "extra": 1,
            }
        },
    ],
)
def test_invalid_config_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        WorkflowConfig(**kwargs)


# ---------------------------------------------------------------------------
# Invalid input: enums and artifacts
# ---------------------------------------------------------------------------


def test_unknown_status_rejected() -> None:
    with pytest.raises(ValidationError):
        make_run(status="exploded")


def test_unknown_current_stage_rejected() -> None:
    with pytest.raises(ValidationError):
        make_run(current_stage="nowhere")


def test_unknown_loop_name_rejected() -> None:
    with pytest.raises(ValidationError):
        LoopState(loop_name="forever", iteration=0, max_iterations=1)


def test_unknown_event_type_rejected() -> None:
    with pytest.raises(ValidationError):
        WorkflowEvent(sequence=1, event_type="nonsense")


@pytest.mark.parametrize(
    "artifacts",
    [
        {"ingestion": {"chunks": ""}},
        {"ingestion": {"": "abc"}},
        {"ingestion": {"chunks": 7}},
        {"not_a_stage": {"chunks": "abc"}},
    ],
)
def test_invalid_artifact_maps_rejected(artifacts: dict) -> None:
    with pytest.raises(ValidationError):
        make_run(artifacts=artifacts)


def test_invalid_completed_stage_prefix_rejected() -> None:
    with pytest.raises(ValidationError):
        make_run(completed_stages=["ingestion", "adaptive_assessment"])


def test_completed_status_requires_all_stages_and_no_current_stage() -> None:
    with pytest.raises(ValidationError):
        make_run(status="completed", current_stage=None, completed_stages=[])


# ---------------------------------------------------------------------------
# Serialization validation
# ---------------------------------------------------------------------------


def test_run_from_dict_rejects_unknown_keys() -> None:
    payload = run_to_dict(make_run())
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        run_from_dict(payload)


def test_run_from_dict_rejects_unknown_nested_config_key() -> None:
    payload = run_to_dict(make_run())
    payload["config"]["mystery"] = 1
    with pytest.raises(ValidationError):
        run_from_dict(payload)


@pytest.mark.parametrize(
    "key",
    ["schema_version", "run_id", "learner_id", "goal_id", "status"],
)
def test_run_from_dict_rejects_missing_required_keys(key: str) -> None:
    payload = run_to_dict(make_run())
    del payload[key]
    with pytest.raises(ValidationError):
        run_from_dict(payload)


@pytest.mark.parametrize("version", [None, "", "2", 1])
def test_run_from_dict_rejects_bad_schema_version(version: object) -> None:
    payload = run_to_dict(make_run())
    payload["schema_version"] = version
    with pytest.raises(ValidationError):
        run_from_dict(payload)


def test_event_sequence_must_be_strictly_increasing() -> None:
    first = WorkflowEvent(sequence=2, event_type="run_created", at=NOW)
    second = WorkflowEvent(sequence=2, event_type="stage_started", at=NOW)
    with pytest.raises(ValidationError):
        make_run(events=[first, second])

    with pytest.raises(ValidationError):
        make_run(
            events=[
                WorkflowEvent(sequence=3, event_type="run_created", at=NOW),
                WorkflowEvent(sequence=1, event_type="stage_started", at=NOW),
            ]
        )


def test_event_payload_must_be_json_serializable() -> None:
    with pytest.raises(ValidationError):
        WorkflowEvent(
            sequence=1,
            event_type="run_created",
            payload={"bad": object()},
            at=NOW,
        )

    with pytest.raises(ValidationError):
        WorkflowEvent(
            sequence=1,
            event_type="run_created",
            payload={"bad": float("nan")},
            at=NOW,
        )


def test_stage_error_requires_code_and_message() -> None:
    with pytest.raises(ValidationError):
        StageError(code="", message="boom")
    with pytest.raises(ValidationError):
        StageError(code="X", message="   ")
