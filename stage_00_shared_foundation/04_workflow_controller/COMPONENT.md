# COMPONENT.md - stage_00_shared_foundation/04_workflow_controller

## Purpose and Responsibilities

`stage_00_shared_foundation/04_workflow_controller` is PATHFORGE's deterministic pipeline orchestrator. It owns the explicit state machine that drives the five pipeline stages, enforces legal stage handoffs, applies bounded retries to stage execution, and routes every feedback loop defined in PROJECT.md with a hard max-iteration guard.

Responsibilities:
- Track pipeline state for a run: current stage, run status, completed stages, per-stage artifacts, loop counters, transition count, and an ordered event log.
- Enforce a fixed, explicit transition table: `ingestion -> knowledge_construction -> adaptive_assessment -> study_planner -> learning_adaptation -> completed`. No LLM decides routing.
- Implement stage handoffs: `start_stage`, `complete_stage`, `fail_stage`, with per-stage artifacts passed as stable entity ids (never raw domain payloads).
- Implement bounded retries: a failed stage may be retried up to `max_stage_retries`; non-retryable failures fail the run immediately.
- Route the four feedback loops with max-iteration guards:
  - `next_question` (Stage 03): repeat the assessment stage until the caller's exit condition (mastery threshold or question limit) is met.
  - `adjust` (Stage 04): repeat scheduling inside the study planner until the schedule is feasible.
  - `edit` (Stage 02 / Stage 04): re-enter an edited stage, invalidating downstream artifacts, then continue forward.
  - `replan` (Stage 05 -> Stage 04): move back to the study planner after an end-of-day update, then continue forward.
- Support pause/resume for user-review gates (Stage 02 optional review, Stage 04 plan approval).
- Persist run state through a `WorkflowStateStore` port. The production adapter speaks the `01_knowledge_store` HTTP/JSON contract; the default in-memory adapter is process-local and used by tests.
- Emit a monotonic, JSON-serializable event log for observability and replay.
- Perform zero LLM calls, zero graph math, zero mastery math, and zero schedule math. Loop exit signals are computed by callers using `02_deterministic_logic`; the controller only routes on booleans.
- Own no database driver, no SQL, and no vector storage. No imports from Stages 01-05.

Out of scope:
- Executing the inner logic of any stage. Stage behavior is supplied through a `StageHandler` callable.
- Defining domain thresholds (mastery, coverage, question limits). These are configuration passed in by the orchestrating stage.
- Persisting domain entities (concepts, questions, plans, sessions). Those live in `01_knowledge_store` and are written by their owning stages.

## Tech Stack and Justification

- Language/Runtime: pure Python 3.11+ (CPython).
- Libraries: standard library only; state schemas are stdlib dataclasses with validation in `__post_init__`; HTTP uses `urllib.request` behind an injectable transport.
- No web framework, no ORM, no DB driver, no LLM client, no vector store.
- Testing: `pytest` only (component-local `.venv`, no coverage plugin); fake clock, fake id factory, in-memory state store, fake HTTP transport. Zero network calls in tests.

Justification:
- STAGE.md explicitly permits "TypeScript PERN-compatible or Python state machine" and requires the choice to be justified here. A pure Python state machine is the smallest correct implementation.
- AGENTS.md Deterministic Separation Invariant names "explicit state routing" as a deterministic operation. This component is a pure state machine with no LLM imports and no LLM calls.
- The two computational Stage 00 components it must orchestrate (`02_deterministic_logic`, `03_llm_task_layer`) are Python packages. Running the controller in the same runtime avoids inventing HTTP wrappers solely for internal orchestration. `01_knowledge_store` is language-agnostic (HTTP/JSON), so the controller loses nothing by being Python.
- The controller is a library, not a service; no HTTP surface is required for its own API, so FastAPI would add an unnecessary process and deployment boundary. If a future multi-language orchestrator needs it, a thin documented HTTP/JSON wrapper can be added without changing the contracts here.
- The Shared Foundation Boundary is respected: persistence is delegated through a port to the `01_knowledge_store` contract; this component never touches PostgreSQL.
- Standard library dataclasses (rather than Pydantic) keep the component dependency-free, mirror `02_deterministic_logic`, and make the serialized state contract explicit and versioned.

