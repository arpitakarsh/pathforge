import { Pool } from 'pg';
import { getDatabaseUrl } from './config';

export const pool = new Pool({ connectionString: getDatabaseUrl() });
