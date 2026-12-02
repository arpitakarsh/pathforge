import { pool } from '../db';
import { PrerequisiteEdge } from '../types';

const COLUMNS =
  'edge_id, from_concept_id, to_concept_id, confidence, created_at';

function rowToEdge(row: any): PrerequisiteEdge {
  return {
    edge_id: row.edge_id,
    from_concept_id: row.from_concept_id,
    to_concept_id: row.to_concept_id,
    confidence: row.confidence,
    created_at: row.created_at.toISOString(),
  };
}

export const edgesRepository = {
  async create(data: {
    from_concept_id: string;
    to_concept_id: string;
    confidence?: number;
  }): Promise<PrerequisiteEdge> {
    const { from_concept_id, to_concept_id, confidence = 1.0 } = data;
    const result = await pool.query(
      `INSERT INTO prerequisite_edges (from_concept_id, to_concept_id, confidence)
       VALUES ($1, $2, $3)
       RETURNING ${COLUMNS}`,
      [from_concept_id, to_concept_id, confidence]
    );
    return rowToEdge(result.rows[0]);
  },

  async findAll(filter?: { concept_id?: string }): Promise<PrerequisiteEdge[]> {
    let query = `SELECT ${COLUMNS} FROM prerequisite_edges`;
    const params: any[] = [];
    if (filter?.concept_id) {
      query += ` WHERE from_concept_id = $${params.length + 1} OR to_concept_id = $${params.length + 2}`;
      params.push(filter.concept_id, filter.concept_id);
    }
    query += ' ORDER BY created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToEdge);
  },

  async findById(edge_id: string): Promise<PrerequisiteEdge | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM prerequisite_edges WHERE edge_id = $1`,
      [edge_id]
    );
    if (result.rows.length === 0) return null;
    return rowToEdge(result.rows[0]);
  },

  async delete(edge_id: string): Promise<boolean> {
    const result = await pool.query(
      `DELETE FROM prerequisite_edges WHERE edge_id = $1`,
      [edge_id]
    );
    return (result.rowCount ?? 0) > 0;
  },

  async findEdgesBetween(from_concept_id: string, to_concept_id: string): Promise<PrerequisiteEdge[]> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM prerequisite_edges WHERE from_concept_id = $1 AND to_concept_id = $2`,
      [from_concept_id, to_concept_id]
    );
    return result.rows.map(rowToEdge);
  },
};