## Module Structure

```
stage_00_shared_foundation/04_workflow_controller/
  COMPONENT.md
  TASK.md
  pyproject.toml
  workflow_controller/
    __init__.py        # Public API exports
    constants.py       # STAGE_ORDER, STAGE_TRANSITIONS, LOOP_* maps, defaults, schema version
    errors.py          # Typed domain errors
    models.py          # stdlib dataclasses, validation, to_dict/from_dict
    transitions.py     # Pure transition predicates: next_stage(), assert_stage_transition(),
                       # assert_loop_allowed(), initial_loop_states()
    controller.py      # WorkflowController state machine
    store.py           # WorkflowStateStore protocol, InMemoryWorkflowStateStore,
                       # KnowledgeStoreWorkflowStateStore, HttpTransport, UrllibTransport
  tests/
    test_models.py
    test_transitions.py
    test_controller_lifecycle.py
    test_controller_loops.py
    test_store.py
    test_integration.py
```

## Data Schemas (stdlib dataclasses, validated in `__post_init__`)

```python
from dataclasses import dataclass, field
from typing import Literal, Optional, Protocol, Callable

StageId = Literal[
    "ingestion",               # Stage 01
    "knowledge_construction",  # Stage 02
    "adaptive_assessment",     # Stage 03
    "study_planner",           # Stage 04
    "learning_adaptation",     # Stage 05
]
RunStatus = Literal["pending", "running", "paused", "completed", "failed"]
LoopName = Literal["next_question", "adjust", "edit", "replan"]
StageOutcome = Literal["succeeded", "failed"]
AttemptOutcome = Literal["succeeded", "failed"]
EventType = Literal[
    "run_created", "run_paused", "run_resumed",
    "stage_started", "stage_succeeded", "stage_failed", "stage_retry_scheduled",
    "stage_completed", "loop_started", "loop_iteration", "loop_exited",
    "loop_limit_exceeded", "artifacts_invalidated", "transitioned",
    "run_completed", "run_failed",
]

WORKFLOW_SCHEMA_VERSION = "1"


@dataclass(frozen=True)
class CreateRunRequest:
    learner_id: str
    goal_id: str
    run_id: Optional[str] = None      # caller-supplied for idempotency; default uuid4
    config: Optional["WorkflowConfig"] = None


@dataclass(frozen=True)
class WorkflowConfig:
    max_stage_retries: int = 2        # retries AFTER the first attempt; >= 0
    max_transitions: int = 50         # global guard against stage ping-pong; >= 1
    loop_limits: dict[str, int] = field(default_factory=lambda: {
        "next_question": 20,
        "adjust": 5,
        "edit": 5,
        "replan": 10,
    })
    # every loop limit must be >= 1 and all four LoopName keys must be present


@dataclass(frozen=True)
class StageError:
    code: str                         # non-empty
    message: str                      # non-empty
    retryable: bool = True


@dataclass
class StageAttempt:
    attempt: int                      # 1-based
    started_at: str                   # ISO 8601 UTC, "Z" suffix
    finished_at: Optional[str] = None # None while in flight
    outcome: Optional[AttemptOutcome] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


@dataclass
class LoopState:
    loop_name: LoopName
    iteration: int                    # completed iterations; starts at 0
    max_iterations: int               # >= 1
    active: bool = False
    exit_reason: Optional[str] = None


@dataclass(frozen=True)
class LoopDecision:
    loop_name: LoopName
    iteration: int
    max_iterations: int
    should_continue: bool
    exit_reason: Optional[str] = None


@dataclass(frozen=True)
class WorkflowEvent:
    sequence: int                     # 1-based, strictly increasing within a run
    event_type: EventType
    stage_id: Optional[StageId] = None
    loop_name: Optional[LoopName] = None
    payload: dict = field(default_factory=dict)  # JSON-serializable only
    at: str = ""                      # ISO 8601 UTC, "Z" suffix


@dataclass
class WorkflowRun:
    run_id: str
    learner_id: str
    goal_id: str
    status: RunStatus
    current_stage: Optional[StageId]
    config: WorkflowConfig
    version: int                              # optimistic concurrency; starts at 1
    transition_count: int                     # starts at 0
    completed_stages: list[StageId] = field(default_factory=list)
    stage_attempts: dict[str, list[StageAttempt]] = field(default_factory=dict)
    loops: dict[str, LoopState] = field(default_factory=dict)
    artifacts: dict[str, dict[str, str]] = field(default_factory=dict)  # stage -> kind -> entity id
    events: list[WorkflowEvent] = field(default_factory=list)
    failure_reason: Optional[str] = None
    failed_stage: Optional[StageId] = None
    created_at: str = ""
    updated_at: str = ""


# ---- Stage handler contract (implemented by the orchestrator / stage adapters) ----

@dataclass(frozen=True)
class StageContext:
    run_id: str
    learner_id: str
    goal_id: str
    stage_id: StageId
    artifacts: dict[str, dict[str, str]] = field(default_factory=dict)  # deep copy
    attempt: int = 1


@dataclass(frozen=True)
class LoopControl:
    loop_name: LoopName
    continue_loop: bool
    exit_reason: Optional[str] = None


@dataclass(frozen=True)
class StageResult:
    outcome: StageOutcome
    artifacts: dict[str, str] = field(default_factory=dict)  # kind -> entity id
    error: Optional[StageError] = None
    loop: Optional[LoopControl] = None


class StageHandler(Protocol):
    def __call__(self, context: StageContext) -> StageResult: ...
```

