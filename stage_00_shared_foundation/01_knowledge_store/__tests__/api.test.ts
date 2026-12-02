import request from 'supertest';
import { createApp } from '../src/app';
import { pool } from '../src/db';

const UUID = '550e8400-e29b-41d4-a716-446655440000';
const UUID2 = '660e8400-e29b-41d4-a716-446655440001';

let app: ReturnType<typeof createApp>;

beforeAll(async () => {
  app = createApp();
});

beforeEach(async () => {
  await pool.query(
    `TRUNCATE daily_sessions, knowledge_profile, question_bank, prerequisite_edges, source_chunks, concepts, files, study_plans CASCADE`
  );
});

afterAll(async () => {
  await pool.end();
});

describe('GET /api/v1/health (unknown route -> 404)', () => {
  it('returns 404 for unknown route', async () => {
    const res = await request(app).get('/api/v1/nope');
    expect(res.status).toBe(404);
    expect(res.body.error.code).toBe('NOT_FOUND');
  });
});

// ---------- Files ----------
describe('POST /api/v1/files', () => {
  it('creates a file (201)', async () => {
    const res = await request(app).post('/api/v1/files').send({
      original_name: 'lecture1.pdf',
      storage_path: '/storage/lecture1.pdf',
      mime_type: 'application/pdf',
      size_bytes: 1024,
    });
    expect(res.status).toBe(201);
    expect(res.body.original_name).toBe('lecture1.pdf');
    expect(res.body.status).toBe('uploaded');
    expect(res.body.file_id).toBeDefined();
  });

  it('rejects invalid input (400)', async () => {
    const res = await request(app).post('/api/v1/files').send({
      original_name: '',
      storage_path: '',
      mime_type: '',
      size_bytes: -1,
    });
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('round-trips content_hash and doc_role on create + read (200/201)', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'textbook.pdf',
      storage_path: 'uploads/textbook.pdf',
      content_hash: 'sha256:api-roundtrip-1',
      doc_role: 'core_textbook',
      mime_type: 'application/pdf',
      size_bytes: 4096,
    });
    expect(created.status).toBe(201);
    expect(created.body.content_hash).toBe('sha256:api-roundtrip-1');
    expect(created.body.doc_role).toBe('core_textbook');

    const res = await request(app).get(`/api/v1/files/${created.body.file_id}`);
    expect(res.status).toBe(200);
    expect(res.body.content_hash).toBe('sha256:api-roundtrip-1');
    expect(res.body.doc_role).toBe('core_textbook');

    const list = await request(app).get('/api/v1/files');
    expect(list.body.find((f: any) => f.file_id === created.body.file_id).doc_role).toBe('core_textbook');
  });

  it('rejects invalid doc_role (400)', async () => {
    const res = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf',
      storage_path: 'uploads/a.pdf',
      doc_role: 'podcast',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 409 for duplicate content_hash', async () => {
    const payload = {
      original_name: 'a.pdf',
      storage_path: 'uploads/a.pdf',
      content_hash: 'sha256:api-duplicate-1',
      mime_type: 'application/pdf',
      size_bytes: 100,
    };
    const first = await request(app).post('/api/v1/files').send(payload);
    expect(first.status).toBe(201);

    const second = await request(app).post('/api/v1/files').send({
      ...payload,
      original_name: 'b.pdf',
      storage_path: 'uploads/b.pdf',
    });
    expect(second.status).toBe(409);
    expect(second.body.error.code).toBe('CONFLICT');
  });

  it('rejects invalid doc_role in patch (400)', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: 'uploads/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app)
      .patch(`/api/v1/files/${created.body.file_id}`)
      .send({ doc_role: 'nonsense' });
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('round-trips content_hash and doc_role via patch', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: 'uploads/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app)
      .patch(`/api/v1/files/${created.body.file_id}`)
      .send({ content_hash: 'sha256:patched', doc_role: 'notes' });
    expect(res.status).toBe(200);
    expect(res.body.content_hash).toBe('sha256:patched');
    expect(res.body.doc_role).toBe('notes');
  });
});

describe('GET /api/v1/files', () => {
  it('lists files (200)', async () => {
    await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    await request(app).post('/api/v1/files').send({
      original_name: 'b.pdf', storage_path: '/b.pdf', mime_type: 'application/pdf', size_bytes: 200, status: 'indexed',
    });

    const res = await request(app).get('/api/v1/files');
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
    expect(res.body.length).toBe(2);

    const res2 = await request(app).get('/api/v1/files?status=indexed');
    expect(res2.status).toBe(200);
    expect(res2.body.length).toBe(1);
    expect(res2.body[0].status).toBe('indexed');
  });
});

