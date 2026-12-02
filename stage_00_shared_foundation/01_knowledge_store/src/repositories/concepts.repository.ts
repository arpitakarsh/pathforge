import { pool } from '../db';
import { ConceptNode, ConceptStatus } from '../types';
import { NotFoundError } from '../errors';

const COLUMNS =
  'concept_id, source_id, name, definition, difficulty, status, created_at, updated_at';

function rowToConcept(row: any): ConceptNode {
  return {
    concept_id: row.concept_id,
    source_id: row.source_id,
    name: row.name,
    definition: row.definition,
    difficulty: row.difficulty,
    status: row.status as ConceptStatus,
    created_at: row.created_at.toISOString(),
    updated_at: row.updated_at.toISOString(),
  };
}

export const conceptsRepository = {
  async create(data: {
    source_id: string;
    name: string;
    definition: string;
    difficulty?: number;
    status?: ConceptStatus;
  }): Promise<ConceptNode> {
    const {
      source_id,
      name,
      definition,
      difficulty = 0.5,
      status = 'unknown',
    } = data;
    const result = await pool.query(
      `INSERT INTO concepts (source_id, name, definition, difficulty, status)
       VALUES ($1, $2, $3, $4, $5)
       RETURNING ${COLUMNS}`,
      [source_id, name, definition, difficulty, status]
    );
    return rowToConcept(result.rows[0]);
  },

  async findAll(filter?: {
    source_id?: string;
    status?: ConceptStatus;
  }): Promise<ConceptNode[]> {
    let query = `SELECT ${COLUMNS} FROM concepts`;
    const params: any[] = [];
    const conditions: string[] = [];
    if (filter?.source_id) {
      conditions.push(`source_id = $${params.length + 1}`);
      params.push(filter.source_id);
    }
    if (filter?.status) {
      conditions.push(`status = $${params.length + 1}`);
      params.push(filter.status);
    }
    if (conditions.length > 0) query += ` WHERE ${conditions.join(' AND ')}`;
    query += ' ORDER BY created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToConcept);
  },

  async findById(concept_id: string): Promise<ConceptNode | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM concepts WHERE concept_id = $1`,
      [concept_id]
    );
    if (result.rows.length === 0) return null;
    return rowToConcept(result.rows[0]);
  },

  async update(
    concept_id: string,
    data: Partial<{
      source_id: string;
      name: string;
      definition: string;
      difficulty: number;
      status: ConceptStatus;
    }>
  ): Promise<ConceptNode | null> {
    const fields: string[] = [];
    const params: any[] = [];
    let paramIndex = 1;
    for (const [key, value] of Object.entries(data)) {
      if (value !== undefined) {
        fields.push(`${key} = $${paramIndex}`);
        params.push(value);
        paramIndex++;
      }
    }
    fields.push('updated_at = now()');
    params.push(concept_id);
    const result = await pool.query(
      `UPDATE concepts SET ${fields.join(', ')} WHERE concept_id = $${paramIndex} RETURNING ${COLUMNS}`,
      params
    );
    if (result.rows.length === 0) return null;
    return rowToConcept(result.rows[0]);
  },

  async delete(concept_id: string): Promise<boolean> {
    const result = await pool.query(
      `DELETE FROM concepts WHERE concept_id = $1`,
      [concept_id]
    );
    return (result.rowCount ?? 0) > 0;
  },
};
