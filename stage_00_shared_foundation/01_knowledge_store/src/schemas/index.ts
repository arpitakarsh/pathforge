import { z } from 'zod';
import {
  FileMetadata,
  SourceChunk,
  ConceptNode,
  PrerequisiteEdge,
  RubricItem,
  QuestionBankItem,
  KnowledgeProfile,
  DayPlan,
  StudyPlan,
  DailySessionLog,
} from '../types';

// ---------- Shared primitives ----------

export const UUID = z.string().uuid('Invalid UUID');
export const ISOString = z.string().datetime({ offset: true }).or(z.string());
export const Confidence = z.number().min(0).max(1).finite('Confidence must be between 0 and 1');
export const Difficulty = z.number().min(0).max(1).finite('Difficulty must be between 0 and 1');

export const FileStatusSchema = z.enum(['uploaded', 'parsing', 'indexed', 'failed']);
export const ConceptStatusSchema = z.enum(['known', 'weak', 'unknown']);
export const PlanStatusSchema = z.enum(['draft', 'locked', 'archived']);
export const DocRoleSchema = z.enum([
  'core_textbook',
  'lecture_slides',
  'notes',
  'pyq_paper',
]);

export const RubricItemSchema = z.object({
  criterion: z.string().min(1),
  points: z.number().int().nonnegative(),
});

// ---------- FileMetadata ----------

export const FileMetadataCreateSchema = z.object({
  original_name: z.string().min(1),
  storage_path: z.string().min(1),
  content_hash: z.string().min(1).nullable().optional(),
  doc_role: DocRoleSchema.nullable().optional(),
  mime_type: z.string().min(1),
  size_bytes: z.number().int().nonnegative(),
  status: FileStatusSchema.default('uploaded'),
});

export const FileMetadataPartialSchema = FileMetadataCreateSchema.partial();

export const FileMetadataSchema: z.ZodSchema<FileMetadata> = z.object({
  file_id: UUID,
  original_name: z.string(),
  storage_path: z.string(),
  content_hash: z.string().nullable(),
  doc_role: DocRoleSchema.nullable(),
  mime_type: z.string(),
  size_bytes: z.number(),
  uploaded_at: ISOString,
  status: FileStatusSchema,
});

// ---------- SourceChunk ----------

export const SourceChunkCreateSchema = z.object({
  source_id: UUID,
  page_number: z.number().int().positive(),
  chunk_index: z.number().int().nonnegative(),
  text: z.string().min(1),
  section_heading: z.string().min(1).nullable().optional(),
  doc_role: DocRoleSchema.nullable().optional(),
  embedding: z.array(z.number()).nonempty(),
  embedding_model: z.string().min(1),
});

export const SourceChunkPartialSchema = SourceChunkCreateSchema.partial();

export const SourceChunkSchema: z.ZodSchema<SourceChunk> = z.object({
  chunk_id: UUID,
  source_id: UUID,
  page_number: z.number(),
  chunk_index: z.number(),
  text: z.string(),
  section_heading: z.string().nullable(),
  doc_role: DocRoleSchema.nullable(),
  embedding: z.array(z.number()),
  embedding_model: z.string(),
  created_at: ISOString,
});

// ---------- ConceptNode ----------

export const ConceptNodeCreateSchema = z.object({
  source_id: UUID,
  name: z.string().min(1),
  definition: z.string().min(1),
  difficulty: Difficulty.default(0.5),
  status: ConceptStatusSchema.default('unknown'),
});

export const ConceptNodePartialSchema = ConceptNodeCreateSchema.partial();

export const ConceptNodeSchema: z.ZodSchema<ConceptNode> = z.object({
  concept_id: UUID,
  source_id: UUID,
  name: z.string(),
  definition: z.string(),
  difficulty: z.number(),
  status: ConceptStatusSchema,
  created_at: ISOString,
  updated_at: ISOString,
});

// ---------- PrerequisiteEdge ----------

export const PrerequisiteEdgeCreateSchema = z.object({
  from_concept_id: UUID,
  to_concept_id: UUID,
  confidence: Confidence.default(1.0),
});

export const PrerequisiteEdgePartialSchema = PrerequisiteEdgeCreateSchema.partial();

export const PrerequisiteEdgeSchema: z.ZodSchema<PrerequisiteEdge> = z.object({
  edge_id: UUID,
  from_concept_id: UUID,
  to_concept_id: UUID,
  confidence: z.number(),
  created_at: ISOString,
});

// ---------- QuestionBankItem ----------