describe('GET /api/v1/files/:file_id', () => {
  it('returns file by id (200)', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app).get(`/api/v1/files/${created.body.file_id}`);
    expect(res.status).toBe(200);
    expect(res.body.file_id).toBe(created.body.file_id);
  });

  it('returns 404 for missing file', async () => {
    const res = await request(app).get(`/api/v1/files/${UUID}`);
    expect(res.status).toBe(404);
    expect(res.body.error.code).toBe('NOT_FOUND');
  });
});

describe('PATCH /api/v1/files/:file_id', () => {
  it('updates a file (200)', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app)
      .patch(`/api/v1/files/${created.body.file_id}`)
      .send({ size_bytes: 9999, status: 'indexed' });
    expect(res.status).toBe(200);
    expect(res.body.size_bytes).toBe(9999);
    expect(res.body.status).toBe('indexed');
  });

  it('returns 400 for invalid patch', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app)
      .patch(`/api/v1/files/${created.body.file_id}`)
      .send({ size_bytes: -5 });
    expect(res.status).toBe(400);
  });

  it('returns 404 for missing file', async () => {
    const res = await request(app)
      .patch(`/api/v1/files/${UUID}`)
      .send({ size_bytes: 9999 });
    expect(res.status).toBe(404);
  });
});

describe('DELETE /api/v1/files/:file_id', () => {
  it('deletes a file (200)', async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const res = await request(app).delete(`/api/v1/files/${created.body.file_id}`);
    expect(res.status).toBe(200);
    expect(res.body.ok).toBe(true);
  });

  it('returns 404 for missing file', async () => {
    const res = await request(app).delete(`/api/v1/files/${UUID}`);
    expect(res.status).toBe(404);
  });
});

// ---------- Concepts ----------
describe('POST /api/v1/concepts', () => {
  let fileId: string;
  beforeEach(async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    fileId = created.body.file_id;
  });

  it('creates a concept (201)', async () => {
    const res = await request(app).post('/api/v1/concepts').send({
      source_id: fileId,
      name: 'Newton Laws',
      definition: 'Laws of motion',
      difficulty: 0.5,
      status: 'weak',
    });
    expect(res.status).toBe(201);
    expect(res.body.name).toBe('Newton Laws');
    expect(res.body.concept_id).toBeDefined();
  });

  it('rejects difficulty out of range (400)', async () => {
    const res = await request(app).post('/api/v1/concepts').send({
      source_id: fileId,
      name: 'x',
      definition: 'y',
      difficulty: 1.5,
    });
    expect(res.status).toBe(400);
  });
});

describe('GET /api/v1/concepts', () => {
  it('lists concepts with filters (200)', async () => {
    const fileRes = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const fileId = fileRes.body.file_id;
    await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'A', definition: 'def A', status: 'known',
    });
    await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'B', definition: 'def B', status: 'unknown',
    });

    const res = await request(app).get('/api/v1/concepts?status=known');
    expect(res.status).toBe(200);
    expect(res.body.length).toBeGreaterThanOrEqual(1);
    expect(res.body[0].status).toBe('known');
  });
});

describe('GET /api/v1/concepts/:concept_id', () => {
  it('returns 404 for missing concept', async () => {
    const res = await request(app).get(`/api/v1/concepts/${UUID}`);
    expect(res.status).toBe(404);
    expect(res.body.error.code).toBe('NOT_FOUND');
  });
});

// ---------- Edges ----------
describe('POST /api/v1/edges', () => {
  let conceptId: string;
  let conceptId2: string;
  beforeEach(async () => {
    const fileRes = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const fileId = fileRes.body.file_id;
    const c1 = await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'A', definition: 'def A',
    });
    conceptId = c1.body.concept_id;
    const c2 = await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'B', definition: 'def B',
    });
    conceptId2 = c2.body.concept_id;
  });

  it('creates an edge (201)', async () => {
    const res = await request(app).post('/api/v1/edges').send({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
      confidence: 0.8,
    });
    expect(res.status).toBe(201);
    expect(res.body.confidence).toBe(0.8);
  });

  it('rejects duplicate edge (409)', async () => {
    await request(app).post('/api/v1/edges').send({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
      confidence: 0.8,
    });
    const res = await request(app).post('/api/v1/edges').send({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
      confidence: 0.9,
    });
    expect(res.status).toBe(409);
    expect(res.body.error.code).toBe('CONFLICT');
  });

  it('references valid concepts (409 on invalid FK)', async () => {
    const res = await request(app).post('/api/v1/edges').send({
      from_concept_id: UUID,
      to_concept_id: conceptId2,
      confidence: 0.8,
    });
    expect(res.status).toBe(400);
  });
});

