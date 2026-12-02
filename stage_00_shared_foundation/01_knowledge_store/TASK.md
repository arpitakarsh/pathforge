# TASK.md - stage_00_shared_foundation/01_knowledge_store

Status: PENDING (awaiting user approval)

## Part 1: Project setup, database schema, and connection layer
- [x] Initialize Node.js/TypeScript project (tsconfig.json, package.json, eslint/prettier)
- [x] Configure dotenv; require `DATABASE_URL` (PostgreSQL) at startup
- [x] Set up `pg` connection pool with a startup health check
- [x] Create SQL migration files for tables: files, source_chunks (with embedding column), concepts, prerequisite_edges, question_bank, knowledge_profile, study_plans, daily_sessions; include foreign keys and indexes
- [x] Add Zod validation schemas mirroring every v1 data contract (FileMetadata, SourceChunk, ConceptNode, PrerequisiteEdge, QuestionBankItem, KnowledgeProfile, StudyPlan, DailySessionLog)
- [x] Write repository layer (CRUD) for each entity using the pg pool
- [x] Run migration against a test PostgreSQL instance; confirm tables created

## Part 2: Express API layer and vector retrieval
- [x] Create Express app with CORS, helmet, JSON body parsing
- [x] Mount versioned routes under `/api/v1` for files, chunks, concepts, edges, questions, profile, plans, sessions
- [x] Implement semantic/vector search endpoint on chunks (cosine similarity / pgvector or SQL fallback)
- [x] Add request-validation middleware using the Zod schemas
- [x] Add centralized error-handling middleware returning standardized JSON error shape (400/404/409/500)
- [x] Wire repository layer into route handlers

## Part 3: Unit tests and edge cases
- [x] Tests for each repository CRUD operation: happy path, missing record (404), duplicate constraint (409)
- [x] Tests for each API endpoint: 200 success, 400 validation failure, 404 not found, 409 conflict
- [x] Tests for vector search: empty result set, top_k limit, source_id filter
- [x] Tests for DAG integrity helpers: edge references valid concepts, cycle-rejection path
- [x] Run full test suite; confirm zero failures

## Exit criteria
- All Part 1-3 checklist items ticked.
- Full test suite passes with zero failures.
- COMPONENT.md signatures/types reconciled with the implemented code (done in /finish-comp).
- Component status set to DONE in PROGRESS.md (done in /finish-comp).
