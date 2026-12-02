export type FileStatus = 'uploaded' | 'parsing' | 'indexed' | 'failed';
export type ConceptStatus = 'known' | 'weak' | 'unknown';
export type PlanStatus = 'draft' | 'locked' | 'archived';
export type DocRole = 'core_textbook' | 'lecture_slides' | 'notes' | 'pyq_paper';

export interface FileMetadata {
  file_id: string;
  original_name: string;
  // Object key in the S3-compatible object storage (not a local filesystem path).
  // The storage client lives in stage_01_ingestion/03_resource_upload.
  storage_path: string;
  content_hash: string | null;
  doc_role: DocRole | null;
  mime_type: string;
  size_bytes: number;
  uploaded_at: string;
  status: FileStatus;
}

export interface SourceChunk {
  chunk_id: string;
  source_id: string;
  page_number: number;
  chunk_index: number;
  text: string;
  section_heading: string | null;
  doc_role: DocRole | null;
  embedding: number[];
  embedding_model: string;
  created_at: string;
}

export interface ConceptNode {
  concept_id: string;
  source_id: string;
  name: string;
  definition: string;
  difficulty: number;
  status: ConceptStatus;
  created_at: string;
  updated_at: string;
}

export interface PrerequisiteEdge {
  edge_id: string;
  from_concept_id: string;
  to_concept_id: string;
  confidence: number;
  created_at: string;
}

export interface RubricItem {
  criterion: string;
  points: number;
}

export interface QuestionBankItem {
  question_id: string;
  concept_id: string;
  source_chunk_id: string;
  question_text: string;
  answer_text: string;
  rubric: RubricItem[];
  difficulty: number;
  tags: string[];
  created_at: string;
}

export interface KnowledgeProfile {
  learner_id: string;
  concept_id: string;
  status: ConceptStatus;
  confidence: number;
  evidence: string[];
  misconceptions: string[];
  updated_at: string;
}

export interface DayPlan {
  day: number;
  concept_ids: string[];
  question_ids: string[];
  estimated_minutes: number;
}

export interface StudyPlan {
  plan_id: string;
  learner_id: string;
  goal_id: string;
  concepts: string[];
  daily_schedule: DayPlan[];
  status: PlanStatus;
  created_at: string;
  updated_at: string;
}

export interface DailySessionLog {
  session_id: string;
  learner_id: string;
  plan_id: string;
  date: string;
  tasks_completed: string[];
  time_spent_minutes: number;
  mastery_updates: Record<string, number>;
  created_at: string;
}
