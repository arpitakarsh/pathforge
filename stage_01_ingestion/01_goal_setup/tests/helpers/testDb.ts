import { pool } from '../../src/db';
import { applyMigrations } from '../../scripts/migrate';

export { pool };

export async function prepareDatabase(): Promise<void> {
  await applyMigrations(pool);
}

/**
 * Deletes only the goal rows created by this test suite, by goal_id. Never
 * truncates or wipes the goals table, because the database is shared with
 * 01_knowledge_store.
 */
export async function deleteGoalsById(goalIds: string[]): Promise<void> {
  if (goalIds.length === 0) {
    return;
  }
  await pool.query('DELETE FROM goals WHERE goal_id = ANY($1::uuid[])', [goalIds]);
}
