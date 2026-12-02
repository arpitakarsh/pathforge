# TASK.md - stage_00_shared_foundation/02_deterministic_logic

Part 1: Data models and input utilities
- [x] Define Pydantic v2 schemas in `deterministic_logic/models.py` (implemented with stdlib dataclasses per "standard library only" rule; same schemas/validation)
- [x] Define deterministic error classes in `deterministic_logic/errors.py`
- [x] Add helpers to normalize knowledge-store JSON responses into Pydantic models (`model_to_dict` / `model_from_dict`)
- [x] Tests (`tests/test_models.py`): happy path (valid models serialize/deserialize; confidence/difficulty exactly 0 and 1 accepted); invalid input (confidence/difficulty outside [0,1]; missing required fields; self-loop edge deferred to graph tests in Part 2); edge cases (empty evidence/misconceptions lists; performance_score exactly 0 and 1)

Part 2: DAG algorithms — cycle detection, cycle repair, topological ordering
- [x] Implement `detect_cycles()` in `deterministic_logic/graph.py`
- [x] Implement `repair_cycles()` — removes lowest-confidence edge in each cycle; flags below-min_confidence edges; returns CycleRepairResult with is_dag always True
- [x] Implement `topological_sort()` — Kahn's algorithm with deterministic tie-breaking by concept id
- [x] Tests (`tests/test_graph.py`): happy path (DAG input returns order where every prerequisite precedes dependents; empty graph returns []); invalid input (edge referencing unknown concept; self-loop); edge cases (single cycle reported; 2-cycle; disconnected components; repair breaks all cycles; low-confidence edge removed first; remaining below-threshold edges flagged, not removed)

Part 3: Deterministic mastery updates with confidence thresholds and hysteresis
- [x] Implement `update_mastery()` in `deterministic_logic/mastery.py` (BKT-style; confidence clamped [0,1]; known ≥ 0.8, weak ≥ 0.4)
- [x] Implement hysteresis: status flips only when confidence delta exceeds 0.10 in the change direction
- [x] Tests (`tests/test_mastery.py`): happy path (correct response raises confidence; incorrect lowers it; new evidence increases it); invalid input (performance_score outside [0,1] rejected at model construction); edge cases (hysteresis blocks flip at boundary; clamps at 0.0 and 1.0; status transitions unknown → weak → known and back down)

Part 4: Priority scoring, time-budget scheduling, feasibility
- [x] Implement `compute_priority()` in `deterministic_logic/scheduling.py`
- [x] Implement `feasibility_check()` — total estimated minutes vs available budget over days until deadline
- [x] Implement `schedule_concepts()` — greedy day-by-day packing in topological order within daily time budget
- [x] Tests (`tests/test_scheduling.py`): happy path (feasible plan; every day within budget; topological order respected); invalid input (negative available_minutes_per_day; deadline in the past); edge cases (infeasible workload → feasible False with unscheduled list; exact-fit zero slack; missing estimate; deadline truncates schedule; cyclic graph raises)

Part 5: Spaced-repetition interval scheduling
- [x] Implement `next_interval()` in `deterministic_logic/spaced_repetition.py` (SM-2 style; ease clamped ≥ 1.3; interval ≥ 1 day; next_due_date = reference_date + interval)
- [x] Tests (`tests/test_spaced_repetition.py`): happy path (rating ≥ 3 grows interval; rating < 3 resets to 1; first review interval = 1 day); invalid input (rating outside [0,5]; negative interval); edge cases (ease clamps at 1.3; due date from fixed reference_date; repeated high ratings compound interval growth)

Part 6: Integration and full test suite
- [x] Integration test (`tests/test_integration.py`): end-to-end flow — knowledge-store-shaped JSON → models → repair_cycles → topological_sort → update_mastery → compute_priority → schedule_concepts → next_interval
- [x] Run full pytest suite; confirm zero failures (93 passed)
- [x] Verify every checkbox in TASK.md is ticked
