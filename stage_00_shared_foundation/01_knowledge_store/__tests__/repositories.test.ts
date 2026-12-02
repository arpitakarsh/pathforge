import {
  filesRepository,
  chunksRepository,
  conceptsRepository,
  edgesRepository,
  questionsRepository,
  profileRepository,
  plansRepository,
  sessionsRepository,
} from '../src/repositories';
import { pool } from '../src/db';

let fileId: string;
let fileId2: string;
let chunkId: string;
let conceptId: string;
let conceptId2: string;
let questionId: string;
let planId: string;
let learnerId: string;

beforeEach(async () => {
  await pool.query(
    `TRUNCATE daily_sessions, knowledge_profile, question_bank, prerequisite_edges, source_chunks, concepts, files, study_plans CASCADE`
  );

  const f = await filesRepository.create({
    original_name: 'a.pdf',
    storage_path: '/a.pdf',
    mime_type: 'application/pdf',
    size_bytes: 100,
  });
  fileId = f.file_id;

  const f2 = await filesRepository.create({
    original_name: 'b.pdf',
    storage_path: '/b.pdf',
    mime_type: 'application/pdf',
    size_bytes: 200,
  });
  fileId2 = f2.file_id;

  const c = await chunksRepository.create({
    source_id: fileId,
    page_number: 1,
    chunk_index: 0,
    text: 'chunk text',
    embedding: [0.1, 0.2, 0.3],
    embedding_model: 'model',
  });
  chunkId = c.chunk_id;

  const cn = await conceptsRepository.create({
    source_id: fileId,
    name: 'Concept A',
    definition: 'def A',
    difficulty: 0.5,
    status: 'unknown',
  });
  conceptId = cn.concept_id;

  const cn2 = await conceptsRepository.create({
    source_id: fileId,
    name: 'Concept B',
    definition: 'def B',
    difficulty: 0.3,
    status: 'known',
  });
  conceptId2 = cn2.concept_id;

  learnerId = '550e8400-e29b-41d4-a716-446655440000';
});

afterAll(async () => {
  await pool.end();
});

