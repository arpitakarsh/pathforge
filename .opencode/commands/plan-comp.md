description: Plan a component - writes COMPONENT.md and TASK.md, then stops for approval
agent: build

Target component: $ARGUMENTS

You are running the PLAN step for the component above. Do NOT write any implementation code.

Read these files in this order: AGENTS.md, PROJECT.md, DEVELOPMENT.md, PROGRESS.md, the STAGE.md of the target component's stage, all COMPONENT.md files under stage_00_shared_foundation that exist, and the COMPONENT.md of every direct upstream component that exists.
Choose the tech stack ONLY from the allowed list: pure Python, Python + FastAPI, or TypeScript PERN (PostgreSQL, Express, React, Node.js). LangChain/LangGraph is allowed only as a library inside one of those. No other framework. PostgreSQL is the only database. Deterministic components must make zero LLM calls.
Write COMPONENT.md in the target component folder with: purpose, chosen stack and justification, input and output schemas, function signatures or API contracts, upstream and downstream dependencies, error handling, and how it uses stage_00.
Write TASK.md in the same folder with: Part 1, Part 2, ... Each part has checkbox items "- [ ]" and the exact tests it needs (happy path, invalid input, edge cases).
Set this component to IN_PROGRESS in PROGRESS.md.
STOP. Print a short summary of the stack, the schemas, and the list of parts. Then say exactly: "APPROVAL REQUIRED. Review COMPONENT.md and TASK.md, then run /exec-task". Do not continue until the user approves.
