# COMPONENT.md - stage_01_ingestion/01_goal_setup

## Purpose and Responsibilities

The goal setup component is the first step of Stage 01. It captures the
learner's target goal, deadline and daily study hours, validates them, and
persists them as goal metadata so later components can reference a stable
`goal_id`.

Responsibilities:
- Validate goal input: learner id, goal text, deadline and daily study hours.
- Persist goal metadata in this component's own `goals` table.
- Expose goal creation, retrieval and update over a versioned HTTP/JSON API.
- Hand the created `goal_id` and `learner_id` to the workflow controller:
  the caller passes `goal_id` and `learner_id` to the workflow controller
  `create_run`. No events and no artifacts dict are produced by this component.

Out of scope: no learner baseline, no document handling, no LLM calls, no
delete route, no goal listing route.

## Tech Stack and Justification

- Language/Runtime: TypeScript / Node.js
- Web framework: Express
- Database: PostgreSQL, accessed with the `pg` driver (connection pool)
- Validation: Zod
- Testing: Jest + ts-jest + supertest, the same runner as
  `stage_00_shared_foundation/01_knowledge_store`
- Configuration: `DATABASE_URL` read from a gitignored `.env`; a committed
  `.env.example` documents the variable. No secrets are committed.
- Migrations: an npm script `migrate` that applies the SQL files in
  `src/migrations/` using `CREATE TABLE IF NOT EXISTS`.

Justification:
- STAGE.md recommends TypeScript PERN for 01_goal_setup (goal, deadline,
  daily hours; validate positive hours and a future deadline).
- AGENTS.md permits TypeScript only as the PERN stack; Express, Node.js and
  PostgreSQL are within that allowance.
- The work is deterministic input validation and persistence. No LLM is used,
  and no SQLite or other database is used.

## Database Ownership

This component owns its own table in the same local PostgreSQL database. It
does not call `stage_00_shared_foundation/01_knowledge_store` and does not
change that component.

Table `goals`:

```sql
CREATE TABLE IF NOT EXISTS goals (
  goal_id           UUID PRIMARY KEY,
  learner_id        UUID NOT NULL,
  goal              TEXT NOT NULL,
  deadline          DATE NOT NULL,
  daily_study_hours NUMERIC NOT NULL
                    CHECK (daily_study_hours > 0 AND daily_study_hours <= 24),
  created_at        TIMESTAMPTZ NOT NULL
);
```

## Module Layout

```
src/
  config.ts                    # dotenv loading; getDatabaseUrl()
  db.ts                        # pg Pool built from DATABASE_URL
  types.ts                     # CreateGoalInput, UpdateGoalInput, GoalMetadata, ApiError
  validation/deadline.ts       # utcToday, parseUtcCalendarDate, isDeadlineStrictlyAfterTodayUtc
  schemas/goals.schemas.ts     # goalIdSchema, createGoalSchema(clock), updateGoalSchema(clock)
  repositories/goals.repository.ts  # create, findById, update
  errors.ts                    # AppError, ValidationError, GoalNotFoundError, RouteNotFoundError
  middleware/asyncHandler.ts   # forwards rejected promises to Express
  middleware/errorHandler.ts   # notFoundHandler + errorHandler
  routes/goals.routes.ts       # createGoalsRouter(clock), mounted at /api/v1
  app.ts                       # createApp({ clock })
  index.ts                     # listen on PORT
  migrations/001_create_goals.sql
scripts/
  migrate.ts                   # applyMigrations(pool); npm run migrate entry point
```

## Data Schemas (TypeScript)

Input for `POST /api/v1/goals`:

```ts
export interface CreateGoalInput {
  learner_id: string;        // UUID
  goal: string;              // trimmed, non-empty
  deadline: string;          // YYYY-MM-DD; real calendar date, strictly after today (UTC)
  daily_study_hours: number; // > 0, decimals allowed, <= 24
}
```

Input for `PATCH /api/v1/goals/:goal_id`:

```ts
export interface UpdateGoalInput {
  goal?: string;              // trimmed, non-empty
  deadline?: string;          // same rules as create
  daily_study_hours?: number; // same rules as create
}
```

Only `goal`, `deadline` and `daily_study_hours` may be patched. An empty body
is rejected. The partial input is merged with the stored goal and the merged
result is validated with the same rules as create.

Output `GoalMetadata`:

```ts
export interface GoalMetadata {
  goal_id: string;           // UUID
  learner_id: string;        // UUID
  goal: string;
  deadline: string;          // YYYY-MM-DD
  daily_study_hours: number; // decimal
  created_at: string;        // ISO 8601
}
```

Error shape:

```ts
export interface ApiError {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}
```

