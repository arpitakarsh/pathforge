
STAGE 01: Ingestion
Objective

Establish ground truth and learner constraints before any concept graph, assessment or scheduling.

Data Flow

01_goal_setup -> 02_learner_baseline -> 03_resource_upload -> 04_parse_classify -> 05_chunk_index -> 06_validated_source_store -> handoff to Stage 02 (01_concept_extraction)

Rules
Allowed stacks only: pure Python, Python + FastAPI, TypeScript PERN. LangChain/LangGraph only as a library.
All persistence goes through stage_00_shared_foundation/01_knowledge_store.
PostgreSQL is the only database.
Components
01_goal_setup - Recommended: TypeScript PERN. Captures target goal, deadline, daily study hours. Validates positive hours and future deadline.
02_learner_baseline - Recommended: TypeScript PERN. Collects self-reported prior knowledge, proficiency estimates, study preferences.
03_resource_upload - Recommended: Python + FastAPI. Accepts books, PDFs, slides, notes, past-year papers (PYQs). Validates type and size, computes content hash for deduplication, registers raw files in the knowledge store.
04_parse_classify - Recommended: pure Python (pypdf/pdfplumber) + LangChain structured classifier. Extracts text, tables, headings with page numbers. Classifies document role: core_textbook, lecture_slides, notes, pyq_paper.
05_chunk_index - Recommended: pure Python. Splits content into chunks respecting heading and table boundaries. Attaches page-level provenance: source_id, page_number, section_heading, chunk_index, doc_role.
06_validated_source_store - Recommended: Python, wrapping the knowledge store. Validates chunks (non-empty, valid page provenance, doc role set), persists them, emits the Stage 01 completion event to the workflow controller.
Exit Gate

Integration test: one study PDF and one PYQ PDF flow end to end into the validated source store with intact page-level provenance and document-role tags.