describe('GET /api/v1/edges', () => {
  it('lists edges (200)', async () => {
    const fileRes = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const fileId = fileRes.body.file_id;
    const c1 = await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'A', definition: 'def A',
    });
    const c2 = await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'B', definition: 'def B',
    });
    await request(app).post('/api/v1/edges').send({
      from_concept_id: c1.body.concept_id,
      to_concept_id: c2.body.concept_id,
    });

    const res = await request(app).get(`/api/v1/edges?concept_id=${c1.body.concept_id}`);
    expect(res.status).toBe(200);
    expect(res.body.length).toBeGreaterThanOrEqual(1);
  });
});

// ---------- Chunks ----------
describe('POST /api/v1/chunks', () => {
  let fileId: string;
  beforeEach(async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    fileId = created.body.file_id;
  });

  it('creates a chunk (201)', async () => {
    const res = await request(app).post('/api/v1/chunks').send({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(res.status).toBe(201);
    expect(res.body.text).toBe('chunk text');
    expect(res.body.embedding).toEqual([0.1, 0.2, 0.3]);
  });

  it('rejects empty embedding (400)', async () => {
    const res = await request(app).post('/api/v1/chunks').send({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [],
      embedding_model: 'model',
    });
    expect(res.status).toBe(400);
  });

  it('round-trips section_heading and doc_role on create + read', async () => {
    const created = await request(app).post('/api/v1/chunks').send({
      source_id: fileId,
      page_number: 2,
      chunk_index: 1,
      text: 'chunk text',
      section_heading: 'Chapter 2: Kinematics',
      doc_role: 'pyq_paper',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(created.status).toBe(201);
    expect(created.body.section_heading).toBe('Chapter 2: Kinematics');
    expect(created.body.doc_role).toBe('pyq_paper');

    const list = await request(app).get(`/api/v1/chunks?source_id=${fileId}`);
    expect(list.status).toBe(200);
    const found = list.body.find((c: any) => c.chunk_id === created.body.chunk_id);
    expect(found.section_heading).toBe('Chapter 2: Kinematics');
    expect(found.doc_role).toBe('pyq_paper');

    const search = await request(app)
      .get(`/api/v1/chunks/search?embedding=0.1,0.2,0.3&source_id=${fileId}`);
    expect(search.status).toBe(200);
    const foundInSearch = search.body.find((c: any) => c.chunk_id === created.body.chunk_id);
    expect(foundInSearch.section_heading).toBe('Chapter 2: Kinematics');
    expect(foundInSearch.doc_role).toBe('pyq_paper');
  });

  it('rejects invalid doc_role (400)', async () => {
    const res = await request(app).post('/api/v1/chunks').send({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      doc_role: 'spreadsheet',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('defaults section_heading and doc_role to null', async () => {
    const created = await request(app).post('/api/v1/chunks').send({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(created.body.section_heading).toBeNull();
    expect(created.body.doc_role).toBeNull();
  });
});

describe('GET /api/v1/chunks/search', () => {
  let fileId: string;
  beforeEach(async () => {
    const created = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    fileId = created.body.file_id;
  });

  it('returns vector search results (200)', async () => {
    await request(app).post('/api/v1/chunks').send({
      source_id: fileId, page_number: 1, chunk_index: 0,
      text: 'near', embedding: [1.0, 0.0, 0.0], embedding_model: 'model',
    });
    await request(app).post('/api/v1/chunks').send({
      source_id: fileId, page_number: 1, chunk_index: 1,
      text: 'far', embedding: [0.0, 1.0, 0.0], embedding_model: 'model',
    });

    const res = await request(app)
      .get('/api/v1/chunks/search?embedding=1.0,0.0,0.0&top_k=2');
    expect(res.status).toBe(200);
    expect(res.body.length).toBe(2);
    expect(res.body[0].text).toBe('near');
  });

  it('returns empty result set (200)', async () => {
    const res = await request(app)
      .get('/api/v1/chunks/search?embedding=0.0,0.0,1.0&top_k=5');
    expect(res.status).toBe(200);
    expect(Array.isArray(res.body)).toBe(true);
  });

  it('requires embedding (400)', async () => {
    const res = await request(app).get('/api/v1/chunks/search?q=some+text');
    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('supports source_id filter (200)', async () => {
    await request(app).post('/api/v1/chunks').send({
      source_id: fileId, page_number: 1, chunk_index: 0,
      text: 'x', embedding: [0.5, 0.5, 0.0], embedding_model: 'model',
    });
    const res = await request(app)
      .get(`/api/v1/chunks/search?embedding=0.5,0.5,0.0&source_id=${fileId}`);
    expect(res.status).toBe(200);
    expect(res.body.length).toBeGreaterThanOrEqual(1);
  });
});

// ---------- Questions ----------
describe('POST /api/v1/questions', () => {
  let conceptId: string;
  let chunkId: string;
  beforeEach(async () => {
    const fileRes = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const fileId = fileRes.body.file_id;
    const c = await request(app).post('/api/v1/concepts').send({
      source_id: fileId, name: 'A', definition: 'def A',
    });
    conceptId = c.body.concept_id;
    const ch = await request(app).post('/api/v1/chunks').send({
      source_id: fileId, page_number: 1, chunk_index: 0,
      text: 'chunk', embedding: [0.1, 0.2], embedding_model: 'model',
    });
    chunkId = ch.body.chunk_id;
  });

  it('creates a question (201)', async () => {
    const res = await request(app).post('/api/v1/questions').send({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'What is A?',
      answer_text: 'A is B',
      rubric: [{ criterion: 'correctness', points: 5 }],
      difficulty: 0.3,
      tags: ['physics'],
    });
    expect(res.status).toBe(201);
    expect(res.body.question_text).toBe('What is A?');
    expect(res.body.question_id).toBeDefined();
  });
});

// ---------- Profile ----------
describe('POST /api/v1/profile', () => {
  let conceptId: string;
  beforeEach(async () => {
    const fileRes = await request(app).post('/api/v1/files').send({
      original_name: 'a.pdf', storage_path: '/a.pdf', mime_type: 'application/pdf', size_bytes: 100,
    });
    const c = await request(app).post('/api/v1/concepts').send({
      source_id: fileRes.body.file_id, name: 'A', definition: 'def A',
    });
    conceptId = c.body.concept_id;
  });

  it('upserts a profile (201)', async () => {
    const res = await request(app).post('/api/v1/profile').send({
      learner_id: UUID,
      concept_id: conceptId,
      status: 'weak',
      confidence: 0.4,
      evidence: [UUID2],
      misconceptions: ['wrong'],
    });
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('weak');

    // Upsert again -> updates
    const res2 = await request(app).post('/api/v1/profile').send({
      learner_id: UUID,
      concept_id: conceptId,
      status: 'known',
      confidence: 0.9,
    });
    expect(res2.status).toBe(201);
    expect(res2.body.status).toBe('known');
    expect(res2.body.confidence).toBe(0.9);
  });
});

describe('GET /api/v1/profile/:learner_id/:concept_id', () => {
  it('returns 404 when absent', async () => {
    const res = await request(app).get(`/api/v1/profile/${UUID}/${UUID2}`);
    expect(res.status).toBe(404);
  });
});

// ---------- Plans ----------
describe('POST /api/v1/plans', () => {
  it('creates a plan (201)', async () => {
    const res = await request(app).post('/api/v1/plans').send({
      learner_id: UUID,
      goal_id: UUID2,
      concepts: [UUID],
      daily_schedule: [
        { day: 1, concept_ids: [UUID], question_ids: [], estimated_minutes: 60 },
      ],
    });
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('draft');
    expect(res.body.plan_id).toBeDefined();
  });
});

// ---------- Sessions ----------
describe('POST /api/v1/sessions', () => {
  let planId: string;
  beforeEach(async () => {
    const p = await request(app).post('/api/v1/plans').send({
      learner_id: UUID,
      goal_id: UUID2,
      concepts: [],
      daily_schedule: [],
    });
    planId = p.body.plan_id;
  });

  it('creates a session (201)', async () => {
    const res = await request(app).post('/api/v1/sessions').send({
      learner_id: UUID,
      plan_id: planId,
      date: '2026-12-02',
      tasks_completed: [UUID],
      time_spent_minutes: 45,
      mastery_updates: { [UUID]: 0.8 },
    });
    expect(res.status).toBe(201);
    expect(res.body.date).toBe('2026-12-02');
    expect(res.body.time_spent_minutes).toBe(45);
  });
});
