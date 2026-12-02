import { pool } from '../db';
import { KnowledgeProfile } from '../types';

const COLUMNS =
  'learner_id, concept_id, status, confidence, evidence, misconceptions, updated_at';

function rowToProfile(row: any): KnowledgeProfile {
  return {
    learner_id: row.learner_id,
    concept_id: row.concept_id,
    status: row.status,
    confidence: row.confidence,
    evidence: row.evidence ?? [],
    misconceptions: row.misconceptions ?? [],
    updated_at: row.updated_at.toISOString(),
  };
}

export const profileRepository = {
  async upsert(data: {
    learner_id: string;
    concept_id: string;
    status: string;
    confidence?: number;
    evidence?: string[];
    misconceptions?: string[];
  }): Promise<KnowledgeProfile> {
    const {
      learner_id,
      concept_id,
      status,
      confidence = 0.0,
      evidence = [],
      misconceptions = [],
    } = data;
    const result = await pool.query(
      `INSERT INTO knowledge_profile (learner_id, concept_id, status, confidence, evidence, misconceptions, updated_at)
       VALUES ($1, $2, $3, $4, $5, $6, now())
       ON CONFLICT (learner_id, concept_id) DO UPDATE
         SET status = EXCLUDED.status,
             confidence = EXCLUDED.confidence,
             evidence = EXCLUDED.evidence,
             misconceptions = EXCLUDED.misconceptions,
             updated_at = now()
       RETURNING ${COLUMNS}`,
      [learner_id, concept_id, status, confidence, evidence, misconceptions]
    );
    return rowToProfile(result.rows[0]);
  },

  async findAll(filter?: { learner_id?: string }): Promise<KnowledgeProfile[]> {
    let query = `SELECT ${COLUMNS} FROM knowledge_profile`;
    const params: any[] = [];
    if (filter?.learner_id) {
      query += ` WHERE learner_id = $${params.length + 1}`;
      params.push(filter.learner_id);
    }
    query += ' ORDER BY updated_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToProfile);
  },

  async findByLearnerAndConcept(
    learner_id: string,
    concept_id: string
  ): Promise<KnowledgeProfile | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM knowledge_profile WHERE learner_id = $1 AND concept_id = $2`,
      [learner_id, concept_id]
    );
    if (result.rows.length === 0) return null;
    return rowToProfile(result.rows[0]);
  },

  async update(
    learner_id: string,
    concept_id: string,
    data: Partial<{
      status: string;
      confidence: number;
      evidence: string[];
      misconceptions: string[];
    }>
  ): Promise<KnowledgeProfile | null> {
    const fields: string[] = [];
    const params: any[] = [];
    let paramIndex = 1;
    for (const [key, value] of Object.entries(data)) {
      if (value !== undefined) {
        if (key === 'evidence' || key === 'misconceptions') {
          fields.push(`${key} = $${paramIndex}`);
          params.push(value);
        } else {
          fields.push(`${key} = $${paramIndex}`);
          params.push(value);
        }
        paramIndex++;
      }
    }
    fields.push('updated_at = now()');
    params.push(learner_id, concept_id);
    const result = await pool.query(
      `UPDATE knowledge_profile SET ${fields.join(', ')} WHERE learner_id = $${paramIndex} AND concept_id = $${paramIndex + 1} RETURNING ${COLUMNS}`,
      params
    );
    if (result.rows.length === 0) return null;
    return rowToProfile(result.rows[0]);
  },
};
