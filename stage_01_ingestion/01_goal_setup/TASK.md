# TASK.md - stage_01_ingestion/01_goal_setup

## Part 1: Scaffolding, Validation and Migrations

- [x] Create the component package for TypeScript/Node.js with dependencies: express, pg, zod, dotenv; dev dependencies: typescript, ts-node, jest, ts-jest, supertest and matching `@types/*`.
- [x] Add `tsconfig.json` for TypeScript with Jest-compatible `ts-jest` configuration; set `npm test` to use the same runner as `01_knowledge_store` (Jest).
- [x] Add a committed `.env.example` containing `DATABASE_URL`, and ensure the local `.env` is gitignored.
- [x] Add the npm script `migrate` that applies the SQL files in `src/migrations/` in filename order.
- [x] Add the `goals` migration using `CREATE TABLE IF NOT EXISTS` with goal_id UUID primary key, learner_id UUID not null, goal TEXT not null, deadline DATE not null, daily_study_hours NUMERIC not null with CHECK (> 0 and <= 24), created_at TIMESTAMPTZ not null.
- [x] Implement the Zod create-goal schema: learner_id UUID; goal trimmed and non-empty; deadline YYYY-MM-DD; daily_study_hours a positive number, decimals allowed, at most 24.
- [x] Implement deadline validation that checks a real calendar date with UTC methods and requires it to be strictly after today, where today is the UTC date from the clock.
- [x] Implement the partial patch schema limited to goal, deadline and daily_study_hours.
- [x] Write unit tests for schema validation: valid input, blank goal, malformed UUID, impossible calendar date, deadline equal to today, deadline in the past, zero hours, negative hours, hours above 24, and decimal hours accepted.
- [x] Run `npm test` and confirm all Part 1 tests pass.

## Part 2: Database Layer and Endpoints

- [x] Implement the PostgreSQL pool from `DATABASE_URL`.
- [x] Implement the goals repository: insert a goal, find a goal by goal_id, and update goal, deadline and daily_study_hours; convert `daily_study_hours` from the `pg` NUMERIC string with `Number()`, and select `to_char(deadline, 'YYYY-MM-DD') AS deadline` so the returned `deadline` is a `YYYY-MM-DD` string with no timezone shift.
- [x] Implement `createApp({ clock })` with `clock` defaulting to `() => new Date()`, mounting routes under `/api/v1`.
- [x] Implement `POST /goals` returning 201 with GoalMetadata and a Location header.
- [x] Implement `GET /goals/:goal_id` returning 200 with GoalMetadata, 400 VALIDATION_ERROR for an invalid UUID, and 404 GOAL_NOT_FOUND when missing.
- [x] Implement `PATCH /goals/:goal_id` accepting only goal, deadline and daily_study_hours, validating the merged result, returning 400 VALIDATION_ERROR for an empty body or invalid UUID, and 404 GOAL_NOT_FOUND when missing.
- [x] Write integration tests against the real local PostgreSQL database: apply migrations first.
- [x] Add an explicit test isolation step: each test deletes only the rows it created by the `goal_ids` it captured (never `TRUNCATE` or wipe the `goals` table, since the same database also holds `01_knowledge_store` data).
- [x] Include the POST happy path integration test, asserting 201, the Location header and the returned GoalMetadata.
- [x] Add integration tests for GET and PATCH success, invalid UUID, missing goal and empty PATCH body.
- [x] Run `npm test` and confirm all Part 2 tests pass.

## Part 3: Error Middleware and End-to-End Test

- [x] Implement the centralized error middleware returning `{ error: { code, message, details? } }`.
- [x] Return 404 for any unknown route.
- [x] Return 500 INTERNAL_ERROR with no stack trace for unexpected failures.
- [x] Write error tests covering the 400 VALIDATION_ERROR shape, the 404 GOAL_NOT_FOUND shape, the unknown-route 404 and the 500 INTERNAL_ERROR shape.
- [x] Write one end-to-end test that creates a goal with POST and then fetches it with GET, asserting the same GoalMetadata is returned.
- [x] Run `npm test` and confirm all Part 3 tests pass.
