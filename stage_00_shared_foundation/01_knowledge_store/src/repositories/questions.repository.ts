import { pool } from '../db';
import { QuestionBankItem } from '../types';

const COLUMNS =
  'question_id, concept_id, source_chunk_id, question_text, answer_text, rubric, difficulty, tags, created_at';

function rowToQuestion(row: any): QuestionBankItem {
  return {
    question_id: row.question_id,
    concept_id: row.concept_id,
    source_chunk_id: row.source_chunk_id,
    question_text: row.question_text,
    answer_text: row.answer_text,
    rubric: row.rubric ?? [],
    difficulty: row.difficulty,
    tags: row.tags ?? [],
    created_at: row.created_at.toISOString(),
  };
}

export const questionsRepository = {
  async create(data: {
    concept_id: string;
    source_chunk_id: string;
    question_text: string;
    answer_text: string;
    rubric: { criterion: string; points: number }[];
    difficulty?: number;
    tags?: string[];
  }): Promise<QuestionBankItem> {
    const {
      concept_id,
      source_chunk_id,
      question_text,
      answer_text,
      rubric = [],
      difficulty = 0.5,
      tags = [],
    } = data;
    const result = await pool.query(
      `INSERT INTO question_bank (concept_id, source_chunk_id, question_text, answer_text, rubric, difficulty, tags)
       VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7)
       RETURNING ${COLUMNS}`,
      [concept_id, source_chunk_id, question_text, answer_text, JSON.stringify(rubric), difficulty, tags]
    );
    return rowToQuestion(result.rows[0]);
  },

  async findAll(filter?: {
    concept_id?: string;
    tags?: string[];
  }): Promise<QuestionBankItem[]> {
    let query = `SELECT ${COLUMNS} FROM question_bank`;
    const params: any[] = [];
    const conditions: string[] = [];
    if (filter?.concept_id) {
      conditions.push(`concept_id = $${params.length + 1}`);
      params.push(filter.concept_id);
    }
    if (filter?.tags && filter.tags.length > 0) {
      conditions.push(`tags && $${params.length + 1}`);
      params.push(filter.tags);
    }
    if (conditions.length > 0) query += ` WHERE ${conditions.join(' AND ')}`;
    query += ' ORDER BY created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToQuestion);
  },

  async findById(question_id: string): Promise<QuestionBankItem | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM question_bank WHERE question_id = $1`,
      [question_id]
    );
    if (result.rows.length === 0) return null;
    return rowToQuestion(result.rows[0]);
  },

  async update(
    question_id: string,
    data: Partial<{
      concept_id: string;
      source_chunk_id: string;
      question_text: string;
      answer_text: string;
      rubric: { criterion: string; points: number }[];
      difficulty: number;
      tags: string[];
    }>
  ): Promise<QuestionBankItem | null> {
    const fields: string[] = [];
    const params: any[] = [];
    let paramIndex = 1;
    for (const [key, value] of Object.entries(data)) {
      if (value !== undefined) {
        if (key === 'rubric') {
          fields.push(`${key} = $${paramIndex}::jsonb`);
          params.push(JSON.stringify(value));
        } else {
          fields.push(`${key} = $${paramIndex}`);
          params.push(value);
        }
        paramIndex++;
      }
    }
    if (fields.length === 0) return this.findById(question_id);
    params.push(question_id);
    const result = await pool.query(
      `UPDATE question_bank SET ${fields.join(', ')} WHERE question_id = $${paramIndex} RETURNING ${COLUMNS}`,
      params
    );
    if (result.rows.length === 0) return null;
    return rowToQuestion(result.rows[0]);
  },

  async delete(question_id: string): Promise<boolean> {
    const result = await pool.query(
      `DELETE FROM question_bank WHERE question_id = $1`,
      [question_id]
    );
    return (result.rowCount ?? 0) > 0;
  },
};
