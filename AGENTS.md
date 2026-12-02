# AGENTS.md - Global Execution Governance and System Rules

## 1. Core Operating Principles

1. Plan Before Code: Never generate code without an approved COMPONENT.md and
   TASK.md created via /plan-comp.
2. Context Order: Read files strictly in this order:
   1. AGENTS.md
   2. PROJECT.md
   3. DEVELOPMENT.md
   4. Active stage STAGE.md
   5. Active component COMPONENT.md and TASK.md
   6. Upstream component COMPONENT.md specs
3. Component-First Tech Stack Rule: Select the stack component by component.
   Allowed stacks only:
   - Python: pure Python, or FastAPI as the only web framework.
   - TypeScript: the PERN stack only (PostgreSQL, Express, React, Node.js).
   LangChain/LangGraph may be used as a library inside either stack for LLM
   tasks. Do not introduce any other framework (no Django, Flask, NestJS,
   Next.js, Fastify, etc.) without asking the user. Justify every choice in
   COMPONENT.md.
4. Deterministic Separation Invariant: Never use LLMs for deterministic
   operations (topological sort, DAG cycle detection, mastery formulas, spacing
   interval calculations, explicit state routing). Use plain TypeScript/Python.
5. Shared Foundation Boundary: All DB access, vector storage, deterministic math
   primitives, LLM client wrappers, and state routers must be imported from
   stage_00_shared_foundation. Never reimplement base infrastructure inside
   Stage 01-05 components.
6. Part-Based Execution: Implement components in parts (Part 1, Part 2, ...) as
   defined in TASK.md. Each part must have passing unit tests before the next
   part starts.
7. Post-Test Reconciliation: After implementation, reconcile COMPONENT.md
   signatures and schemas with the actual code so downstream context is accurate.
## 2. Dynamic Stack Selection Standards

- Pure Python (standard library, NetworkX, NumPy): graph algorithms, math,
  scheduling, spaced repetition, data pipelines, document parsing.
- Python + FastAPI: any Python component that must expose an HTTP API.
- TypeScript PERN (PostgreSQL, Express, React, Node.js): API services, state
  routing, forms and screens (React), validation, and data persistence.
- LangChain / LangGraph (inside Python or TypeScript): structured extraction,
  rubric evaluation, question generation, and tutoring loops only.
- Deterministic components (graphs, mastery math, scheduling, spaced
  repetition, state routing) must make zero LLM calls.
- Database: PostgreSQL is the only database. Do not use SQLite or any other database. All persistence goes through stage_00_shared_foundation/01_knowledge_store
- Components in different stacks talk only through the stage_00 knowledge
  store contract or a documented HTTP/JSON interface.

## 3. Communication and Status Protocols

- Update PROGRESS.md when starting a component (IN_PROGRESS) and when finishing
  it (DONE).
- If a blocking bug or schema mismatch occurs during /exec-task, stop
  immediately and tell the user, showing a structural diff.
- Never run destructive commands (deleting folders, git reset --hard) without
  asking the user first.
- Never write API keys or secrets into any file. Use environment variables.