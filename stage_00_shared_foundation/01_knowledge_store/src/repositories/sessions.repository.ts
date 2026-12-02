import { pool } from '../db';
import { DailySessionLog } from '../types';

const COLUMNS =
  'session_id, learner_id, plan_id, to_char(date, \'YYYY-MM-DD\') as date, tasks_completed, time_spent_minutes, mastery_updates, created_at';

function rowToSession(row: any): DailySessionLog {
  return {
    session_id: row.session_id,
    learner_id: row.learner_id,
    plan_id: row.plan_id,
    date: row.date,
    tasks_completed: row.tasks_completed ?? [],
    time_spent_minutes: row.time_spent_minutes,
    mastery_updates: row.mastery_updates ?? {},
    created_at: row.created_at.toISOString(),
  };
}

export const sessionsRepository = {
  async create(data: {
    learner_id: string;
    plan_id: string;
    date: string;
    tasks_completed?: string[];
    time_spent_minutes?: number;
    mastery_updates?: Record<string, number>;
  }): Promise<DailySessionLog> {
    const {
      learner_id,
      plan_id,
      date,
      tasks_completed = [],
      time_spent_minutes = 0,
      mastery_updates = {},
    } = data;
    const result = await pool.query(
      `INSERT INTO daily_sessions (learner_id, plan_id, date, tasks_completed, time_spent_minutes, mastery_updates)
       VALUES ($1, $2, $3, $4, $5, $6::jsonb)
       RETURNING ${COLUMNS}`,
      [learner_id, plan_id, date, tasks_completed, time_spent_minutes, JSON.stringify(mastery_updates)]
    );
    return rowToSession(result.rows[0]);
  },

  async findAll(filter?: {
    learner_id?: string;
    date?: string;
  }): Promise<DailySessionLog[]> {
    let query = `SELECT ${COLUMNS} FROM daily_sessions`;
    const params: any[] = [];
    const conditions: string[] = [];
    if (filter?.learner_id) {
      conditions.push(`learner_id = $${params.length + 1}`);
      params.push(filter.learner_id);
    }
    if (filter?.date) {
      conditions.push(`date = $${params.length + 1}`);
      params.push(filter.date);
    }
    if (conditions.length > 0) query += ` WHERE ${conditions.join(' AND ')}`;
    query += ' ORDER BY date DESC, created_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToSession);
  },

  async findById(session_id: string): Promise<DailySessionLog | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM daily_sessions WHERE session_id = $1`,
      [session_id]
    );
    if (result.rows.length === 0) return null;
    return rowToSession(result.rows[0]);
  },
};
