import { pool } from '../db';
import { SourceChunk, DocRole } from '../types';
import { NotFoundError } from '../errors';

const COLUMNS =
  'chunk_id, source_id, page_number, chunk_index, text, section_heading, doc_role, embedding, embedding_model, created_at';

function parseEmbedding(val: any): number[] {
  if (Array.isArray(val)) return val.map(Number);
  if (typeof val === 'string') {
    const trimmed = val.trim();
    if (trimmed.startsWith('[')) return JSON.parse(trimmed);
    return trimmed.split(',').map(Number);
  }
  return [];
}

function rowToChunk(row: any): SourceChunk {
  return {
    chunk_id: row.chunk_id,
    source_id: row.source_id,
    page_number: row.page_number,
    chunk_index: row.chunk_index,
    text: row.text,
    section_heading: row.section_heading ?? null,
    doc_role: (row.doc_role as DocRole) ?? null,
    embedding: parseEmbedding(row.embedding),
    embedding_model: row.embedding_model,
    created_at: row.created_at.toISOString(),
  };
}

export const chunksRepository = {
  async create(data: {
    source_id: string;
    page_number: number;
    chunk_index: number;
    text: string;
    section_heading?: string | null;
    doc_role?: DocRole | null;
    embedding: number[];
    embedding_model: string;
  }): Promise<SourceChunk> {
    const {
      source_id,
      page_number,
      chunk_index,
      text,
      section_heading = null,
      doc_role = null,
      embedding,
      embedding_model,
    } = data;
    const result = await pool.query(
      `INSERT INTO source_chunks (source_id, page_number, chunk_index, text, section_heading, doc_role, embedding, embedding_model)
       VALUES ($1, $2, $3, $4, $5, $6, $7::vector, $8)
       RETURNING ${COLUMNS}`,
      [
        source_id,
        page_number,
        chunk_index,
        text,
        section_heading,
        doc_role,
        JSON.stringify(embedding),
        embedding_model,
      ]
    );
    return rowToChunk(result.rows[0]);
  },

  async findAll(filter?: {
    source_id?: string;
    page_number?: number;
  }): Promise<SourceChunk[]> {
    let query = `SELECT ${COLUMNS} FROM source_chunks`;
    const params: any[] = [];
    let conditions: string[] = [];
    if (filter?.source_id) {
      conditions.push(`source_id = $${params.length + 1}`);
      params.push(filter.source_id);
    }
    if (filter?.page_number !== undefined) {
      conditions.push(`page_number = $${params.length + 1}`);
      params.push(filter.page_number);
    }
    if (conditions.length > 0) query += ` WHERE ${conditions.join(' AND ')}`;
    query += ' ORDER BY created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToChunk);
  },

  async findById(chunk_id: string): Promise<SourceChunk | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM source_chunks WHERE chunk_id = $1`,
      [chunk_id]
    );
    if (result.rows.length === 0) return null;
    return rowToChunk(result.rows[0]);
  },

  async delete(chunk_id: string): Promise<boolean> {
    const result = await pool.query(
      `DELETE FROM source_chunks WHERE chunk_id = $1`,
      [chunk_id]
    );
    return (result.rowCount ?? 0) > 0;
  },

  async search(
    queryEmbedding: number[],
    opts?: { top_k?: number; source_id?: string }
  ): Promise<SourceChunk[]> {
    const top_k = opts?.top_k ?? 10;
    const params: any[] = [JSON.stringify(queryEmbedding), top_k];
    let sql = `SELECT ${COLUMNS} FROM source_chunks WHERE embedding IS NOT NULL`;
    if (opts?.source_id) {
      params.push(opts.source_id);
      sql += ` AND source_id = $${params.length}`;
    }
    // $1 = embedding vector, $2 = top_k limit (fixed indices; source_id, if present, is $3)
    sql += ` ORDER BY embedding <=> $1::vector LIMIT $2`;
    const result = await pool.query(sql, params);
    return result.rows.map(rowToChunk);
  },
};
