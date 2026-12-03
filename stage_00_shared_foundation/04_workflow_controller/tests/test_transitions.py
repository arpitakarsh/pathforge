"""Part 2 tests: transition table and pure routing predicates."""

from __future__ import annotations

import pytest

from workflow_controller.constants import (
    AUTO_EXIT_ON_STAGE_COMPLETE,
    EXPLICIT_EXIT_REQUIRED,
    LOOP_REQUEST_STAGES,
    LOOP_RUN_STAGES,
    STAGE_ORDER,
    STAGE_TRANSITIONS,
    LoopName,
    StageId,
)
from workflow_controller.errors import (
    InvalidStateError,
    InvalidTransitionError,
    ValidationError,
)
from workflow_controller.models import WorkflowConfig
from workflow_controller.transitions import (
    assert_loop_allowed,
    assert_stage_transition,
    initial_loop_states,
    next_stage,
)

SUCCESSORS = {
    "ingestion": "knowledge_construction",
    "knowledge_construction": "adaptive_assessment",
    "adaptive_assessment": "study_planner",
    "study_planner": "learning_adaptation",
    "learning_adaptation": None,
}


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage", STAGE_ORDER)
def test_next_stage_matches_transition_table(stage: StageId) -> None:
    assert next_stage(stage) == SUCCESSORS[stage]


@pytest.mark.parametrize("stage", STAGE_ORDER[:-1])
def test_forward_transitions_are_accepted(stage: StageId) -> None:
    target = SUCCESSORS[stage]
    assert target is not None
    assert_stage_transition(stage, target)  # must not raise


def test_learning_adaptation_is_terminal() -> None:
    assert next_stage("learning_adaptation") is None


@pytest.mark.parametrize(
    ("loop_name", "stages"),
    [
        ("next_question", ("adaptive_assessment",)),
        ("adjust", ("study_planner",)),
        ("edit", ("knowledge_construction", "study_planner")),
        ("replan", ("study_planner",)),
    ],
)
def test_loops_validate_at_their_run_stages(
    loop_name: LoopName, stages: tuple[str, ...]
) -> None:
    for stage in stages:
        assert_loop_allowed(loop_name, stage)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("loop_name", "stages"),
    [
        ("next_question", ("adaptive_assessment",)),
        ("adjust", ("study_planner",)),
        ("edit", ("knowledge_construction", "study_planner")),
        ("replan", ("learning_adaptation",)),
    ],
)
def test_loops_validate_at_their_request_stages(
    loop_name: LoopName, stages: tuple[str, ...]
) -> None:
    for stage in stages:
        assert_loop_allowed(loop_name, stage, request=True)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Invalid transitions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("ingestion", "adaptive_assessment"),  # skip
        ("ingestion", "ingestion"),  # repeat
        ("study_planner", "adaptive_assessment"),  # backward
        ("learning_adaptation", "ingestion"),  # wrap-around
    ],
)
def test_illegal_stage_transitions_rejected(current: str, target: str) -> None:
    with pytest.raises(InvalidTransitionError) as excinfo:
        assert_stage_transition(current, target)  # type: ignore[arg-type]
    assert excinfo.value.from_stage == current
    assert excinfo.value.to_stage == target


def test_unknown_stage_rejected() -> None:
    with pytest.raises(ValidationError):
        next_stage("not_a_stage")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        assert_stage_transition("ingestion", "not_a_stage")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("loop_name", "stage"),
    [
        ("next_question", "study_planner"),
        ("adjust", "adaptive_assessment"),
        ("edit", "ingestion"),
        ("edit", "adaptive_assessment"),
        ("edit", "learning_adaptation"),
        ("replan", "adaptive_assessment"),
    ],
)
def test_loop_rejected_at_wrong_run_stage(loop_name: str, stage: str) -> None:
    with pytest.raises(InvalidStateError):
        assert_loop_allowed(loop_name, stage)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("loop_name", "stage"),
    [
        ("next_question", "ingestion"),
        ("adjust", "adaptive_assessment"),
        ("edit", "ingestion"),
        ("replan", "study_planner"),
    ],
)
def test_loop_request_rejected_at_wrong_stage(
    loop_name: str, stage: str
) -> None:
    with pytest.raises(InvalidStateError):
        assert_loop_allowed(loop_name, stage, request=True)  # type: ignore[arg-type]


def test_unknown_loop_rejected() -> None:
    with pytest.raises(ValidationError):
        assert_loop_allowed("forever", "ingestion")  # type: ignore[arg-type]


def test_initial_loop_states_reject_non_config() -> None:
    with pytest.raises(ValidationError):
        initial_loop_states({})  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_default_initial_loop_states_are_complete_and_inactive() -> None:
    states = initial_loop_states(WorkflowConfig())
    assert list(states) == ["next_question", "adjust", "edit", "replan"]
    for name, state in states.items():
        assert state.loop_name == name
        assert state.iteration == 0
        assert state.active is False
        assert state.exit_reason is None
    assert states["next_question"].max_iterations == 20
    assert states["replan"].max_iterations == 10


def test_initial_loop_states_use_custom_limits_and_are_independent() -> None:
    config = WorkflowConfig(
        loop_limits={
            "next_question": 2,
            "adjust": 3,
            "edit": 4,
            "replan": 5,
        }
    )
    first = initial_loop_states(config)
    second = initial_loop_states(config)

    first["next_question"].iteration = 1
    first["next_question"].active = True

    assert second["next_question"].iteration == 0
    assert second["next_question"].active is False
    assert {name: state.max_iterations for name, state in first.items()} == {
        "next_question": 2,
        "adjust": 3,
        "edit": 4,
        "replan": 5,
    }


def test_predicates_do_not_mutate_constants() -> None:
    transitions_before = dict(STAGE_TRANSITIONS)
    run_before = {name: tuple(stages) for name, stages in LOOP_RUN_STAGES.items()}
    request_before = {
        name: tuple(stages) for name, stages in LOOP_REQUEST_STAGES.items()
    }
    auto_before = tuple(AUTO_EXIT_ON_STAGE_COMPLETE)
    explicit_before = tuple(EXPLICIT_EXIT_REQUIRED)

    for stage in STAGE_ORDER:
        next_stage(stage)
    assert_stage_transition("ingestion", "knowledge_construction")
    assert_loop_allowed("edit", "study_planner")
    assert_loop_allowed("replan", "learning_adaptation", request=True)
    initial_loop_states(WorkflowConfig())

    assert dict(STAGE_TRANSITIONS) == transitions_before
    assert {
        name: tuple(stages) for name, stages in LOOP_RUN_STAGES.items()
    } == run_before
    assert {
        name: tuple(stages) for name, stages in LOOP_REQUEST_STAGES.items()
    } == request_before
    assert tuple(AUTO_EXIT_ON_STAGE_COMPLETE) == auto_before
    assert tuple(EXPLICIT_EXIT_REQUIRED) == explicit_before
