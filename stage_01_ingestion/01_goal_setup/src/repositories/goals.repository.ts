import { randomUUID } from 'crypto';
import { pool } from '../db';
import { CreateGoalInput, GoalMetadata, UpdateGoalInput } from '../types';

interface GoalRow {
  goal_id: string;
  learner_id: string;
  goal: string;
  deadline: string;
  daily_study_hours: string | number;
  created_at: Date | string;
}

const SELECT_COLUMNS = `
  goal_id,
  learner_id,
  goal,
  to_char(deadline, 'YYYY-MM-DD') AS deadline,
  daily_study_hours,
  created_at
`;

function mapRow(row: GoalRow): GoalMetadata {
  return {
    goal_id: row.goal_id,
    learner_id: row.learner_id,
    goal: row.goal,
    deadline: row.deadline,
    daily_study_hours: Number(row.daily_study_hours),
    created_at:
      row.created_at instanceof Date
        ? row.created_at.toISOString()
        : new Date(row.created_at).toISOString(),
  };
}

export async function create(
  input: CreateGoalInput,
  clock: () => Date,
): Promise<GoalMetadata> {
  const goal_id = randomUUID();
  const created_at = clock();

  const result = await pool.query<GoalRow>(
    `INSERT INTO goals (goal_id, learner_id, goal, deadline, daily_study_hours, created_at)
     VALUES ($1, $2, $3, $4, $5, $6)
     RETURNING ${SELECT_COLUMNS}`,
    [
      goal_id,
      input.learner_id,
      input.goal,
      input.deadline,
      input.daily_study_hours,
      created_at,
    ],
  );

  return mapRow(result.rows[0]);
}

export async function findById(goal_id: string): Promise<GoalMetadata | null> {
  const result = await pool.query<GoalRow>(
    `SELECT ${SELECT_COLUMNS} FROM goals WHERE goal_id = $1`,
    [goal_id],
  );

  return result.rows.length > 0 ? mapRow(result.rows[0]) : null;
}

export async function update(
  goal_id: string,
  changes: UpdateGoalInput,
  _clock: () => Date,
): Promise<GoalMetadata | null> {
  const assignments: string[] = [];
  const values: Array<string | number> = [];

  if (changes.goal !== undefined) {
    values.push(changes.goal);
    assignments.push(`goal = $${values.length}`);
  }
  if (changes.deadline !== undefined) {
    values.push(changes.deadline);
    assignments.push(`deadline = $${values.length}`);
  }
  if (changes.daily_study_hours !== undefined) {
    values.push(changes.daily_study_hours);
    assignments.push(`daily_study_hours = $${values.length}`);
  }

  if (assignments.length === 0) {
    return findById(goal_id);
  }

  values.push(goal_id);
  const result = await pool.query<GoalRow>(
    `UPDATE goals
     SET ${assignments.join(', ')}
     WHERE goal_id = $${values.length}
     RETURNING ${SELECT_COLUMNS}`,
    values,
  );

  return result.rows.length > 0 ? mapRow(result.rows[0]) : null;
}
