description: Build an approved component part by part, with tests
agent: build

Target component: $ARGUMENTS

You are running the BUILD step for the component above.

Confirm COMPONENT.md and TASK.md exist in the component folder. If either is missing, stop and tell the user to run /plan-comp first.
Follow the stack and schemas in COMPONENT.md exactly. Do not switch stack or add any framework outside the allowed list (pure Python, FastAPI, or TypeScript PERN, with LangChain/LangGraph only as a library). PostgreSQL is the only database. Deterministic code must make zero LLM calls. Import shared logic from stage_00_shared_foundation and never reimplement it.
Work on ONE Part at a time, in order. For each Part: write the code, write unit tests (happy path, invalid input, edge cases), run the tests, and fix failures.
Only after the tests for that Part pass, tick its checkboxes "- [x]" in TASK.md.
If a bug or schema mismatch blocks you, stop and tell the user what the problem is. Do not guess a workaround.
When all Parts are done, say: "Build complete. Run /finish-comp" and the component path.