Serialization:
- `run_to_dict(run: WorkflowRun) -> dict` — JSON-safe, includes `"schema_version": "1"`.
- `run_from_dict(data: dict) -> WorkflowRun` — validates `schema_version`, rejects unknown keys at the top level and in nested config/attempt/loop/event payloads.
  - Required top-level keys: `schema_version`, `run_id`, `learner_id`, `goal_id`, `status`.
  - Optional top-level keys (defaults applied): `current_stage` (`None`), `config` (`WorkflowConfig()`), `version` (`1`), `transition_count` (`0`), `completed_stages` (`[]`), `stage_attempts` (`{}`), `loops` (`{}`), `artifacts` (`{}`), `events` (`[]`), `failure_reason` (`None`), `failed_stage` (`None`), `created_at` (`""`), `updated_at` (`""`).
  - Any `schema_version` other than `"1"` raises `ValidationError`.
- Exported conversion helpers: `config_to_dict` / `config_from_dict`, `attempt_to_dict` / `attempt_from_dict`, `loop_state_to_dict` / `loop_state_from_dict`, `event_to_dict` / `event_from_dict`.
- Round trip is lossless: `run_from_dict(run_to_dict(run)) == run` (dataclass equality).

Validation rules (`__post_init__` and `run_from_dict`):
- `learner_id`, `goal_id`, `run_id`, and every `StageContext` id must be non-empty, non-whitespace strings.
- `max_stage_retries >= 0`; `max_transitions >= 1`; every loop limit `>= 1`; `loop_limits` must contain exactly the four `LoopName` keys.
- `status`, `stage_id`, `loop_name`, `event_type`, and attempt/stage outcomes are restricted to the literals above.
- `completed_stages` must be a duplicate-free prefix of `STAGE_ORDER`. A `completed` run must have every stage and `current_stage=None`; any non-completed run must have a `current_stage`.
- `stage_attempts` keys must be known stages and each attempt list must be numbered `1..n`. `loops` keys must be known loops and `LoopState.loop_name` must match its key.
- Artifact stage keys and artifact kind / entity-id strings must be non-empty; attempt `outcome` must be `"succeeded"`, `"failed"`, or `None`; `iteration <= max_iterations`.
- Event `sequence` must be strictly increasing; `payload` must be JSON-serializable with `allow_nan=False`.
- `StageResult` requires an `error` when `outcome="failed"`, forbids an `error` when `outcome="succeeded"`, and only accepts a `LoopControl` for `loop`.

## Constants and Transition Table

