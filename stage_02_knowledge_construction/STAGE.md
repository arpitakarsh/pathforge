
STAGE 02: Knowledge Construction
Objective

Turn validated source chunks and PYQ documents into a validated concept DAG, source-linked anchors, normalized PYQ topic weights, and a precomputed Question Bank.

Data Flow

01_concept_extraction -> 02_prerequisite_mapping -> 03_graph_validation -> 04_optional_user_review -> 05_source_linking -> 06_pyq_analysis -> 07_question_bank -> handoff to Stage 03 (01_diagnostic_selector)

Rules
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN. LangChain/LangGraph only as a library.
Graph validation makes ZERO LLM calls.
No orphan concepts: every concept links to a valid source chunk and sits in a valid DAG.
PostgreSQL is the only database.
Components
01_concept_extraction - Recommended: Python + LangChain structured output. Extracts concepts, deduplicates names into canonical nodes.
02_prerequisite_mapping - Recommended: Python + LangChain structured output. Infers prerequisite edges (prerequisite_concept_id -> target_concept_id) with confidence scores.
03_graph_validation - Recommended: pure Python (NetworkX) via stage_00 02_deterministic_logic. ZERO LLM calls. Detects cycles, repairs or flags cyclic and low-confidence edges, prunes invalid edges, guarantees a DAG.
04_optional_user_review - Recommended: TypeScript PERN (Express API for inspect and patch operations; React only if a UI is requested). Lets the learner confirm, rename, merge or adjust concepts and edges.
05_source_linking - Recommended: pure Python. Maps each concept to supporting chunk IDs and page numbers in the knowledge store.
06_pyq_analysis - Recommended: Python + LangChain for concept tagging, pure Python for weight normalization. Maps PYQ questions to concepts and computes normalized weights (0.0 to 1.0).
07_question_bank - Recommended: Python + LangChain/LangGraph batch generation. Generates diagnostic and practice items (MCQ, numerical, open-ended with rubric and source chunk citations) and persists them.
Exit Gate

Integration test: concepts form a cycle-free DAG, every concept links to valid source chunks, PYQ weights are normalized, Question Bank items are persisted for Stage 03.
