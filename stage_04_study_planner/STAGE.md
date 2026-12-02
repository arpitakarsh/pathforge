
STAGE 04: Study Planner
Objective

Produce a realistic, prerequisite-respecting, exam-weighted day-by-day plan from the learner's deadline, daily hours and Knowledge Profile, with feasibility trade-offs and user approval.

Data Flow and Loops

01_goal_prerequisite_scope -> 02_mastery_filtering -> 03_priority_scheduling -> 04_feasibility_check -> (Adjust loop back to 03_priority_scheduling if overloaded; if feasible continue) -> 05_draft_day_plan -> 06_user_review_approval -> (Edit loop reruns from 03_priority_scheduling; Approved -> handoff to Stage 05 01_daily_session_loader)

Rules
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN.
Components 01 to 04 make ZERO LLM calls.
Adjust and Edit loops need max-iteration guards.
PostgreSQL is the only database.
Components
01_goal_prerequisite_scope - Recommended: pure Python via stage_00 02_deterministic_logic. Walks the DAG backward from target concepts to get targets plus transitive prerequisites.
02_mastery_filtering - Recommended: pure Python via stage_00 02_deterministic_logic. Removes Known concepts (unless flagged for refresher); keeps Weak and Unknown with effort estimates.
03_priority_scheduling - Recommended: pure Python via stage_00 02_deterministic_logic. Priority score from topological depth, normalized PYQ weight, mastery deficit and deadline urgency; outputs ordered study blocks.
04_feasibility_check - Recommended: pure Python via stage_00 02_deterministic_logic. Compares total effort with hours_per_day * remaining_days. If infeasible, produces trade-off options (trim low-PYQ tail, compress minor topics, raise daily budget) and triggers the Adjust loop.
05_draft_day_plan - Recommended: pure Python. Packs blocks into Day 1..Day N with learning, practice and buffer/review slots.
06_user_review_approval - Recommended: TypeScript PERN. Shows the plan, captures edits (pinned days, skipped dates, hour overrides), triggers rerun, locks the approved plan in the knowledge store.
Exit Gate

Integration test: infeasible schedule triggers the Adjust loop, plans respect prerequisite order, and user edits regenerate the plan before locking.
