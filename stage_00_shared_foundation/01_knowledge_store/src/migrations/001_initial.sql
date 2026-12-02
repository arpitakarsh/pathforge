-- Initial schema for stage_00_shared_foundation/01_knowledge_store
-- Version: v1
-- Extensions required: pgvector (for embeddings), pgcrypto (for gen_random_uuid)

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- File metadata for uploaded study resources
CREATE TABLE IF NOT EXISTS files (
  file_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  original_name TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  size_bytes BIGINT NOT NULL,
  uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  status TEXT NOT NULL DEFAULT 'uploaded',
  CHECK (status IN ('uploaded', 'parsing', 'indexed', 'failed'))
);

-- Validated source chunks with page-level provenance and vector embedding
CREATE TABLE IF NOT EXISTS source_chunks (
  chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
  page_number INTEGER NOT NULL,
  chunk_index INTEGER NOT NULL,
  text TEXT NOT NULL,
  embedding vector,
  embedding_model TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Concept nodes (atomic concepts with definitions)
CREATE TABLE IF NOT EXISTS concepts (
  concept_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id UUID NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  definition TEXT NOT NULL,
  difficulty DOUBLE PRECISION NOT NULL CHECK (difficulty >= 0 AND difficulty <= 1),
  status TEXT NOT NULL CHECK (status IN ('known', 'weak', 'unknown')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Prerequisite edges between concepts (DAG)
CREATE TABLE IF NOT EXISTS prerequisite_edges (
  edge_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  from_concept_id UUID NOT NULL REFERENCES concepts(concept_id) ON DELETE CASCADE,
  to_concept_id UUID NOT NULL REFERENCES concepts(concept_id) ON DELETE CASCADE,
  confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (from_concept_id, to_concept_id)
);

-- Question bank items with rubric and tagging
CREATE TABLE IF NOT EXISTS question_bank (
  question_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  concept_id UUID NOT NULL REFERENCES concepts(concept_id) ON DELETE CASCADE,
  source_chunk_id UUID NOT NULL REFERENCES source_chunks(chunk_id) ON DELETE CASCADE,
  question_text TEXT NOT NULL,
  answer_text TEXT NOT NULL,
  rubric JSONB NOT NULL DEFAULT '[]'::jsonb,
  difficulty DOUBLE PRECISION NOT NULL CHECK (difficulty >= 0 AND difficulty <= 1),
  tags TEXT[] NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Learner knowledge profile (Known / Weak / Unknown + confidence + evidence + misconceptions)
CREATE TABLE IF NOT EXISTS knowledge_profile (
  learner_id UUID NOT NULL,
  concept_id UUID NOT NULL REFERENCES concepts(concept_id) ON DELETE CASCADE,
  status TEXT NOT NULL CHECK (status IN ('known', 'weak', 'unknown')),
  confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
  evidence UUID[] NOT NULL DEFAULT '{}',
  misconceptions TEXT[] NOT NULL DEFAULT '{}',
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (learner_id, concept_id)
);

-- Study plans (draft / locked / archived)
CREATE TABLE IF NOT EXISTS study_plans (
  plan_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  learner_id UUID NOT NULL,
  goal_id UUID NOT NULL,
  concepts UUID[] NOT NULL DEFAULT '{}',
  daily_schedule JSONB NOT NULL DEFAULT '[]'::jsonb,
  status TEXT NOT NULL CHECK (status IN ('draft', 'locked', 'archived')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Daily session logs
CREATE TABLE IF NOT EXISTS daily_sessions (
  session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  learner_id UUID NOT NULL,
  plan_id UUID NOT NULL REFERENCES study_plans(plan_id) ON DELETE CASCADE,
  date DATE NOT NULL,
  tasks_completed UUID[] NOT NULL DEFAULT '{}',
  time_spent_minutes INTEGER NOT NULL DEFAULT 0,
  mastery_updates JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_source_chunks_source_id ON source_chunks(source_id);
CREATE INDEX IF NOT EXISTS idx_source_chunks_page ON source_chunks(source_id, page_number);
CREATE INDEX IF NOT EXISTS idx_concepts_source_id ON concepts(source_id);
CREATE INDEX IF NOT EXISTS idx_concepts_status ON concepts(status);
CREATE INDEX IF NOT EXISTS idx_edges_from ON prerequisite_edges(from_concept_id);
CREATE INDEX IF NOT EXISTS idx_edges_to ON prerequisite_edges(to_concept_id);
CREATE INDEX IF NOT EXISTS idx_questions_concept ON question_bank(concept_id);
CREATE INDEX IF NOT EXISTS idx_profile_learner ON knowledge_profile(learner_id);
CREATE INDEX IF NOT EXISTS idx_plans_learner ON study_plans(learner_id);
CREATE INDEX IF NOT EXISTS idx_sessions_learner ON daily_sessions(learner_id);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON daily_sessions(learner_id, date);
