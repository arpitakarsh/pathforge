import { pool } from '../db';
import { StudyPlan } from '../types';

const COLUMNS =
  'plan_id, learner_id, goal_id, concepts, daily_schedule, status, created_at, updated_at';

function rowToPlan(row: any): StudyPlan {
  return {
    plan_id: row.plan_id,
    learner_id: row.learner_id,
    goal_id: row.goal_id,
    concepts: row.concepts ?? [],
    daily_schedule: row.daily_schedule ?? [],
    status: row.status,
    created_at: row.created_at.toISOString(),
    updated_at: row.updated_at.toISOString(),
  };
}

export const plansRepository = {
  async create(data: {
    learner_id: string;
    goal_id: string;
    concepts: string[];
    daily_schedule: { day: number; concept_ids: string[]; question_ids: string[]; estimated_minutes: number }[];
    status?: string;
  }): Promise<StudyPlan> {
    const {
      learner_id,
      goal_id,
      concepts = [],
      daily_schedule = [],
      status = 'draft',
    } = data;
    const result = await pool.query(
      `INSERT INTO study_plans (learner_id, goal_id, concepts, daily_schedule, status)
       VALUES ($1, $2, $3, $4::jsonb, $5)
       RETURNING ${COLUMNS}`,
      [learner_id, goal_id, concepts, JSON.stringify(daily_schedule), status]
    );
    return rowToPlan(result.rows[0]);
  },

  async findAll(filter?: {
    learner_id?: string;
    status?: string;
  }): Promise<StudyPlan[]> {
    let query = `SELECT ${COLUMNS} FROM study_plans`;
    const params: any[] = [];
    const conditions: string[] = [];
    if (filter?.learner_id) {
      conditions.push(`learner_id = $${params.length + 1}`);
      params.push(filter.learner_id);
    }
    if (filter?.status) {
      conditions.push(`status = $${params.length + 1}`);
      params.push(filter.status);
    }
    if (conditions.length > 0) query += ` WHERE ${conditions.join(' AND ')}`;
    query += ' ORDER BY created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToPlan);
  },

  async findById(plan_id: string): Promise<StudyPlan | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM study_plans WHERE plan_id = $1`,
      [plan_id]
    );
    if (result.rows.length === 0) return null;
    return rowToPlan(result.rows[0]);
  },

  async update(
    plan_id: string,
    data: Partial<{
      learner_id: string;
      goal_id: string;
      concepts: string[];
      daily_schedule: { day: number; concept_ids: string[]; question_ids: string[]; estimated_minutes: number }[];
      status: string;
    }>
  ): Promise<StudyPlan | null> {
    const fields: string[] = [];
    const params: any[] = [];
    let paramIndex = 1;
    for (const [key, value] of Object.entries(data)) {
      if (value !== undefined) {
        if (key === 'concepts' || key === 'daily_schedule') {
          fields.push(`${key} = $${paramIndex}::jsonb`);
          params.push(JSON.stringify(value));
        } else {
          fields.push(`${key} = $${paramIndex}`);
          params.push(value);
        }
        paramIndex++;
      }
    }
    fields.push('updated_at = now()');
    params.push(plan_id);
    const result = await pool.query(
      `UPDATE study_plans SET ${fields.join(', ')} WHERE plan_id = $${paramIndex} RETURNING ${COLUMNS}`,
      params
    );
    if (result.rows.length === 0) return null;
    return rowToPlan(result.rows[0]);
  },

  async delete(plan_id: string): Promise<boolean> {
    const result = await pool.query(
      `DELETE FROM study_plans WHERE plan_id = $1`,
      [plan_id]
    );
    return (result.rowCount ?? 0) > 0;
  },
};