## Repository Contract

The goals repository reads and writes the `goals` table through the `pg` pool.

```ts
create(input: CreateGoalInput, clock: () => Date): Promise<GoalMetadata>;
findById(goal_id: string): Promise<GoalMetadata | null>;
update(goal_id: string, changes: UpdateGoalInput, clock: () => Date): Promise<GoalMetadata | null>;
```

`create` generates `goal_id` with `randomUUID()` and sets `created_at` from the
clock. `update` changes only the supplied `goal`, `deadline` and/or
`daily_study_hours`; it never changes `created_at` (its `clock` parameter is
unused and kept for signature symmetry). With no change fields, `update`
returns `findById(goal_id)`.

Value mapping rules:
- PostgreSQL `NUMERIC` is returned by `pg` as a string (for example `"1.50"`).
  The repository must convert `daily_study_hours` with `Number()` before
  returning `GoalMetadata`.
- PostgreSQL `DATE` is returned by `pg` as a JavaScript `Date`, which can shift
  across timezones. The repository must select
  `to_char(deadline, 'YYYY-MM-DD') AS deadline` so `GoalMetadata.deadline` is a
  `YYYY-MM-DD` string with no timezone shift.
- `created_at` is returned as an ISO 8601 string.

## Function Signatures and API Contracts

Application factory:

```ts
export interface CreateAppOptions {
  clock?: () => Date;
}

export function createApp(options: CreateAppOptions = {}): express.Express;
```

`clock` defaults to `() => new Date()`. "Today" is the UTC date derived from
the clock, and the deadline must be strictly after that UTC date. Deadline
calendar validity is checked with UTC methods.

All routes are under `/api/v1`. Every response body is JSON. Request bodies
are validated with strict Zod schemas: unknown fields are rejected with 400
`VALIDATION_ERROR`. `:goal_id` is validated as a UUID; an invalid UUID returns
HTTP 400 `VALIDATION_ERROR` with message `Invalid goal_id`.

- `POST /goals`
  - Body: `CreateGoalInput`.
  - Success: HTTP 201 with `GoalMetadata` and a `Location` header of
    `/api/v1/goals/{goal_id}`.
  - Invalid body: HTTP 400 `VALIDATION_ERROR` with message
    `Invalid goal input` and Zod issues in `details`.
- `GET /goals/:goal_id`
  - Success: HTTP 200 with `GoalMetadata`.
  - Invalid UUID: HTTP 400 `VALIDATION_ERROR`.
  - Unknown goal: HTTP 404 `GOAL_NOT_FOUND`.
- `PATCH /goals/:goal_id`
  - Body: `UpdateGoalInput` (at least one of `goal`, `deadline`,
    `daily_study_hours`; only those fields).
  - The partial body is merged with the stored `learner_id`, `goal`, `deadline`
    and `daily_study_hours`, and the merged result is validated with the same
    rules as create.
  - Success: HTTP 200 with the updated `GoalMetadata`.
  - Empty body, unknown field or invalid merged result: HTTP 400
    `VALIDATION_ERROR` with message `Invalid goal update` (or
    `Invalid goal_id` for a bad UUID) and Zod issues in `details`.
  - Invalid UUID: HTTP 400 `VALIDATION_ERROR`.
  - Unknown goal: HTTP 404 `GOAL_NOT_FOUND`.

Other behavior:
- Any unknown route returns HTTP 404 with body
  `{ "error": { "code": "NOT_FOUND", "message": "Route not found" } }`.
- Unexpected failures return HTTP 500 with body
  `{ "error": { "code": "INTERNAL_ERROR", "message": "Internal server error" } }`
  and no stack trace.
- There is no `DELETE` route and no list route. There is no 409 rule.

## Dependencies and Error Handling

Runtime dependencies: `express`, `pg`, `zod`, `dotenv`.
Dev dependencies: `typescript`, `ts-node`, `jest`, `ts-jest`, `supertest`,
`@types/node`, `@types/express`, `@types/jest`, `@types/pg`,
`@types/supertest`.

Error handling:
- Zod validation failures produce HTTP 400 `VALIDATION_ERROR` with the
  standardized error shape and the Zod issues in `details`.
- Missing goals produce HTTP 404 `GOAL_NOT_FOUND` with message
  `Goal not found`.
- A centralized Express error middleware returns HTTP 500 `INTERNAL_ERROR`
  for unexpected failures and never exposes a stack trace.
- Tests run against the real local PostgreSQL database and apply the migrations
  first. Each test deletes only the rows it created, identified by the
  `goal_ids` it captured; it never wipes the `goals` table, because the same
  database also holds `01_knowledge_store` data.