```python
STAGE_ORDER: tuple[StageId, ...] = (
    "ingestion", "knowledge_construction", "adaptive_assessment",
    "study_planner", "learning_adaptation",
)

STAGE_TRANSITIONS: dict[StageId, StageId | None] = {
    "ingestion": "knowledge_construction",
    "knowledge_construction": "adaptive_assessment",
    "adaptive_assessment": "study_planner",
    "study_planner": "learning_adaptation",
    "learning_adaptation": None,           # -> status "completed"
}

# Where a loop is allowed to run (advance_loop / start_loop)
LOOP_RUN_STAGES: dict[LoopName, tuple[StageId, ...]] = {
    "next_question": ("adaptive_assessment",),
    "adjust": ("study_planner",),
    "edit": ("knowledge_construction", "study_planner"),
    "replan": ("study_planner",),          # after request_replan moves back from 05
}

# Where a loop request is legal
LOOP_REQUEST_STAGES: dict[LoopName, tuple[StageId, ...]] = {
    "next_question": ("adaptive_assessment",),
    "adjust": ("study_planner",),
    "edit": ("knowledge_construction", "study_planner"),
    "replan": ("learning_adaptation",),
}

# Loops that end automatically when their stage completes successfully
AUTO_EXIT_ON_STAGE_COMPLETE: tuple[LoopName, ...] = ("edit", "replan")

# Loops that must be exited explicitly with continue_loop=False before completion
EXPLICIT_EXIT_REQUIRED: tuple[LoopName, ...] = ("next_question", "adjust")

DEFAULT_LOOP_LIMITS: dict[str, int] = {
    "next_question": 20, "adjust": 5, "edit": 5, "replan": 10,
}

# Derived lookup sets used by validation and the controller
STAGE_IDS: frozenset[str] = frozenset(STAGE_ORDER)
RUN_STATUSES: frozenset[str] = frozenset(
    ("pending", "running", "paused", "completed", "failed")
)
LOOP_ORDER: tuple[LoopName, ...] = ("next_question", "adjust", "edit", "replan")
LOOP_NAMES: frozenset[str] = frozenset(LOOP_ORDER)
EVENT_TYPES: frozenset[str] = frozenset((
    "run_created", "run_paused", "run_resumed",
    "stage_started", "stage_succeeded", "stage_failed", "stage_retry_scheduled",
    "stage_completed", "loop_started", "loop_iteration", "loop_exited",
    "loop_limit_exceeded", "artifacts_invalidated", "transitioned",
    "run_completed", "run_failed",
))
STAGE_OUTCOMES: frozenset[str] = frozenset(("succeeded", "failed"))
ATTEMPT_OUTCOMES: frozenset[str] = frozenset(("succeeded", "failed"))
WORKFLOW_SCHEMA_VERSION: str = "1"
```

Transition semantics:
- Forward progress is exactly one step per successful stage completion.
- `replan` is the only backward move (`learning_adaptation -> study_planner`) and is routed by `request_replan`, not by `complete_stage`.
- Every backward move increments `transition_count`; the global `max_transitions` guard applies to all moves and is the last-resort runaway-loop protection.
- A completed run has `current_stage=None` and `status="completed"`.
- A failed run keeps `failed_stage` and `failure_reason`; no further transitions are accepted.

## Function Signatures and API Contracts

All functions are synchronous and deterministic with respect to the injected `clock` and `id_factory`. Same run state + same inputs (including the same clock/id values) produce byte-identical serialized state.

### `workflow_controller/transitions.py` (pure functions, no I/O)

- `next_stage(stage_id: StageId) -> Optional[StageId]` — returns the successor, or `None` for `learning_adaptation`.
- `assert_stage_transition(current: StageId, target: StageId) -> None`
  - Raises `InvalidTransitionError` unless `next_stage(current) == target`. Used for forward handoffs only.
- `assert_loop_allowed(loop_name: LoopName, stage_id: StageId, *, request: bool = False) -> None`
  - Raises `InvalidStateError` when the loop is not valid at that stage; uses `LOOP_REQUEST_STAGES` when `request=True`, else `LOOP_RUN_STAGES`.
- `initial_loop_states(config: WorkflowConfig) -> dict[str, LoopState]` — one inactive state per loop with iteration 0.

### `workflow_controller/controller.py`

