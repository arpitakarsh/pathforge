
STAGE 03: Adaptive Assessment
Objective

Measure the learner's real baseline mastery across target topics, prerequisites and high-weight PYQ areas with an iterative diagnostic loop.

Data Flow and Loop

01_diagnostic_selector -> 02_user_responses -> 03_evaluation -> 04_mastery_update -> (Next question loop back to 01_diagnostic_selector until confidence threshold or max diagnostic budget) -> 05_knowledge_profile -> handoff to Stage 04 (01_goal_prerequisite_scope)

Rules
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN. LangChain/LangGraph only as a library.
Selection and mastery updates make ZERO LLM calls.
The loop must always terminate (max-iteration guard).
PostgreSQL is the only database.
Components
01_diagnostic_selector - Recommended: pure Python via stage_00 02_deterministic_logic. Coverage-aware item selection from the Question Bank, prioritizing unassessed prerequisite roots, target concepts and high-PYQ-weight topics, within a max question limit.
02_user_responses - Recommended: TypeScript PERN. Captures answers, latency, skipped/unsure flags; persists raw attempts.
03_evaluation - Recommended: hybrid. Deterministic rules (Python or TypeScript) for objective items, LangChain structured rubric grader for open-ended items. Grades against ground truth and linked chunks; outputs partial credit and misconception tags.
04_mastery_update - Recommended: pure Python via stage_00 02_deterministic_logic. Updates per-concept mastery, confidence, misconceptions; decides whether to loop or exit.
05_knowledge_profile - Recommended: TypeScript PERN wrapping the knowledge store. Compiles and persists the profile: every concept Known, Weak or Unknown with confidence, evidence history, misconceptions.
Exit Gate

Integration test: diagnostic loop terminates within configured limits, mastery updates are deterministic on right and wrong answers, and a complete Known/Weak/Unknown profile is output for Stage 04.
