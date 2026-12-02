# COMPONENT.md - stage_00_shared_foundation/01_knowledge_store

## Purpose and Responsibilities

The knowledge store is the single source of truth and persistence layer for the entire PATHFORGE system. It is the only component allowed to own database access and vector storage. All other stages (01-05) must either import persistence from this component or talk to it exclusively through its typed, versioned HTTP/JSON contract. Stage 00 imports nothing from Stages 01-05.

Responsibilities:
- Persist file metadata for uploaded study resources.
- Persist validated source chunks with page-level provenance (source id + page number + chunk id) and a vector embedding for semantic retrieval.
- Persist concept nodes and prerequisite edges (a validated Directed Acyclic Graph).
- Persist question bank items with metadata, rubric, and tagging.
- Persist the learner knowledge profile (Known / Weak / Unknown + confidence + evidence + misconceptions).
- Persist study plans and daily session logs.
- Expose a versioned HTTP/JSON API (Express) so Python and TypeScript components in other stacks can interoperate.
- Enforce typed, versioned data contracts (TypeScript interfaces mirrored by Zod validation schemas).
- Never perform deterministic graph math, mastery math, scheduling, or LLM calls — those belong to 02_deterministic_logic and 03_llm_task_layer respectively.

## Tech Stack and Justification

- Language/Runtime: TypeScript / Node.js
- Web framework: Express (HTTP/JSON API)
- Database: PostgreSQL (the only database permitted; AGENTS.md and STAGE.md forbid SQLite/other DBs)
- DB client: `pg` (node-postgres) connection pool
- Validation: Zod
- Migrations: plain SQL migration files applied against PostgreSQL
- Testing: Jest + ts-jest + supertest
- Dev tooling: TypeScript compiler, ts-node, eslint, prettier

Justification:
- STAGE.md explicitly recommends TypeScript PERN (PostgreSQL + Express HTTP/JSON API) for 01_knowledge_store.
- AGENTS.md mandates PostgreSQL as the only database and requires all persistence to route through the stage_00 knowledge store contract.
- Python and TypeScript components in Stages 01-05 must talk through the knowledge store's HTTP/JSON interface, so a language-agnostic REST API is the correct boundary.

## Module Structure

```
src/
  config.ts            # dotenv loading; validates DATABASE_URL at startup
  db.ts                # pg connection pool + healthCheck()
  errors.ts            # KnowledgeStoreError, NotFoundError (404), ConflictError (409), ValidationError (400)
  types.ts             # v1 TypeScript interfaces (FileMetadata, SourceChunk, ConceptNode, PrerequisiteEdge,
                       # RubricItem, QuestionBankItem, KnowledgeProfile, DayPlan, StudyPlan, DailySessionLog)
  schemas/index.ts     # Zod schemas + create/partial/full schemas per entity + `schemas` export map
  migrations/001_initial.sql   # SQL: pgvector + pgcrypto extensions, 8 tables, FKs, indexes
  migrations/002_add_provenance_fields.sql   # SQL: files.content_hash (unique when not null) + files.doc_role; source_chunks.section_heading + source_chunks.doc_role; idempotent
  repositories/        # CRUD layer per entity (pg pool)
    files.repository.ts, chunks.repository.ts, concepts.repository.ts, edges.repository.ts,
    questions.repository.ts, profile.repository.ts, plans.repository.ts, sessions.repository.ts,
    index.ts
  routes/              # Express routers per entity, mounted under /api/v1
    files.ts, chunks.ts, concepts.ts, edges.ts, questions.ts, profile.ts, plans.ts, sessions.ts,
    index.ts
  middleware/
    errorHandler.ts    # centralized error middleware -> standardized JSON error shape
    validation.ts      # validate(schema, source) + asyncHandler wrappers
  index.ts             # server entry: health check + createApp().listen()
  app.ts               # createApp(): helmet, cors, json, /api/v1 routes, 404, errorHandler
scripts/
  migrate.ts           # applies every src/migrations/*.sql in filename order (001_initial.sql, then 002_add_provenance_fields.sql); idempotent, safe to run twice
```

## Data Schemas (versioned v1, TypeScript interfaces)