```python
class WorkflowController:
    def __init__(
        self,
        store: WorkflowStateStore | None = None,
        *,
        clock: Callable[[], datetime] = utc_now,
        id_factory: Callable[[], str] = default_id,
    ) -> None
        # Defaults to InMemoryWorkflowStateStore. Raises ValidationError unless clock and
        # id_factory are callable and store exposes save/load/exists/delete/list_ids.

    # ---- run lifecycle ----
    def create_run(self, request: CreateRunRequest) -> WorkflowRun
        # Validates request type; run_id = request.run_id or id_factory(); duplicate
        # run_id -> RunAlreadyExistsError. status="pending", current_stage="ingestion",
        # version=1, transition_count=0, loops from initial_loop_states(config), event
        # run_created. Saves directly without another version bump.

    def get_run(self, run_id: str) -> WorkflowRun
        # Loads from store; missing -> RunNotFoundError; blank id -> ValidationError.

    def list_runs(self, *, status: Optional[RunStatus] = None) -> list[WorkflowRun]
        # Loads store.list_ids(); filters by status (unknown status -> ValidationError);
        # returns runs sorted by run_id.

    def pause_run(self, run_id: str, reason: Optional[str] = None) -> WorkflowRun
        # pending|running -> paused; emits run_paused with {"reason": reason} when given.
        # Terminal or paused status -> InvalidStateError; blank reason -> ValidationError.

    def resume_run(self, run_id: str) -> WorkflowRun
        # paused -> running; emits run_resumed. Any other status -> InvalidStateError.

    # ---- stage lifecycle ----
    def start_stage(self, run_id: str, stage_id: StageId) -> WorkflowRun
        # Requires status pending|running, stage_id == current_stage, and no in-flight
        # attempt for that stage. Sets status="running", appends StageAttempt(attempt=n+1,
        # started_at=clock), event stage_started, and commits. Retries reuse this method.

    def complete_stage(
        self, run_id: str, stage_id: StageId, artifacts: Optional[dict[str, str]] = None
    ) -> WorkflowRun
        # Requires status running, stage_id == current_stage, and an in-flight attempt.
        # An active EXPLICIT_EXIT_REQUIRED loop -> InvalidStateError. Active AUTO_EXIT
        # loops are closed first (event loop_exited, exit_reason="stage_completed").
        # Then the transition guard runs: limit exceeded -> attempt failed, status="failed",
        # event run_failed, commit, then TransitionLimitExceededError.
        # On success: validates and merges artifacts under run.artifacts[stage_id], marks
        # the attempt succeeded, appends stage_succeeded + stage_completed + transitioned
        # (+ run_completed when terminal), increments transition_count, appends to
        # completed_stages, and advances current_stage or sets completed/current_stage=None.

    def fail_stage(self, run_id: str, stage_id: StageId, error: StageError) -> WorkflowRun
        # Requires status running, stage_id == current_stage, a StageError, and an
        # in-flight attempt. Records failure on the attempt. If error.retryable and
        # failures_so_far <= config.max_stage_retries, keeps the run running and emits
        # stage_failed + stage_retry_scheduled; otherwise sets status="failed",
        # failure_reason="<stage>:<code>", failed_stage and emits run_failed.
        # Never raises for exhaustion; the final state is queryable.

    def execute_stage(
        self,
        run_id: str,
        handler: StageHandler,
        *,
        stage_id: Optional[StageId] = None,
    ) -> WorkflowRun
        # Convenience driver:
        #   1. Validate handler is callable and the run is not terminal; target =
        #      stage_id or current_stage; start_stage(run_id, target).
        #   2. Build StageContext with deep-copied artifacts and the in-flight attempt
        #      number, then call handler(context).
        #   3. Handler exceptions become StageError(code="HANDLER_EXCEPTION",
        #      retryable=True). A non-StageResult return becomes
        #      StageError(code="INVALID_HANDLER_RESULT", retryable=False).
        #   4. Failed StageResult: call fail_stage. If still running, start_stage again
        #      and retry. If now failed: retryable exhaustion -> StageRetryExhaustedError;
        #      non-retryable -> StageExecutionError. Terminal state is persisted first.
        #   5. Successful StageResult: accumulate result.artifacts. If result.loop is set,
        #      call advance_loop; when should_continue, invoke the handler again without
        #      completing the stage (same in-flight attempt). Otherwise complete_stage
        #      with the accumulated artifacts.

    # ---- loops ----
    def start_loop(self, run_id: str, loop_name: LoopName) -> WorkflowRun
        # Requires status="running" and LOOP_RUN_STAGES[current_stage]. Idempotent for an
        # already active loop (returns the loaded run unchanged, no version bump).
        # Otherwise sets active=True, clears exit_reason, emits loop_started, commits.

    def advance_loop(
        self,
        run_id: str,
        loop_name: LoopName,
        continue_loop: bool,
        exit_reason: Optional[str] = None,
    ) -> LoopDecision
        # Requires status="running" and LOOP_RUN_STAGES[current_stage]. Auto-starts an
        # inactive loop only when iteration == 0 and exit_reason is None (emits
        # loop_started); advancing a previously exited loop -> InvalidStateError.
        # If continue_loop: iteration + 1; if it would exceed max_iterations ->
        #   status="failed", failure_reason="loop_limit:<name>", emit
        #   loop_limit_exceeded + run_failed, commit, then raise LoopLimitExceededError.
        #   Otherwise set iteration, emit loop_iteration, commit, return
        #   LoopDecision(should_continue=True).
        # If not continue_loop: active=False, exit_reason = provided or "condition_met";
        #   emit loop_exited, commit, return LoopDecision(should_continue=False).

    def request_edit(self, run_id: str, stage_id: StageId) -> WorkflowRun
        # Requires non-terminal status running|paused and stage_id in
        # LOOP_REQUEST_STAGES["edit"]. Editing a later stage than current_stage ->
        # InvalidStateError. Checks the edit iteration limit, then the transition guard,
        # invalidates artifacts and completed_stages from stage_id onward, abandons any
        # in-flight attempt (ABANDONED_BY_LOOP), sets current_stage=stage_id, increments
        # transition_count, marks edit active, and emits artifacts_invalidated plus
        # loop_started (or loop_iteration if edit was already active).

    def request_replan(self, run_id: str, reason: str = "end_of_day") -> WorkflowRun
        # Requires non-terminal status running|paused and current_stage="learning_adaptation";
        # reason must be non-empty. Checks the replan limit, then the transition guard,
        # invalidates study_planner and later artifacts/completed stages, abandons any
        # in-flight attempt, sets current_stage="study_planner", increments
        # transition_count, marks replan active, and emits artifacts_invalidated plus
        # loop_started (or loop_iteration if replan was already active) carrying reason.
```

