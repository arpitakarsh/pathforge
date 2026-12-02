import { healthCheck, pool } from '../src/db';

describe('database connection', () => {
  it('health check succeeds against real PostgreSQL', async () => {
    await expect(healthCheck()).resolves.not.toThrow();
  });

  it('pool is defined', () => {
    expect(pool).toBeDefined();
  });

  afterAll(async () => {
    await pool.end();
  });
});
