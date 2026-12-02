
STAGE 05: Learning Adaptation
Objective

Run daily study sessions with source-grounded explanations and adaptive practice, update mastery and spaced-repetition queues, and trigger replanning when days are missed, topics stay weak, or mock results show gaps.

Data Flow and Loop

01_daily_session_loader -> 02_grounded_learning -> 03_practice_feedback -> 04_session_state_update -> 05_revision_scheduler -> 06_replan_readiness -> (Replan/next day loop: normal next day goes back to 01_daily_session_loader; missed days, persistent weak topics or mock gaps go back to Stage 04 03_priority_scheduling / 04_feasibility_check)

Rules
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN. LangChain/LangGraph only as a library.
Tutoring answers must cite chunk/page IDs from Stage 01 sources (strict grounding).
Mastery update, revision scheduling and readiness rules make ZERO LLM calls.
PostgreSQL is the only database.
Components
01_daily_session_loader - Recommended: TypeScript PERN wrapping the knowledge store. Loads today's concepts, due reviews, mastery states, linked chunk IDs.
02_grounded_learning - Recommended: Python + LangChain/LangGraph via stage_00 03_llm_task_layer. Explanations, worked examples and prerequisite bridges grounded in source chunks with page/chunk citations.
03_practice_feedback - Recommended: hybrid. Deterministic grading in Python or TypeScript plus LangChain rubric/hint runner. Practice from the Question Bank, progressive hints, error explanations with citations.
04_session_state_update - Recommended: pure Python via stage_00 02_deterministic_logic, persisting through the knowledge store. Updates mastery, confidence, time spent, misconceptions.
05_revision_scheduler - Recommended: pure Python via stage_00 02_deterministic_logic. ZERO LLM calls. Computes next review intervals from confidence, recall accuracy and deadline proximity.
06_replan_readiness - Recommended: pure Python for readiness and drift rules, with routing through the workflow controller. Evaluates completion, missed days, persistent Weak concepts and mock performance; routes to next day or to a Stage 04 replan.
Exit Gate

Integration test: a full daily cycle updates mastery and schedules reviews, and a simulated missed day or weak-topic threshold triggers a Stage 04 replan.