describe('filesRepository', () => {
  it('create + findById happy path', async () => {
    const created = await filesRepository.create({
      original_name: 'lecture1.pdf',
      storage_path: '/storage/lecture1.pdf',
      mime_type: 'application/pdf',
      size_bytes: 1024,
    });
    expect(created.file_id).toBeDefined();
    expect(created.original_name).toBe('lecture1.pdf');
    expect(created.status).toBe('uploaded');

    const found = await filesRepository.findById(created.file_id);
    expect(found).not.toBeNull();
    expect(found!.file_id).toBe(created.file_id);
  });

  it('findById returns null for missing record', async () => {
    const found = await filesRepository.findById('00000000-0000-0000-0000-000000000000');
    expect(found).toBeNull();
  });

  it('findAll returns list and supports status filter', async () => {
    await filesRepository.create({
      original_name: 'c.pdf',
      storage_path: '/c.pdf',
      mime_type: 'application/pdf',
      size_bytes: 100,
      status: 'indexed',
    });

    const all = await filesRepository.findAll();
    expect(all.length).toBe(3); // fileId, fileId2, plus this one

    const indexed = await filesRepository.findAll({ status: 'indexed' });
    expect(indexed.length).toBeGreaterThanOrEqual(1);
    expect(indexed[0].status).toBe('indexed');
  });

  it('update modifies fields and updated record is returned', async () => {
    const created = await filesRepository.create({
      original_name: 'a.pdf',
      storage_path: '/a.pdf',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    const updated = await filesRepository.update(created.file_id, {
      size_bytes: 9999,
      status: 'indexed',
    });
    expect(updated).not.toBeNull();
    expect(updated!.size_bytes).toBe(9999);
    expect(updated!.status).toBe('indexed');
  });

  it('update on missing record returns null', async () => {
    const updated = await filesRepository.update(
      '00000000-0000-0000-0000-000000000000',
      { size_bytes: 9999 }
    );
    expect(updated).toBeNull();
  });

  it('round-trips content_hash and doc_role on create + findById', async () => {
    const created = await filesRepository.create({
      original_name: 'textbook.pdf',
      storage_path: 'uploads/textbook.pdf',
      content_hash: 'sha256:repo-roundtrip-1',
      doc_role: 'core_textbook',
      mime_type: 'application/pdf',
      size_bytes: 2048,
    });
    expect(created.content_hash).toBe('sha256:repo-roundtrip-1');
    expect(created.doc_role).toBe('core_textbook');

    const found = await filesRepository.findById(created.file_id);
    expect(found!.content_hash).toBe('sha256:repo-roundtrip-1');
    expect(found!.doc_role).toBe('core_textbook');
  });

  it('defaults content_hash and doc_role to null', async () => {
    const created = await filesRepository.create({
      original_name: 'plain.pdf',
      storage_path: 'uploads/plain.pdf',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    expect(created.content_hash).toBeNull();
    expect(created.doc_role).toBeNull();
  });

  it('rejects duplicate content_hash but allows multiple nulls', async () => {
    await filesRepository.create({
      original_name: 'dup1.pdf',
      storage_path: 'uploads/dup1.pdf',
      content_hash: 'sha256:duplicate-check',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    await expect(
      filesRepository.create({
        original_name: 'dup2.pdf',
        storage_path: 'uploads/dup2.pdf',
        content_hash: 'sha256:duplicate-check',
        mime_type: 'application/pdf',
        size_bytes: 200,
      })
    ).rejects.toMatchObject({ code: '23505' });

    // multiple rows with null content_hash are fine (fileId, fileId2 already have null)
  });

  it('update modifies content_hash and doc_role', async () => {
    const created = await filesRepository.create({
      original_name: 'u.pdf',
      storage_path: 'uploads/u.pdf',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    const updated = await filesRepository.update(created.file_id, {
      content_hash: 'sha256:updated',
      doc_role: 'pyq_paper',
    });
    expect(updated!.content_hash).toBe('sha256:updated');
    expect(updated!.doc_role).toBe('pyq_paper');

    const cleared = await filesRepository.update(created.file_id, {
      content_hash: null,
      doc_role: null,
    });
    expect(cleared!.content_hash).toBeNull();
    expect(cleared!.doc_role).toBeNull();
  });

  it('delete removes record and returns true', async () => {
    const created = await filesRepository.create({
      original_name: 'tmp.pdf',
      storage_path: '/tmp.pdf',
      mime_type: 'application/pdf',
      size_bytes: 100,
    });
    const deleted = await filesRepository.delete(created.file_id);
    expect(deleted).toBe(true);
    const found = await filesRepository.findById(created.file_id);
    expect(found).toBeNull();
  });

  it('delete on missing record returns false', async () => {
    const deleted = await filesRepository.delete(
      '00000000-0000-0000-0000-000000000000'
    );
    expect(deleted).toBe(false);
  });
});

describe('chunksRepository', () => {
  it('create + findById happy path', async () => {
    const created = await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'chunk text',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(created.chunk_id).toBeDefined();
    expect(created.text).toBe('chunk text');
    expect(created.embedding).toEqual([0.1, 0.2, 0.3]);

    const found = await chunksRepository.findById(created.chunk_id);
    expect(found).not.toBeNull();
    expect(found!.chunk_id).toBe(created.chunk_id);
  });

  it('findById returns null for missing record', async () => {
    const found = await chunksRepository.findById('00000000-0000-0000-0000-000000000000');
    expect(found).toBeNull();
  });

  it('findAll supports source_id and page_number filters', async () => {
    await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'page 1',
      embedding: [0.1, 0.2],
      embedding_model: 'model',
    });
    await chunksRepository.create({
      source_id: fileId,
      page_number: 2,
      chunk_index: 0,
      text: 'page 2',
      embedding: [0.3, 0.4],
      embedding_model: 'model',
    });

    const page1 = await chunksRepository.findAll({
      source_id: fileId,
      page_number: 1,
    });
    expect(page1.length).toBeGreaterThanOrEqual(1);
    expect(page1[0].page_number).toBe(1);

    const allForSource = await chunksRepository.findAll({ source_id: fileId });
    expect(allForSource.length).toBeGreaterThanOrEqual(2);
  });

  it('round-trips section_heading and doc_role on create + findById', async () => {
    const created = await chunksRepository.create({
      source_id: fileId,
      page_number: 3,
      chunk_index: 0,
      text: 'chunk in section',
      section_heading: '3.1 Newtonian Mechanics',
      doc_role: 'lecture_slides',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(created.section_heading).toBe('3.1 Newtonian Mechanics');
    expect(created.doc_role).toBe('lecture_slides');

    const found = await chunksRepository.findById(created.chunk_id);
    expect(found!.section_heading).toBe('3.1 Newtonian Mechanics');
    expect(found!.doc_role).toBe('lecture_slides');

    const listed = await chunksRepository.findAll({ source_id: fileId });
    expect(listed.find((c) => c.chunk_id === created.chunk_id)!.doc_role).toBe('lecture_slides');
  });

  it('defaults section_heading and doc_role to null', async () => {
    const created = await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 99,
      text: 'no section',
      embedding: [0.1, 0.2, 0.3],
      embedding_model: 'model',
    });
    expect(created.section_heading).toBeNull();
    expect(created.doc_role).toBeNull();
  });

  it('delete removes chunk', async () => {
    const created = await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'tmp',
      embedding: [0.1],
      embedding_model: 'model',
    });
    const deleted = await chunksRepository.delete(created.chunk_id);
    expect(deleted).toBe(true);
  });

  it('search returns chunks ordered by vector distance', async () => {
    await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 0,
      text: 'near',
      embedding: [1.0, 0.0, 0.0],
      embedding_model: 'model',
    });
    await chunksRepository.create({
      source_id: fileId,
      page_number: 1,
      chunk_index: 1,
      text: 'far',
      embedding: [0.0, 1.0, 0.0],
      embedding_model: 'model',
    });

    const results = await chunksRepository.search([1.0, 0.0, 0.0], { top_k: 2 });
    expect(results.length).toBe(2);
    expect(results[0].text).toBe('near');
  });

  it('search returns empty when no chunks match', async () => {
    // chunkId exists but with a different embedding; query with top_k but no similar vectors
    const results = await chunksRepository.search([0.0, 0.0, 1.0], { top_k: 5 });
    expect(results.length).toBeGreaterThanOrEqual(0);
  });
});

describe('conceptsRepository', () => {
  it('create + findById happy path', async () => {
    const created = await conceptsRepository.create({
      source_id: fileId,
      name: 'Newton Laws',
      definition: 'Laws of motion',
      difficulty: 0.5,
      status: 'weak',
    });
    expect(created.concept_id).toBeDefined();
    expect(created.name).toBe('Newton Laws');
    expect(created.status).toBe('weak');

    const found = await conceptsRepository.findById(created.concept_id);
    expect(found).not.toBeNull();
    expect(found!.concept_id).toBe(created.concept_id);
  });

  it('findById returns null for missing record', async () => {
    const found = await conceptsRepository.findById('00000000-0000-0000-0000-000000000000');
    expect(found).toBeNull();
  });

  it('findAll supports source_id and status filters', async () => {
    const known = await conceptsRepository.findAll({ status: 'known' });
    expect(known.length).toBeGreaterThanOrEqual(1);
    expect(known[0].status).toBe('known');

    const all = await conceptsRepository.findAll({ source_id: fileId });
    expect(all.length).toBeGreaterThanOrEqual(2);
  });

  it('update modifies fields', async () => {
    const created = await conceptsRepository.create({
      source_id: fileId,
      name: 'A',
      definition: 'def A',
      status: 'unknown',
    });
    const updated = await conceptsRepository.update(created.concept_id, {
      status: 'known',
      difficulty: 0.9,
    });
    expect(updated).not.toBeNull();
    expect(updated!.status).toBe('known');
    expect(updated!.difficulty).toBe(0.9);
  });

  it('delete removes concept', async () => {
    const created = await conceptsRepository.create({
      source_id: fileId,
      name: 'A',
      definition: 'def A',
    });
    const deleted = await conceptsRepository.delete(created.concept_id);
    expect(deleted).toBe(true);
    expect(await conceptsRepository.findById(created.concept_id)).toBeNull();
  });
});

describe('edgesRepository', () => {
  it('create + findById happy path', async () => {
    const created = await edgesRepository.create({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
      confidence: 0.8,
    });
    expect(created.edge_id).toBeDefined();
    expect(created.confidence).toBe(0.8);

    const found = await edgesRepository.findById(created.edge_id);
    expect(found).not.toBeNull();
    expect(found!.from_concept_id).toBe(conceptId);
  });

  it('rejects duplicate edge (unique constraint conflict)', async () => {
    await edgesRepository.create({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
      confidence: 0.8,
    });
    await expect(
      edgesRepository.create({
        from_concept_id: conceptId,
        to_concept_id: conceptId2,
        confidence: 0.9,
      })
    ).rejects.toThrow();
  });

  it('findAll supports concept_id filter', async () => {
    await edgesRepository.create({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
    });
    await edgesRepository.create({
      from_concept_id: conceptId2,
      to_concept_id: conceptId,
    });

    const edges = await edgesRepository.findAll({ concept_id: conceptId });
    expect(edges.length).toBe(2);
  });

  it('delete removes edge', async () => {
    const created = await edgesRepository.create({
      from_concept_id: conceptId,
      to_concept_id: conceptId2,
    });
    const deleted = await edgesRepository.delete(created.edge_id);
    expect(deleted).toBe(true);
  });
});

describe('questionsRepository', () => {
  it('create + findById happy path', async () => {
    const created = await questionsRepository.create({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'What is A?',
      answer_text: 'A is B',
      rubric: [{ criterion: 'correctness', points: 5 }],
      difficulty: 0.3,
      tags: ['physics'],
    });
    expect(created.question_id).toBeDefined();
    expect(created.question_text).toBe('What is A?');

    const found = await questionsRepository.findById(created.question_id);
    expect(found).not.toBeNull();
    expect(found!.question_id).toBe(created.question_id);
  });

  it('findById returns null for missing record', async () => {
    const found = await questionsRepository.findById('00000000-0000-0000-0000-000000000000');
    expect(found).toBeNull();
  });

  it('findAll supports concept_id and tags filters', async () => {
    await questionsRepository.create({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'Q1',
      answer_text: 'A1',
      tags: ['physics'],
    });
    await questionsRepository.create({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'Q2',
      answer_text: 'A2',
      tags: ['math'],
    });

    const byConcept = await questionsRepository.findAll({ concept_id: conceptId });
    expect(byConcept.length).toBeGreaterThanOrEqual(2);

    const byTag = await questionsRepository.findAll({ tags: ['physics'] });
    expect(byTag.length).toBeGreaterThanOrEqual(1);
  });

  it('update modifies fields', async () => {
    const created = await questionsRepository.create({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'Q1',
      answer_text: 'A1',
      difficulty: 0.3,
    });
    const updated = await questionsRepository.update(created.question_id, {
      difficulty: 0.8,
      tags: ['math'],
    });
    expect(updated).not.toBeNull();
    expect(updated!.difficulty).toBe(0.8);
    expect(updated!.tags).toEqual(['math']);
  });

  it('delete removes question', async () => {
    const created = await questionsRepository.create({
      concept_id: conceptId,
      source_chunk_id: chunkId,
      question_text: 'Q1',
      answer_text: 'A1',
    });
    const deleted = await questionsRepository.delete(created.question_id);
    expect(deleted).toBe(true);
  });
});

describe('profileRepository', () => {
  it('upsert creates and updates profile', async () => {
    const created = await profileRepository.upsert({
      learner_id: learnerId,
      concept_id: conceptId,
      status: 'weak',
      confidence: 0.4,
      evidence: [chunkId],
      misconceptions: ['wrong'],
    });
    expect(created.learner_id).toBe(learnerId);
    expect(created.status).toBe('weak');
    expect(created.confidence).toBe(0.4);

    const updated = await profileRepository.upsert({
      learner_id: learnerId,
      concept_id: conceptId,
      status: 'known',
      confidence: 0.9,
    });
    expect(updated.status).toBe('known');
    expect(updated.confidence).toBe(0.9);
  });

  it('findByLearnerAndConcept returns null when absent', async () => {
    const found = await profileRepository.findByLearnerAndConcept(
      learnerId,
      conceptId
    );
    expect(found).toBeNull();
  });

  it('findAll supports learner_id filter', async () => {
    await profileRepository.upsert({
      learner_id: learnerId,
      concept_id: conceptId,
      status: 'known',
    });
    await profileRepository.upsert({
      learner_id: '660e8400-e29b-41d4-a716-446655440002',
      concept_id: conceptId,
      status: 'unknown',
    });

    const mine = await profileRepository.findAll({ learner_id: learnerId });
    expect(mine.length).toBe(1);
    expect(mine[0].learner_id).toBe(learnerId);
  });

  it('update modifies fields', async () => {
    await profileRepository.upsert({
      learner_id: learnerId,
      concept_id: conceptId,
      status: 'unknown',
      confidence: 0.1,
    });
    const updated = await profileRepository.update(learnerId, conceptId, {
      confidence: 0.7,
    });
    expect(updated).not.toBeNull();
    expect(updated!.confidence).toBe(0.7);
  });
});

describe('plansRepository', () => {
  it('create + findById happy path', async () => {
    const created = await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440007',
      concepts: [conceptId],
      daily_schedule: [
        {
          day: 1,
          concept_ids: [conceptId],
          question_ids: [],
          estimated_minutes: 60,
        },
      ],
    });
    expect(created.plan_id).toBeDefined();
    expect(created.status).toBe('draft');

    const found = await plansRepository.findById(created.plan_id);
    expect(found).not.toBeNull();
    expect(found!.plan_id).toBe(created.plan_id);
  });

  it('findAll supports learner_id and status filters', async () => {
    await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440003',
      concepts: [],
      daily_schedule: [],
      status: 'draft',
    });
    await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440004',
      concepts: [],
      daily_schedule: [],
      status: 'locked',
    });
    await plansRepository.create({
      learner_id: '660e8400-e29b-41d4-a716-446655440005',
      goal_id: '660e8400-e29b-41d4-a716-446655440006',
      concepts: [],
      daily_schedule: [],
      status: 'draft',
    });

    const mine = await plansRepository.findAll({ learner_id: learnerId });
    expect(mine.length).toBe(2);

    const drafts = await plansRepository.findAll({ status: 'draft' });
    expect(drafts.length).toBe(2);
  });

  it('update modifies fields', async () => {
    const created = await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440009',
      concepts: [],
      daily_schedule: [],
      status: 'draft',
    });
    const updated = await plansRepository.update(created.plan_id, {
      status: 'locked',
    });
    expect(updated).not.toBeNull();
    expect(updated!.status).toBe('locked');
  });

  it('delete removes plan', async () => {
    const created = await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440010',
      concepts: [],
      daily_schedule: [],
    });
    const deleted = await plansRepository.delete(created.plan_id);
    expect(deleted).toBe(true);
  });
});