### `workflow_controller/store.py`

```python
class WorkflowStateStore(Protocol):
    def save(self, run: WorkflowRun) -> None: ...
    def load(self, run_id: str) -> WorkflowRun: ...        # missing -> RunNotFoundError
    def exists(self, run_id: str) -> bool: ...
    def delete(self, run_id: str) -> bool: ...             # False when absent
    def list_ids(self) -> list[str]: ...


class InMemoryWorkflowStateStore:
    """Thread-safe (RLock), process-local default store. save() serializes via
    run_to_dict; load() rebuilds via run_from_dict, so callers never alias stored
    state. save() raises TypeError for a non-WorkflowRun; load() of an unknown id
    raises RunNotFoundError; list_ids() returns sorted ids."""


class HttpResult(NamedTuple):
    status: int
    body: dict | list | None


class HttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        body: dict | None,
        headers: Optional[dict[str, str]] = None,
    ) -> HttpResult: ...


class UrllibTransport:
    """Default transport: urllib.request with a configurable timeout (default 10s).
    __init__(timeout: float = 10.0) raises ValidationError for a non-positive or
    non-numeric timeout. Sends Content-Type: application/json, forwards extra
    headers, returns HTTPError responses as HttpResult, and maps URLError/timeout
    or non-JSON request bodies to PersistenceError."""


class KnowledgeStoreWorkflowStateStore:
    """Persists WorkflowRun state through the 01_knowledge_store HTTP/JSON contract.
    Constructor: (base_url: str, transport: HttpTransport | None = None,
    headers: dict[str, str] | None = None). Strips a trailing slash from base_url,
    rejects a blank base_url/non-dict headers with ValidationError, URL-encodes
    run ids, and forwards custom headers on every request.
    - save(run): PUT run_to_dict(run); 409 maps to StateConflictError(run_id, version).
    - load(run_id): GET and parse run_from_dict; 404 -> RunNotFoundError.
    - exists(run_id): load() and return False on RunNotFoundError.
    - delete(run_id): DELETE; 404 -> False, otherwise True on success.
    - list_ids(): GET /workflow-runs; accepts {"runs": [...]} or a bare list,
      validates each entry's run_id, and returns sorted ids."""
```

