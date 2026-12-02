import { Pool, PoolClient } from 'pg';
import { DATABASE_URL } from './config';

export const pool = new Pool({
  connectionString: DATABASE_URL,
});

export async function healthCheck(): Promise<void> {
  const client: PoolClient = await pool.connect();
  try {
    await client.query('SELECT 1');
  } finally {
    client.release();
  }
}

export { PoolClient };