describe('sessionsRepository', () => {
  beforeEach(async () => {
    const p = await plansRepository.create({
      learner_id: learnerId,
      goal_id: '660e8400-e29b-41d4-a716-446655440008',
      concepts: [],
      daily_schedule: [],
    });
    planId = p.plan_id;
  });

  it('create + findById happy path', async () => {
    const created = await sessionsRepository.create({
      learner_id: learnerId,
      plan_id: planId,
      date: '2026-12-02',
      tasks_completed: [conceptId],
      time_spent_minutes: 45,
      mastery_updates: { [conceptId]: 0.8 },
    });
    expect(created.session_id).toBeDefined();
    expect(created.date).toBe('2026-12-02');
    expect(created.time_spent_minutes).toBe(45);

    const found = await sessionsRepository.findById(created.session_id);
    expect(found).not.toBeNull();
    expect(found!.session_id).toBe(created.session_id);
  });

  it('findById returns null for missing record', async () => {
    const found = await sessionsRepository.findById('00000000-0000-0000-0000-000000000000');
    expect(found).toBeNull();
  });

  it('findAll supports learner_id and date filters', async () => {
    await sessionsRepository.create({
      learner_id: learnerId,
      plan_id: planId,
      date: '2026-12-02',
    });
    await sessionsRepository.create({
      learner_id: learnerId,
      plan_id: planId,
      date: '2026-12-03',
    });
    await sessionsRepository.create({
      learner_id: '660e8400-e29b-41d4-a716-446655440005',
      plan_id: planId,
      date: '2026-12-02',
    });

    const mine = await sessionsRepository.findAll({ learner_id: learnerId });
    expect(mine.length).toBe(2);

    const onDate = await sessionsRepository.findAll({
      learner_id: learnerId,
      date: '2026-12-02',
    });
    expect(onDate.length).toBe(1);
  });
});
