
STAGE 00: Shared Foundation
Objective

Cross-cutting platform layer used by Stages 01 to 05. It provides persistence, deterministic algorithms, LLM task wrappers and workflow routing, so no later stage duplicates them.

Rules
Stage 00 imports nothing from Stages 01 to 05.
All data contracts are typed and versioned.
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN. LangChain/LangGraph only as a library.
PostgreSQL is the only database.
Python and TypeScript components talk only through the knowledge store contract or a documented HTTP/JSON interface.
Components
01_knowledge_store
Recommended: TypeScript PERN (PostgreSQL + Express HTTP/JSON API); final choice justified in COMPONENT.md.
Persists: file metadata, validated source chunks with page-level provenance, concept nodes and prerequisite edges, question bank items, learner knowledge profile (Known/Weak/Unknown + confidence + evidence + misconceptions), study plans, daily session logs.
02_deterministic_logic
Recommended: pure Python (standard library, NetworkX, NumPy). ZERO LLM calls.
Implements: DAG cycle detection, cycle repair and low-confidence edge flagging, topological ordering; deterministic mastery updates with confidence thresholds and hysteresis; priority and time-budget scheduling and feasibility; spaced-repetition interval scheduling.
03_llm_task_layer
Recommended: Python with LangChain/LangGraph as a library.
Provides: structured-output LLM task runners (schema validation, automatic retry on malformed JSON), prompt templates, model routing, grounding guardrails that require chunk/page IDs in responses.
04_workflow_controller
Recommended: TypeScript PERN-compatible or Python state machine; justified in COMPONENT.md.
Coordinates: pipeline state, stage handoffs, retries, and loop routing (Next question in Stage 03, Adjust and Edit in Stage 04, Replan/next day in Stage 05) with max-iteration guards.
Exit Gate

All 4 components pass unit tests covering happy paths, malformed inputs, cyclic graphs, and loop termination limits.
