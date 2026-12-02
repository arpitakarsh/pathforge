import { readdirSync, readFileSync } from 'fs';
import { join } from 'path';
import { pool } from '../src/db';

async function main() {
  const migrationsDir = join(__dirname, '..', 'src', 'migrations');
  const migrations = readdirSync(migrationsDir)
    .filter((name) => name.endsWith('.sql'))
    .sort();

  if (migrations.length === 0) {
    console.log('No migration files found');
    return;
  }

  const client = await pool.connect();
  try {
    for (const migration of migrations) {
      const sql = readFileSync(join(migrationsDir, migration), 'utf8');
      await client.query(sql);
      console.log(`Migration ${migration} applied successfully`);
    }
  } catch (err) {
    console.error('Migration failed:', err);
    process.exitCode = 1;
  } finally {
    client.release();
    await pool.end();
  }
}

main();