```ts
export type FileStatus = 'uploaded' | 'parsing' | 'indexed' | 'failed';
export type ConceptStatus = 'known' | 'weak' | 'unknown';
export type PlanStatus = 'draft' | 'locked' | 'archived';
export type DocRole = 'core_textbook' | 'lecture_slides' | 'notes' | 'pyq_paper';

export interface FileMetadata {
  file_id: string;            // UUID
  original_name: string;
  storage_path: string;       // object key in the S3-compatible object storage (NOT a local path); no cloud code in this component;
                              // storage client built later in stage_01_ingestion/03_resource_upload; keys come from .env (never stored in files)
  content_hash: string | null; // e.g. sha256 digest for deduplication; unique when not null (partial unique index); null = no hash recorded
  doc_role: DocRole | null;   // document role classification; null = unclassified
  mime_type: string;
  size_bytes: number;
  uploaded_at: string;        // ISO 8601
  status: FileStatus;
}

export interface SourceChunk {
  chunk_id: string;           // UUID
  source_id: string;          // references FileMetadata.file_id (source anchor)
  page_number: number;        // 1-based page number within source
  chunk_index: number;        // order index of this chunk within the page
  text: string;
  section_heading: string | null; // heading of the section this chunk came from; null = none
  doc_role: DocRole | null;   // document role of the parent document; null = unclassified
  embedding: number[];        // vector embedding
  embedding_model: string;
  created_at: string;         // ISO 8601
}

export interface ConceptNode {
  concept_id: string;         // UUID
  source_id: string;          // anchor to a source file/chunk (source provenance)
  name: string;
  definition: string;
  difficulty: number;         // 0-1
  status: ConceptStatus;
  created_at: string;         // ISO 8601
  updated_at: string;         // ISO 8601
}

export interface PrerequisiteEdge {
  edge_id: string;            // UUID
  from_concept_id: string;    // prerequisite concept id
  to_concept_id: string;      // dependent concept id
  confidence: number;         // 0-1
  created_at: string;         // ISO 8601
}

export interface RubricItem {
  criterion: string;
  points: number;
}

export interface QuestionBankItem {
  question_id: string;        // UUID
  concept_id: string;         // references ConceptNode.concept_id
  source_chunk_id: string;    // grounding anchor (chunk id)
  question_text: string;
  answer_text: string;
  rubric: RubricItem[];
  difficulty: number;         // 0-1
  tags: string[];
  created_at: string;         // ISO 8601
}

export interface KnowledgeProfile {
  learner_id: string;         // UUID
  concept_id: string;         // references ConceptNode.concept_id
  status: ConceptStatus;
  confidence: number;         // 0-1
  evidence: string[];         // supporting chunk ids
  misconceptions: string[];
  updated_at: string;         // ISO 8601
}

export interface DayPlan {
  day: number;
  concept_ids: string[];
  question_ids: string[];
  estimated_minutes: number;
}

export interface StudyPlan {
  plan_id: string;            // UUID
  learner_id: string;         // UUID
  goal_id: string;            // UUID
  concepts: string[];         // concept ids in target order
  daily_schedule: DayPlan[];  // per-day plans
  status: PlanStatus;
  created_at: string;         // ISO 8601
  updated_at: string;         // ISO 8601
}

export interface DailySessionLog {
  session_id: string;         // UUID
  learner_id: string;         // UUID
  plan_id: string;            // UUID
  date: string;               // YYYY-MM-DD
  tasks_completed: string[];  // concept/question ids
  time_spent_minutes: number;
  mastery_updates: Record<string, number>; // concept_id -> new confidence
  created_at: string;         // ISO 8601
}
```

## Repository Function Signatures

All repository functions are async and use the shared `pg` pool (`src/db.ts`). Missing records return `null`; deletes return `boolean`.

**filesRepository**
- `create(data: { original_name, storage_path, content_hash?, doc_role?, mime_type, size_bytes, status? }): Promise<FileMetadata>` (content_hash/doc_role default null; duplicate non-null content_hash -> PostgreSQL 23505 -> HTTP 409)
- `findAll(filter?: { status? }): Promise<FileMetadata[]>`
- `findById(file_id): Promise<FileMetadata | null>`
- `update(file_id, data: Partial<{original_name, storage_path, content_hash, doc_role, mime_type, size_bytes, status}>): Promise<FileMetadata | null>`
- `delete(file_id): Promise<boolean>`