HTTP/JSON contract (versioned under `/api/v1`, body = `run_to_dict(run)`):
- `PUT  /workflow-runs/:run_id` -> 200 (updated) or 201 (created); response = stored run state.
- `GET  /workflow-runs/:run_id` -> 200 state | 404.
- `GET  /workflow-runs?status=&learner_id=` -> 200 `{ "runs": [state, ...] }` (or bare list).
- `DELETE /workflow-runs/:run_id` -> 200 `{ "ok": true }` | 404 (delete() returns False).
- Errors: load 404 -> `RunNotFoundError`; 400/422 -> `ValidationError`; 409 -> `StateConflictError`; 5xx/transport failure/malformed JSON -> `PersistenceError`; a malformed or wrong-`schema_version` state body raises `PersistenceError`/`ValidationError`.

## Public API (`workflow_controller/__init__.py`)

Constants: `AUTO_EXIT_ON_STAGE_COMPLETE`, `DEFAULT_LOOP_LIMITS`,
`EXPLICIT_EXIT_REQUIRED`, `LOOP_REQUEST_STAGES`, `LOOP_RUN_STAGES`,
`STAGE_ORDER`, `STAGE_TRANSITIONS`, `WORKFLOW_SCHEMA_VERSION`.

Errors: `WorkflowError`, `ValidationError`, `InvalidTransitionError`,
`InvalidStateError`, `LoopLimitExceededError`, `TransitionLimitExceededError`,
`StageRetryExhaustedError`, `StageExecutionError`, `RunNotFoundError`,
`RunAlreadyExistsError`, `StateConflictError`, `PersistenceError`.

Models: `CreateRunRequest`, `WorkflowConfig`, `StageError`, `StageAttempt`,
`LoopState`, `LoopDecision`, `WorkflowEvent`, `WorkflowRun`, `StageContext`,
`LoopControl`, `StageResult`, `StageHandler`, `config_to_dict`,
`config_from_dict`, `attempt_to_dict`, `attempt_from_dict`,
`loop_state_to_dict`, `loop_state_from_dict`, `event_to_dict`,
`event_from_dict`, `run_to_dict`, `run_from_dict`.

Controller: `WorkflowController`, `utc_now`, `default_id`.

Store: `WorkflowStateStore`, `InMemoryWorkflowStateStore`,
`KnowledgeStoreWorkflowStateStore`, `HttpResult`, `HttpTransport`,
`UrllibTransport`.

Transitions: `next_stage`, `assert_stage_transition`, `assert_loop_allowed`,
`initial_loop_states`.

## Upstream and Downstream Dependencies

Upstream:
- `01_knowledge_store` — production persistence for workflow run state via the HTTP/JSON contract above. This component imports no code and opens no DB connection.
- `02_deterministic_logic` — callers use it to compute loop exit signals (mastery confidence thresholds/hysteresis, feasibility). The controller consumes booleans, never recalculates them.
- `03_llm_task_layer` — stage handlers call it for concept extraction, question generation, rubric evaluation, tutoring, and grading. The controller never imports or calls it.

Downstream:
- Stage 01 Ingestion: drives `ingestion` completion, passes `source_chunks` artifact id.
- Stage 02 Knowledge Construction: drives `knowledge_construction`, uses the `edit` loop for optional user review.
- Stage 03 Adaptive Assessment: drives `adaptive_assessment`, uses the `next_question` loop and the mastery exit signal from 02.
- Stage 04 Study Planner: drives `study_planner`, uses the `adjust` loop for infeasible schedules and the `edit` loop for plan edits.
- Stage 05 Learning Adaptation: drives `learning_adaptation`, requests `replan` on the end-of-day loop.
- Stage 01-05 Python components import `workflow_controller` directly. Components in other languages use the persisted state contract + the documented transition rules (a future thin HTTP wrapper can expose `WorkflowController` without contract changes).

