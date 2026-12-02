-- Migration 002: provenance fields for files and source_chunks
-- Version: v2
-- Safe to run multiple times: every statement is idempotent.

-- files: content hash for deduplication + document role classification
ALTER TABLE files ADD COLUMN IF NOT EXISTS content_hash TEXT;
ALTER TABLE files ADD COLUMN IF NOT EXISTS doc_role TEXT
  CHECK (doc_role IN ('core_textbook', 'lecture_slides', 'notes', 'pyq_paper'));

-- Unique only when a hash is present; multiple NULLs remain allowed.
CREATE UNIQUE INDEX IF NOT EXISTS idx_files_content_hash
  ON files(content_hash) WHERE content_hash IS NOT NULL;

-- source_chunks: section-level provenance + document role
ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS section_heading TEXT;
ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS doc_role TEXT
  CHECK (doc_role IN ('core_textbook', 'lecture_slides', 'notes', 'pyq_paper'));