export const QuestionBankItemCreateSchema = z.object({
  concept_id: UUID,
  source_chunk_id: UUID,
  question_text: z.string().min(1),
  answer_text: z.string().min(1),
  rubric: z.array(RubricItemSchema).default([]),
  difficulty: Difficulty.default(0.5),
  tags: z.array(z.string()).default([]),
});

export const QuestionBankItemPartialSchema = QuestionBankItemCreateSchema.partial();

export const QuestionBankItemSchema: z.ZodSchema<QuestionBankItem> = z.object({
  question_id: UUID,
  concept_id: UUID,
  source_chunk_id: UUID,
  question_text: z.string(),
  answer_text: z.string(),
  rubric: z.array(RubricItemSchema),
  difficulty: z.number(),
  tags: z.array(z.string()),
  created_at: ISOString,
});

// ---------- KnowledgeProfile ----------

export const KnowledgeProfileUpsertSchema = z.object({
  learner_id: UUID,
  concept_id: UUID,
  status: ConceptStatusSchema.default('unknown'),
  confidence: Confidence.default(0.0),
  evidence: z.array(UUID).default([]),
  misconceptions: z.array(z.string()).default([]),
});

export const KnowledgeProfilePartialSchema = KnowledgeProfileUpsertSchema.partial();

export const KnowledgeProfileSchema: z.ZodSchema<KnowledgeProfile> = z.object({
  learner_id: UUID,
  concept_id: UUID,
  status: ConceptStatusSchema,
  confidence: z.number(),
  evidence: z.array(UUID),
  misconceptions: z.array(z.string()),
  updated_at: ISOString,
});

// ---------- DayPlan ----------

export const DayPlanSchema: z.ZodSchema<DayPlan> = z.object({
  day: z.number().int().positive(),
  concept_ids: z.array(UUID),
  question_ids: z.array(UUID),
  estimated_minutes: z.number().int().nonnegative(),
});

// ---------- StudyPlan ----------

export const StudyPlanCreateSchema = z.object({
  learner_id: UUID,
  goal_id: UUID,
  concepts: z.array(UUID),
  daily_schedule: z.array(DayPlanSchema),
  status: PlanStatusSchema.default('draft'),
});

export const StudyPlanPartialSchema = StudyPlanCreateSchema.partial();

export const StudyPlanSchema: z.ZodSchema<StudyPlan> = z.object({
  plan_id: UUID,
  learner_id: UUID,
  goal_id: UUID,
  concepts: z.array(UUID),
  daily_schedule: z.array(DayPlanSchema),
  status: PlanStatusSchema,
  created_at: ISOString,
  updated_at: ISOString,
});

// ---------- DailySessionLog ----------

export const DailySessionLogCreateSchema = z.object({
  learner_id: UUID,
  plan_id: UUID,
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Date must be YYYY-MM-DD'),
  tasks_completed: z.array(UUID).default([]),
  time_spent_minutes: z.number().int().nonnegative().default(0),
  mastery_updates: z.record(z.string(), z.number()).default({}),
});

export const DailySessionLogSchema: z.ZodSchema<DailySessionLog> = z.object({
  session_id: UUID,
  learner_id: UUID,
  plan_id: UUID,
  date: z.string(),
  tasks_completed: z.array(UUID),
  time_spent_minutes: z.number(),
  mastery_updates: z.record(z.string(), z.number()),
  created_at: ISOString,
});

// ---------- Export map for validation middleware ----------

export const schemas = {
  files: {
    create: FileMetadataCreateSchema,
    partial: FileMetadataPartialSchema,
    full: FileMetadataSchema,
  },
  chunks: {
    create: SourceChunkCreateSchema,
    partial: SourceChunkPartialSchema,
    full: SourceChunkSchema,
  },
  concepts: {
    create: ConceptNodeCreateSchema,
    partial: ConceptNodePartialSchema,
    full: ConceptNodeSchema,
  },
  edges: {
    create: PrerequisiteEdgeCreateSchema,
    partial: PrerequisiteEdgePartialSchema,
    full: PrerequisiteEdgeSchema,
  },
  questions: {
    create: QuestionBankItemCreateSchema,
    partial: QuestionBankItemPartialSchema,
    full: QuestionBankItemSchema,
  },
  profile: {
    upsert: KnowledgeProfileUpsertSchema,
    partial: KnowledgeProfilePartialSchema,
    full: KnowledgeProfileSchema,
  },
  plans: {
    create: StudyPlanCreateSchema,
    partial: StudyPlanPartialSchema,
    full: StudyPlanSchema,
  },
  sessions: {
    create: DailySessionLogCreateSchema,
    full: DailySessionLogSchema,
  },
} as const;
