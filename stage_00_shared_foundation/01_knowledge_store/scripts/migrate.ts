import { readFileSync } from 'fs';
import { join } from 'path';
import { pool } from '../src/db';

async function main() {
  const sqlPath = join(__dirname, '..', 'src', 'migrations', '001_initial.sql');
  const sql = readFileSync(sqlPath, 'utf8');
  const client = await pool.connect();
  try {
    await client.query(sql);
    console.log('Migration 001_initial applied successfully');
  } catch (err) {
    console.error('Migration failed:', err);
    process.exit(1);
  } finally {
    client.release();
    await pool.end();
  }
}

main();
