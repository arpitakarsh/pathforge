import {
  FileMetadataCreateSchema,
  FileMetadataSchema,
  SourceChunkCreateSchema,
  SourceChunkSchema,
  ConceptNodeCreateSchema,
  ConceptNodeSchema,
  PrerequisiteEdgeCreateSchema,
  PrerequisiteEdgeSchema,
  QuestionBankItemCreateSchema,
  QuestionBankItemSchema,
  KnowledgeProfileUpsertSchema,
  KnowledgeProfileSchema,
  StudyPlanCreateSchema,
  StudyPlanSchema,
  DailySessionLogCreateSchema,
  DailySessionLogSchema,
} from '../src/schemas';

const validUUID = '550e8400-e29b-41d4-a716-446655440000';
const invalidUUID = 'not-a-uuid';

describe('Zod validation schemas', () => {
  // ---------- FileMetadata ----------
  it('FileMetadataCreateSchema accepts valid input', () => {
    const result = FileMetadataCreateSchema.safeParse({
      original_name: 'lecture1.pdf',
      storage_path: '/storage/lecture1.pdf',
      mime_type: 'application/pdf',
      size_bytes: 1024,
    });
    expect(result.success).toBe(true);
  });

  it('FileMetadataCreateSchema rejects missing required fields', () => {
    const result = FileMetadataCreateSchema.safeParse({
      original_name: 'lecture1.pdf',
    });
    expect(result.success).toBe(false);
  });

  it('FileMetadataCreateSchema rejects invalid size_bytes', () => {
    const result = FileMetadataCreateSchema.safeParse({
      original_name: 'lecture1.pdf',
      storage_path: '/storage/lecture1.pdf',
      mime_type: 'application/pdf',
      size_bytes: -1,
    });
    expect(result.success).toBe(false);
  });

  it('FileMetadataCreateSchema accepts content_hash and doc_role', () => {
    const result = FileMetadataCreateSchema.safeParse({
      original_name: 'lecture1.pdf',
      storage_path: 'uploads/lecture1.pdf',
      content_hash: 'sha256:abc123',
      doc_role: 'core_textbook',
      mime_type: 'application/pdf',
      size_bytes: 1024,
    });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.content_hash).toBe('sha256:abc123');
      expect(result.data.doc_role).toBe('core_textbook');
    }
  });

  it('FileMetadataCreateSchema rejects invalid doc_role', () => {
    const result = FileMetadataCreateSchema.safeParse({
      original_name: 'lecture1.pdf',
      storage_path: 'uploads/lecture1.pdf',
      doc_role: 'handwritten_scrawl',
      mime_type: 'application/pdf',
      size_bytes: 1024,
    });
    expect(result.success).toBe(false);
  });

  it('FileMetadataSchema accepts full record', () => {
    const result = FileMetadataSchema.safeParse({
      file_id: validUUID,
      original_name: 'lecture1.pdf',
      storage_path: '/storage/lecture1.pdf',
      content_hash: null,
      doc_role: null,
      mime_type: 'application/pdf',
      size_bytes: 1024,
      uploaded_at: '2026-12-02T10:00:00.000Z',
      status: 'uploaded',
    });
    expect(result.success).toBe(true);
  });

  // ---------- SourceChunk ----------
  it('SourceChunkCreateSchema accepts valid input', () => {
    const result = SourceChunkCreateSchema.safeParse({
      source_id: validUUID,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'text-embedding-3-small',
    });
    expect(result.success).toBe(true);
  });

  it('SourceChunkCreateSchema rejects empty embedding', () => {
    const result = SourceChunkCreateSchema.safeParse({
      source_id: validUUID,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [],
      embedding_model: 'model',
    });
    expect(result.success).toBe(false);
  });

  it('SourceChunkCreateSchema accepts section_heading and doc_role', () => {
    const result = SourceChunkCreateSchema.safeParse({
      source_id: validUUID,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      section_heading: "Newton's Laws",
      doc_role: 'lecture_slides',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.section_heading).toBe("Newton's Laws");
      expect(result.data.doc_role).toBe('lecture_slides');
    }
  });

  it('SourceChunkCreateSchema rejects invalid doc_role', () => {
    const result = SourceChunkCreateSchema.safeParse({
      source_id: validUUID,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      doc_role: 'podcast',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(result.success).toBe(false);
  });

  it('SourceChunkSchema accepts full record', () => {
    const result = SourceChunkSchema.safeParse({
      chunk_id: validUUID,
      source_id: validUUID,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      section_heading: null,
      doc_role: 'notes',
      embedding: [0.1, 0.2],
      embedding_model: 'model',
      created_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- ConceptNode ----------
  it('ConceptNodeCreateSchema accepts valid input', () => {
    const result = ConceptNodeCreateSchema.safeParse({
      source_id: validUUID,
      name: 'Newton Laws',
      definition: 'Laws of motion',
      difficulty: 0.5,
      status: 'weak',
    });
    expect(result.success).toBe(true);
  });

  it('ConceptNodeCreateSchema rejects difficulty out of range', () => {
    const result = ConceptNodeCreateSchema.safeParse({
      source_id: validUUID,
      name: 'x',
      definition: 'y',
      difficulty: 1.5,
    });
    expect(result.success).toBe(false);
  });

  it('ConceptNodeSchema accepts full record', () => {
    const result = ConceptNodeSchema.safeParse({
      concept_id: validUUID,
      source_id: validUUID,
      name: 'Newton Laws',
      definition: 'Laws of motion',
      difficulty: 0.5,
      status: 'known',
      created_at: '2026-12-02T10:00:00.000Z',
      updated_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- PrerequisiteEdge ----------
  it('PrerequisiteEdgeCreateSchema accepts valid input', () => {
    const result = PrerequisiteEdgeCreateSchema.safeParse({
      from_concept_id: validUUID,
      to_concept_id: '660e8400-e29b-41d4-a716-446655440001',
      confidence: 0.9,
    });
    expect(result.success).toBe(true);
  });

  it('PrerequisiteEdgeCreateSchema rejects invalid UUID', () => {
    const result = PrerequisiteEdgeCreateSchema.safeParse({
      from_concept_id: invalidUUID,
      to_concept_id: validUUID,
    });
    expect(result.success).toBe(false);
  });

  it('PrerequisiteEdgeSchema accepts full record', () => {
    const result = PrerequisiteEdgeSchema.safeParse({
      edge_id: validUUID,
      from_concept_id: validUUID,
      to_concept_id: '660e8400-e29b-41d4-a716-446655440001',
      confidence: 0.9,
      created_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- QuestionBankItem ----------
  it('QuestionBankItemCreateSchema accepts valid input', () => {
    const result = QuestionBankItemCreateSchema.safeParse({
      concept_id: validUUID,
      source_chunk_id: validUUID,
      question_text: 'What is X?',
      answer_text: 'X is Y',
      rubric: [{ criterion: 'correctness', points: 5 }],
      difficulty: 0.3,
      tags: ['physics'],
    });
    expect(result.success).toBe(true);
  });

  it('QuestionBankItemSchema accepts full record', () => {
    const result = QuestionBankItemSchema.safeParse({
      question_id: validUUID,
      concept_id: validUUID,
      source_chunk_id: validUUID,
      question_text: 'What is X?',
      answer_text: 'X is Y',
      rubric: [{ criterion: 'correctness', points: 5 }],
      difficulty: 0.3,
      tags: ['physics'],
      created_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- KnowledgeProfile ----------
  it('KnowledgeProfileUpsertSchema accepts valid input', () => {
    const result = KnowledgeProfileUpsertSchema.safeParse({
      learner_id: validUUID,
      concept_id: validUUID,
      status: 'weak',
      confidence: 0.4,
      evidence: [validUUID],
      misconceptions: ['wrong formula'],
    });
    expect(result.success).toBe(true);
  });

  it('KnowledgeProfileSchema accepts full record', () => {
    const result = KnowledgeProfileSchema.safeParse({
      learner_id: validUUID,
      concept_id: validUUID,
      status: 'known',
      confidence: 0.9,
      evidence: [validUUID],
      misconceptions: [],
      updated_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- StudyPlan ----------
  it('StudyPlanCreateSchema accepts valid input', () => {
    const result = StudyPlanCreateSchema.safeParse({
      learner_id: validUUID,
      goal_id: validUUID,
      concepts: [validUUID],
      daily_schedule: [
        {
          day: 1,
          concept_ids: [validUUID],
          question_ids: [],
          estimated_minutes: 60,
        },
      ],
    });
    expect(result.success).toBe(true);
  });

  it('StudyPlanSchema accepts full record', () => {
    const result = StudyPlanSchema.safeParse({
      plan_id: validUUID,
      learner_id: validUUID,
      goal_id: validUUID,
      concepts: [validUUID],
      daily_schedule: [
        {
          day: 1,
          concept_ids: [validUUID],
          question_ids: [],
          estimated_minutes: 60,
        },
      ],
      status: 'draft',
      created_at: '2026-12-02T10:00:00.000Z',
      updated_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });

  // ---------- DailySessionLog ----------
  it('DailySessionLogCreateSchema accepts valid input', () => {
    const result = DailySessionLogCreateSchema.safeParse({
      learner_id: validUUID,
      plan_id: validUUID,
      date: '2026-12-02',
      tasks_completed: [validUUID],
      time_spent_minutes: 45,
      mastery_updates: { [validUUID]: 0.8 },
    });
    expect(result.success).toBe(true);
  });

  it('DailySessionLogCreateSchema rejects invalid date format', () => {
    const result = DailySessionLogCreateSchema.safeParse({
      learner_id: validUUID,
      plan_id: validUUID,
      date: '12-02-2026',
    });
    expect(result.success).toBe(false);
  });

  it('DailySessionLogSchema accepts full record', () => {
    const result = DailySessionLogSchema.safeParse({
      session_id: validUUID,
      learner_id: validUUID,
      plan_id: validUUID,
      date: '2026-12-02',
      tasks_completed: [validUUID],
      time_spent_minutes: 45,
      mastery_updates: { [validUUID]: 0.8 },
      created_at: '2026-12-02T10:00:00.000Z',
    });
    expect(result.success).toBe(true);
  });
});
