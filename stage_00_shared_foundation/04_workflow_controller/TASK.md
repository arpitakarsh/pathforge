# TASK.md - stage_00_shared_foundation/04_workflow_controller

Implement in order. Each part must have passing unit tests before the next part starts. Zero LLM calls, zero DB access, zero network calls in tests (use fake clock, fake id factory, in-memory store, fake HTTP transport).

## Part 1: Package scaffold, errors, schemas, serialization

- [x] Create package scaffold: `pyproject.toml` (pytest config) and `workflow_controller/__init__.py`
- [x] `errors.py`: `WorkflowError` base plus `ValidationError`, `InvalidTransitionError`, `InvalidStateError`, `LoopLimitExceededError`, `TransitionLimitExceededError`, `StageRetryExhaustedError`, `StageExecutionError`, `RunNotFoundError`, `RunAlreadyExistsError`, `StateConflictError`, `PersistenceError`
- [x] `constants.py`: `STAGE_ORDER`, `STAGE_TRANSITIONS`, `LOOP_RUN_STAGES`, `LOOP_REQUEST_STAGES`, `AUTO_EXIT_ON_STAGE_COMPLETE`, `EXPLICIT_EXIT_REQUIRED`, `WORKFLOW_SCHEMA_VERSION`
- [x] `models.py`: dataclasses `CreateRunRequest`, `WorkflowConfig`, `StageError`, `StageAttempt`, `LoopState`, `LoopDecision`, `WorkflowEvent`, `WorkflowRun`, `StageContext`, `LoopControl`, `StageResult`, `StageHandler`; validation in `__post_init__`
- [x] `models.py`: `run_to_dict` / `run_from_dict` with nested conversion of attempts, loops, artifacts, events; `schema_version` on every payload; lossless round trip
- [x] Tests (`tests/test_models.py`):
  - [x] Happy path: default `WorkflowConfig` has `max_stage_retries=2`, `max_transitions=50`, and the four loop limits; a valid `WorkflowRun` serializes to JSON-safe dict and round-trips to an equal object
  - [x] Happy path: valid edge values accepted — `max_stage_retries=0`, loop limit `=1`, `iteration=0`, empty `artifacts`, empty `stage_attempts`
  - [x] Invalid input: blank/whitespace `learner_id`, `goal_id`, or explicit `run_id` -> `ValidationError`
  - [x] Invalid input: negative `max_stage_retries`, zero/negative `max_transitions`, zero/negative loop limit, missing loop key -> `ValidationError`
  - [x] Invalid input: unknown `status`, `stage_id`, `loop_name`, or `event_type` -> `ValidationError`
  - [x] Invalid input: artifact kind or entity id empty/non-string -> `ValidationError`
  - [x] Edge case: `run_from_dict` rejects unknown/missing required keys and a missing or unsupported `schema_version`
  - [x] Edge case: event sequence not strictly increasing -> `ValidationError`; non-JSON-serializable event payload -> `ValidationError`

## Part 2: Transition table and pure routing predicates

- [x] `transitions.py`: `next_stage(stage_id)` returns the successor or `None` for `learning_adaptation`
- [x] `transitions.py`: `assert_stage_transition(current, target)` rejects skips, repeats, and backward moves with `InvalidTransitionError`
- [x] `transitions.py`: `assert_loop_allowed(loop_name, stage_id, request=False)` validates `LOOP_RUN_STAGES` / `LOOP_REQUEST_STAGES` and raises `InvalidStateError` on mismatch
- [x] `transitions.py`: `initial_loop_states(config)` returns four inactive `LoopState` objects with iteration 0 and configured limits
- [x] Tests (`tests/test_transitions.py`):
  - [x] Happy path: every stage maps to exactly the expected successor; `learning_adaptation` returns `None`
  - [x] Happy path: all four loops validate at their allowed run stages (`next_question` -> 03, `adjust` -> 04, `edit` -> 02/04, `replan` -> 04) and request stages (`replan` -> 05)
  - [x] Invalid input: stage skip (`ingestion` -> `adaptive_assessment`), repeat (`ingestion` -> `ingestion`), and backward move (`study_planner` -> `adaptive_assessment`) -> `InvalidTransitionError`
  - [x] Invalid input: `next_question` at 04, `adjust` at 03, `edit` at 01/03/05, `replan` requested at 04 -> `InvalidStateError`
  - [x] Edge case: `initial_loop_states` is independent per call (mutating one dict does not affect another) and reflects custom limits
  - [x] Edge case: constants are not mutated by any predicate call

## Part 3: Core run and stage lifecycle