**chunksRepository**
- `create(data: { source_id, page_number, chunk_index, text, section_heading?, doc_role?, embedding: number[], embedding_model }): Promise<SourceChunk>` (section_heading/doc_role default null)
- `findAll(filter?: { source_id?, page_number? }): Promise<SourceChunk[]>`
- `findById(chunk_id): Promise<SourceChunk | null>`
- `delete(chunk_id): Promise<boolean>`
- `search(queryEmbedding: number[], opts?: { top_k?, source_id? }): Promise<SourceChunk[]>` (pgvector cosine `<=>`)

**conceptsRepository**
- `create(data: { source_id, name, definition, difficulty?, status? }): Promise<ConceptNode>`
- `findAll(filter?: { source_id?, status? }): Promise<ConceptNode[]>`
- `findById(concept_id): Promise<ConceptNode | null>`
- `update(concept_id, data: Partial<{source_id, name, definition, difficulty, status}>): Promise<ConceptNode | null>`
- `delete(concept_id): Promise<boolean>`

**edgesRepository**
- `create(data: { from_concept_id, to_concept_id, confidence? }): Promise<PrerequisiteEdge>` (unique constraint on from/to pair)
- `findAll(filter?: { concept_id? }): Promise<PrerequisiteEdge[]>`
- `findById(edge_id): Promise<PrerequisiteEdge | null>`
- `delete(edge_id): Promise<boolean>`
- `findEdgesBetween(from_concept_id, to_concept_id): Promise<PrerequisiteEdge[]>`

**questionsRepository**
- `create(data: { concept_id, source_chunk_id, question_text, answer_text, rubric, difficulty?, tags? }): Promise<QuestionBankItem>`
- `findAll(filter?: { concept_id?, tags? }): Promise<QuestionBankItem[]>`
- `findById(question_id): Promise<QuestionBankItem | null>`
- `update(question_id, data: Partial<{concept_id, source_chunk_id, question_text, answer_text, rubric, difficulty, tags}>): Promise<QuestionBankItem | null>`
- `delete(question_id): Promise<boolean>`

**profileRepository**
- `upsert(data: { learner_id, concept_id, status, confidence?, evidence?, misconceptions? }): Promise<KnowledgeProfile>` (ON CONFLICT learner_id,concept_id)
- `findAll(filter?: { learner_id? }): Promise<KnowledgeProfile[]>`
- `findByLearnerAndConcept(learner_id, concept_id): Promise<KnowledgeProfile | null>`
- `update(learner_id, concept_id, data: Partial<{status, confidence, evidence, misconceptions}>): Promise<KnowledgeProfile | null>`

**plansRepository**
- `create(data: { learner_id, goal_id, concepts, daily_schedule, status? }): Promise<StudyPlan>`
- `findAll(filter?: { learner_id?, status? }): Promise<StudyPlan[]>`
- `findById(plan_id): Promise<StudyPlan | null>`
- `update(plan_id, data: Partial<{learner_id, goal_id, concepts, daily_schedule, status}>): Promise<StudyPlan | null>`
- `delete(plan_id): Promise<boolean>`

**sessionsRepository**
- `create(data: { learner_id, plan_id, date, tasks_completed?, time_spent_minutes?, mastery_updates? }): Promise<DailySessionLog>`
- `findAll(filter?: { learner_id?, date? }): Promise<DailySessionLog[]>`
- `findById(session_id): Promise<DailySessionLog | null>`

## Function Signatures and API Contracts

All routes are versioned under `/api/v1`. Every response body is JSON. Error responses use the shape `{ error: { code: string; message: string; details?: unknown } }`. POST creates return HTTP 201; successful GET/PATCH/DELETE return HTTP 200; missing records return HTTP 404; Zod validation failures return HTTP 400; unique/constraint violations return HTTP 409; unexpected failures return HTTP 500 (no stack traces leaked).

### Files
- `POST /files`                   -> FileMetadata (201; validate mime type and size; optional `content_hash`, `doc_role`; invalid `doc_role` -> 400; duplicate non-null `content_hash` -> 409)
- `GET /files`                    -> FileMetadata[] (200; optional `?status=` filter)
- `GET /files/:file_id`           -> FileMetadata (200; 404 if missing)
- `PATCH /files/:file_id`         -> FileMetadata (200; partial update incl. `content_hash`, `doc_role`; 404 if missing; invalid `doc_role` -> 400; duplicate non-null `content_hash` -> 409)
- `DELETE /files/:file_id`        -> { ok: true } (200; 404 if missing)

