"""Pure, deterministic routing predicates over the stage transition table.

No I/O, no mutation of global constants, no LLM calls. These functions are the
single source of truth for which stage handoffs and feedback loops are legal.
"""

from __future__ import annotations

from typing import Optional

from .constants import (
    LOOP_NAMES,
    LOOP_ORDER,
    LOOP_REQUEST_STAGES,
    LOOP_RUN_STAGES,
    STAGE_IDS,
    STAGE_TRANSITIONS,
    LoopName,
    StageId,
)
from .errors import InvalidStateError, InvalidTransitionError, ValidationError
from .models import LoopState, WorkflowConfig


def _require_stage_id(stage_id: object) -> str:
    if not isinstance(stage_id, str) or stage_id not in STAGE_IDS:
        raise ValidationError(f"unknown stage id: {stage_id!r}")
    return stage_id


def _require_loop_name(loop_name: object) -> str:
    if not isinstance(loop_name, str) or loop_name not in LOOP_NAMES:
        raise ValidationError(f"unknown loop name: {loop_name!r}")
    return loop_name


def next_stage(stage_id: StageId) -> Optional[StageId]:
    """Return the successor stage, or ``None`` for the terminal stage."""
    _require_stage_id(stage_id)
    return STAGE_TRANSITIONS[stage_id]


def assert_stage_transition(current: StageId, target: StageId) -> None:
    """Allow only the single forward successor of ``current``.

    Skips, repeats, and backward moves are rejected. ``replan`` is a loop
    request, not a forward transition, and is handled by the controller.
    """
    _require_stage_id(current)
    _require_stage_id(target)
    if STAGE_TRANSITIONS[current] != target:
        raise InvalidTransitionError(current, target)


def assert_loop_allowed(
    loop_name: LoopName, stage_id: StageId, *, request: bool = False
) -> None:
    """Validate that a loop may run (or be requested) at the given stage."""
    _require_loop_name(loop_name)
    _require_stage_id(stage_id)
    table = LOOP_REQUEST_STAGES if request else LOOP_RUN_STAGES
    allowed = table[loop_name]
    if stage_id not in allowed:
        mode = "requested" if request else "run"
        raise InvalidStateError(
            f"Loop {loop_name!r} cannot be {mode} at stage {stage_id!r}; "
            f"allowed stages: {allowed}"
        )


def initial_loop_states(config: WorkflowConfig) -> dict[str, LoopState]:
    """Build fresh inactive loop states from a validated configuration."""
    if not isinstance(config, WorkflowConfig):
        raise ValidationError("config must be a WorkflowConfig")
    states: dict[str, LoopState] = {}
    for loop_name in LOOP_ORDER:
        states[loop_name] = LoopState(
            loop_name=loop_name,
            iteration=0,
            max_iterations=config.loop_limits[loop_name],
            active=False,
            exit_reason=None,
        )
    return states