## Error Handling

Error hierarchy (all subclass `WorkflowError`):
- `ValidationError` — invalid request/config/model/state payload; no state mutation.
- `InvalidTransitionError(from_stage, to_stage)` — illegal forward handoff.
- `InvalidStateError(message)` — wrong current stage, stage not started, terminal run mutation, loop not running, resume when not paused.
- `LoopLimitExceededError(loop_name, max_iterations)` — raised after the run is atomically marked `failed` and the limit event is persisted.
- `TransitionLimitExceededError(max_transitions)` — raised after the run is marked `failed`; protects against stage ping-pong.
- `StageRetryExhaustedError(stage_id, attempts)` — raised by `execute_stage` after the retry budget is exhausted; final state is persisted before raising.
- `StageExecutionError(stage_id, cause)` — handler raised a non-retryable/unexpected error outside the configured budget.
- `RunNotFoundError(run_id)`, `RunAlreadyExistsError(run_id)` — store-level identity errors.
- `StateConflictError(run_id, expected_version)` — optimistic-concurrency conflict (HTTP 409).
- `PersistenceError(message)` — transport/5xx/malformed-response failures from the state store.

Behavioral rules:
- Validate before mutating. Any exception raised for a limit condition is raised only after the failed state and its event are saved.
- Every mutation increments `run.version` and `updated_at` once and appends one or more events (for example `complete_stage` emits `stage_succeeded` + `stage_completed` + `transitioned`, and `request_edit` emits `artifacts_invalidated` + `loop_started`/`loop_iteration`).
- Event sequence is strictly increasing; `run_to_dict` output is JSON-serializable with no datetimes or custom objects.
- No stack traces or secrets cross the boundary; the HTTP adapter surfaces only typed errors.
- Pause is allowed in `pending`/`running`; resume only from `paused`; terminal states are immutable.
- Failure of a persist call raises `PersistenceError`; in-memory state is not partially updated (mutations are applied to a copy, then saved, then committed to the caller).

## How it uses stage_00

- Imports nothing from Stages 01-05; it is imported by them.
- Owns no persistence: no PostgreSQL driver, no SQL, no vector store. State is saved through `WorkflowStateStore`; the only production implementation targets `01_knowledge_store`'s HTTP contract. Domain artifacts are stored by their owning stages in `01_knowledge_store`; the run holds only entity ids.
- Deterministic separation: zero LLM calls and zero LLM imports. Every branch is a pure function of the run state plus caller-supplied booleans and config. Mastery/scheduling computations stay in `02_deterministic_logic`; LLM tasks stay in `03_llm_task_layer`.
- Contracts are typed and versioned: `WORKFLOW_SCHEMA_VERSION = "1"` in every serialized payload; `WorkflowRun.version` supports optimistic concurrency.
- Clock and id generation are injected (`clock`, `id_factory`) so tests are deterministic; production defaults are UTC now and UUID4.

## Open Interface Gap (requires user decision before deployment persistence)

`01_knowledge_store` is marked DONE and currently exposes no workflow-run resource. This component does not modify it. To use `KnowledgeStoreWorkflowStateStore` in production, `01_knowledge_store` needs an additive, non-breaking extension:

- Table `workflow_runs`: `run_id uuid PRIMARY KEY`, `learner_id uuid NOT NULL`, `goal_id uuid NOT NULL`, `status text NOT NULL`, `state jsonb NOT NULL`, `version integer NOT NULL`, `updated_at timestamptz NOT NULL`.
- Routes: `PUT/GET/DELETE /api/v1/workflow-runs/:run_id` and `GET /api/v1/workflow-runs` as specified above.
- Migration `003_workflow_runs.sql` + repository + router + Zod schema for the state envelope.

Until that extension is approved and implemented, Parts 1-5 remain fully testable with `InMemoryWorkflowStateStore` and a fake `HttpTransport`; only durable cross-process persistence is blocked. The controller's public contract does not change when the endpoints land.