- [x] `controller.py`: `WorkflowController.__init__(store=None, *, clock, id_factory)` with in-memory store default; constructor rejects non-callable `clock`/`id_factory` with `ValidationError`
- [x] `controller.py`: `create_run`, `get_run`, `list_runs` (status filter); duplicate `run_id` -> `RunAlreadyExistsError`; unknown -> `RunNotFoundError`
- [x] `controller.py`: `pause_run` / `resume_run` with terminal-state guards
- [x] `controller.py`: `start_stage` with current-stage, duplicate-start, and terminal guards; creates 1-based `StageAttempt` with injected clock
- [x] `controller.py`: `complete_stage` records artifacts, closes attempt, increments `transition_count`, advances the table, and sets `completed` with `current_stage=None` after stage 05; refuses completion while an explicit-exit loop is active
- [x] `controller.py`: `fail_stage` retries within `max_stage_retries`, fails the run after exhaustion, and never raises for exhaustion
- [x] `controller.py`: transition-limit guard marks the run `failed` and raises `TransitionLimitExceededError`
- [x] Every mutation bumps `version` and `updated_at` and appends one ordered event; persist happens through the store
- [x] Tests (`tests/test_controller_lifecycle.py`):
  - [x] Happy path: `create_run` -> start/complete all five stages -> `completed`, `completed_stages` in order, `current_stage is None`, artifacts recorded per stage, event sequence strictly increasing
  - [x] Happy path: forward-only run uses exactly 5 transitions and `version` grows by one per mutation
  - [x] Happy path: `pause_run` mid-stage then `resume_run` continues at the same stage without losing the in-flight attempt
  - [x] Invalid input: start a stage that is not current, start the same stage twice, or complete a stage that was never started -> `InvalidStateError`
  - [x] Invalid input: complete with a different `stage_id`, or after a terminal state -> `InvalidStateError`
  - [x] Invalid input: resume a non-paused run; pause a completed/failed run -> `InvalidStateError`
  - [x] Invalid input: duplicate `run_id`; unknown `run_id`; blank config fields -> typed errors
  - [x] Edge case: retryable failure then success on the retry -> run continues, two attempts recorded
  - [x] Edge case: retryable failures exceed `max_stage_retries` -> `status="failed"`, `failed_stage`/`failure_reason` set, `fail_stage` does not raise
  - [x] Edge case: non-retryable failure fails immediately with one attempt
  - [x] Edge case: `max_transitions` exceeded -> `failed` state persisted before `TransitionLimitExceededError` is raised
  - [x] Edge case: failure in stage 05 -> run `failed` (never `completed`); completing stage 05 with an active explicit loop is rejected

## Part 4: Feedback loop routing and max-iteration guards

- [x] `controller.py`: `start_loop` (idempotent, stage-validated) and `advance_loop` (auto-start, increment/exit semantics, returns `LoopDecision`)
- [x] `controller.py`: `advance_loop` limit breach atomically sets `failed`, persists `loop_limit_exceeded`, then raises `LoopLimitExceededError`
- [x] `controller.py`: `complete_stage` auto-closes `edit`/`replan` loops with `exit_reason="stage_completed"` and rejects active `next_question`/`adjust` loops
- [x] `controller.py`: `request_edit(stage_id)` invalidates artifacts from the edited stage onward, counts a transition, and starts the `edit` loop
- [x] `controller.py`: `request_replan(reason)` moves `learning_adaptation -> study_planner`, invalidates study-planner-and-later artifacts, counts a transition, and starts the `replan` loop
- [x] Tests (`tests/test_controller_loops.py`):
  - [x] Happy path: `next_question` loops three times (`continue_loop=True`), then exits (`continue_loop=False`), then stage 03 completes and advances to 04
  - [x] Happy path: `adjust` loops while infeasible, exits when feasible, stage 04 completes
  - [x] Happy path: `request_edit` at stage 02 after all stages ran clears stage 02-05 artifacts and preserves stage 01 artifacts; the rerun advances normally
  - [x] Happy path: `request_edit` at stage 04 clears stage 04-05 artifacts only
  - [x] Happy path: `request_replan` from stage 05 moves to stage 04, preserves stage 01-03 artifacts, clears 04-05, and completing stage 04 returns to stage 05
  - [x] Happy path: completing the edited/replanned stage auto-closes the loop without an explicit exit call
  - [x] Invalid input: `start_loop`/`advance_loop` at the wrong stage, or advancing a loop after it exited (without a new start) -> `InvalidStateError`
  - [x] Invalid input: `request_edit` from stage 03, or `request_replan` from stage 04 -> `InvalidStateError`; request on a terminal run -> `InvalidStateError`
  - [x] Edge case: continue exactly `max_iterations` times succeeds; the next continue marks the run `failed` and raises `LoopLimitExceededError`
  - [x] Edge case: exit at iteration 0 sets `active=False`, default `exit_reason="condition_met"`, and no iteration event
  - [x] Edge case: repeated replans up to the limit are allowed; exceeding fails the run; loop counters survive serialization/reload
  - [x] Edge case: `request_edit` at the same stage while `edit` is already active increments its iteration and is guarded by the limit
  - [x] Edge case: completing a stage with an active `next_question`/`adjust` loop -> `InvalidStateError` and state unchanged