### Source chunks
- `POST /chunks`                  -> SourceChunk (201; create with embedding; optional `section_heading`, `doc_role`; invalid `doc_role` -> 400)
- `GET /chunks`                   -> SourceChunk[] (200; filter `?source_id=`, `?page_number=`)
- `GET /chunks/:chunk_id`         -> SourceChunk (200; 404 if missing)
- `GET /chunks/search`            -> SourceChunk[] (200; vector search: `?embedding=` (comma-separated numbers), `?top_k=`, `?source_id=`; 400 if `embedding` missing; text `?q=` is rejected — text embedding is the LLM task layer's responsibility)
- `DELETE /chunks/:chunk_id`      -> { ok: true } (200; 404 if missing)

### Concepts
- `POST /concepts`                -> ConceptNode (201)
- `GET /concepts`                 -> ConceptNode[] (200; filter `?source_id=`, `?status=`)
- `GET /concepts/:concept_id`     -> ConceptNode (200; 404 if missing)
- `PATCH /concepts/:concept_id`   -> ConceptNode (200; partial update; 404 if missing)
- `DELETE /concepts/:concept_id`  -> { ok: true } (200; 404 if missing)

### Prerequisite edges
- `POST /edges`                   -> PrerequisiteEdge (201; 409 on duplicate edge or FK violation)
- `GET /edges`                    -> PrerequisiteEdge[] (200; filter `?concept_id=`)
- `GET /edges/:edge_id`           -> PrerequisiteEdge (200; 404 if missing)
- `DELETE /edges/:edge_id`        -> { ok: true } (200; 404 if missing)

### Question bank
- `POST /questions`               -> QuestionBankItem (201)
- `GET /questions`                -> QuestionBankItem[] (200; filter `?concept_id=`, `?tags=` (comma-separated))
- `GET /questions/:question_id`   -> QuestionBankItem (200; 404 if missing)
- `PATCH /questions/:question_id` -> QuestionBankItem (200; partial update; 404 if missing)
- `DELETE /questions/:question_id` -> { ok: true } (200; 404 if missing)

### Knowledge profile
- `POST /profile`                 -> KnowledgeProfile (201; upsert by learner_id + concept_id)
- `GET /profile`                  -> KnowledgeProfile[] (200; filter `?learner_id=`)
- `GET /profile/:learner_id/:concept_id` -> KnowledgeProfile (200; 404 if missing)
- `PATCH /profile/:learner_id/:concept_id` -> KnowledgeProfile (200; partial update; 404 if missing)

### Study plans
- `POST /plans`                   -> StudyPlan (201)
- `GET /plans`                    -> StudyPlan[] (200; filter `?learner_id=`, `?status=`)
- `GET /plans/:plan_id`           -> StudyPlan (200; 404 if missing)
- `PATCH /plans/:plan_id`         -> StudyPlan (200; partial update; 404 if missing)
- `DELETE /plans/:plan_id`        -> { ok: true } (200; 404 if missing)

### Daily session logs
- `POST /sessions`                -> DailySessionLog (201)
- `GET /sessions`                 -> DailySessionLog[] (200; filter `?learner_id=`, `?date=`)
- `GET /sessions/:session_id`     -> DailySessionLog (200; 404 if missing)

## Dependencies and Error Handling

Dependencies: `express`, `pg`, `zod`, `dotenv`, `cors`, `helmet` (runtime); `typescript`, `ts-node`, `eslint`, `prettier`, `jest`, `ts-jest`, `@types/*`, `supertest`, `@types/supertest` (dev).

Error handling:
- Centralized Express error-middleware (`src/middleware/errorHandler.ts`); all errors return the standardized JSON error shape.
- `KnowledgeStoreError` subclasses map to HTTP status: `NotFoundError` -> 404, `ConflictError` -> 409, `ValidationError` -> 400.
- PostgreSQL unique violation (23505) -> HTTP 409 `CONFLICT`.
- PostgreSQL foreign key violation (23503) -> HTTP 400 `FOREIGN_KEY_VIOLATION`.
- Unexpected failure -> HTTP 500 `INTERNAL_ERROR` (no stack traces leaked to client).
- Repository layer throws typed domain errors mapped to HTTP status by the middleware.
- Route parameters validated via Zod (`validate(schema, source)` middleware); async route handlers wrapped with `asyncHandler` to forward rejections to the error middleware.
