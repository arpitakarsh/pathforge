# DEVELOPMENT.md - Standard Operating Procedure

## 1. Plan Mode Procedure (/plan-comp)

1. Load context in order: AGENTS.md, PROJECT.md, DEVELOPMENT.md, the stage's
   STAGE.md, stage_00 COMPONENT.md files, and direct upstream COMPONENT.md files.
2. Identify inputs, outputs, state dependencies, and data flow.
3. Choose the component stack from the allowed list only (pure Python,
   Python + FastAPI, or TypeScript PERN, with LangChain/LangGraph as a library
   where LLM work is needed) and justify it in writing.
4. Generate COMPONENT.md containing:
   - Purpose and responsibilities
   - Tech stack and justification
   - Input/output data schemas (TypeScript interfaces or Pydantic models)
   - Function signatures and API contracts
   - Dependencies and error handling
5. Generate TASK.md splitting the work into parts, for example:
   Part 1: Core data models and utilities
   Part 2: Primary logic and integration
   Part 3: Unit tests and edge cases
   Each part lists checkbox items.
6. Stop and wait for user approval. Do not write implementation code.

## 2. Build and Test Procedure (/exec-task)

1. Read COMPONENT.md and TASK.md.
2. Work on one Part at a time, in order.
3. Write clean, modular code matching the defined schemas.
4. Write unit tests for each part: normal cases, invalid inputs, boundary cases.
5. Run the tests and confirm zero failures.
6. Tick the completed items in TASK.md.
7. Move to the next part. Stop on any blocker and report it.

## 3. Reconciliation and Finish Procedure (/finish-comp)

1. Run the full test suite for the component.
2. Compare the real code with COMPONENT.md and update any changed signatures
   or types.
3. Verify every item in TASK.md is ticked.
4. Set the component status to DONE in PROGRESS.md.