## Part 5: State store port, in-memory store, knowledge-store HTTP adapter

- [x] `store.py`: `WorkflowStateStore` protocol (`save`, `load`, `exists`, `delete`, `list_ids`)
- [x] `store.py`: `InMemoryWorkflowStateStore` with deep-copy save/load via serialization
- [x] `store.py`: `HttpTransport` protocol, `HttpResult`, `UrllibTransport` (10s timeout)
- [x] `store.py`: `KnowledgeStoreWorkflowStateStore` for `PUT/GET/DELETE /api/v1/workflow-runs/:run_id` and `GET /api/v1/workflow-runs`, with `schema_version` body and typed error mapping
- [x] Wire the public API in `workflow_controller/__init__.py`
- [x] Tests (`tests/test_store.py`):
  - [x] Happy path: in-memory save/load round trip preserves the run; stored dict is JSON-serializable and includes `schema_version="1"`
  - [x] Happy path: two `WorkflowController` instances sharing one store see the same state; `list_ids`/`list_runs` are sorted deterministically
  - [x] Happy path: fake transport receives `PUT` with the correct URL and body for save; `GET` parses a valid state; `DELETE` returns True then False
  - [x] Invalid input: loading an unknown id -> `RunNotFoundError`; deleting an unknown id -> False
  - [x] Invalid input: HTTP 404 -> `RunNotFoundError`; 400/422 -> `ValidationError`; 409 -> `StateConflictError`; 500 -> `PersistenceError`
  - [x] Invalid input: malformed/non-JSON response body, missing `schema_version`, or unknown schema version -> `PersistenceError`/`ValidationError`
  - [x] Edge case: transport raises `URLError`/timeout -> `PersistenceError` with no leaked stack trace
  - [x] Edge case: run ids needing URL encoding are encoded; trailing slash in `base_url` is handled; custom headers are forwarded
  - [x] Edge case: `save` failure raises `PersistenceError` and leaves store/controller state unchanged
  - [x] Edge case: optimistic concurrency — saving an older `version` over a newer one surfaces a 409 as `StateConflictError` (fake transport contract)

## Part 6: Stage execution driver, integration, determinism, full suite

- [x] `controller.py`: `execute_stage` — start, invoke `StageHandler`, retry per `fail_stage`, honor `StageResult.loop` via `advance_loop`, complete on success
- [x] `controller.py`: wrap handler exceptions as `StageError(code="HANDLER_EXCEPTION", retryable=True)`; raise `StageRetryExhaustedError`/`StageExecutionError` only after persisting the terminal state
- [x] Ensure `workflow_controller` imports no `01_knowledge_store`/`02_deterministic_logic`/`03_llm_task_layer` code and no LLM/DB libraries
- [x] Tests (`tests/test_integration.py`):
  - [x] Happy path: end-to-end pipeline with fake handlers for all five stages -> `completed`, ordered events, artifacts from every stage, no loops left active
  - [x] Happy path: `execute_stage` retries a transient handler failure then succeeds; attempt history shows failure + success
  - [x] Happy path: `execute_stage` handles a `next_question` loop (handler returns continue twice, then exit) -> three handler invocations, stage advances once
  - [x] Happy path: full flow with `adjust` then `replan`, ending `completed` with expected artifact invalidation/refill
  - [x] Invalid input: handler raises immediately with `retryable=False` -> `StageExecutionError`, run `failed`, one attempt
  - [x] Invalid input: handler always raises -> `StageRetryExhaustedError` after `1 + max_stage_retries` invocations; state persisted as `failed`
  - [x] Edge case: loop limit reached inside `execute_stage` -> `LoopLimitExceededError`, run `failed`, no stage completion event
  - [x] Edge case: identical inputs + fixed clock + fixed id factory produce identical `run_to_dict` snapshots (determinism)
  - [x] Edge case: event sequence is strictly increasing across retries and loop iterations; no duplicate sequences
  - [x] Edge case: static import check confirms no `langchain`, `openai`, `psycopg`, `asyncpg`, or `pg` imports in `workflow_controller/`
- [x] Run the full pytest suite; confirm zero failures and record the pass count
- [x] Verify every checkbox in TASK.md is ticked
