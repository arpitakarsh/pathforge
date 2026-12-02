import { pool } from '../db';
import { FileMetadata, FileStatus, DocRole } from '../types';
import { NotFoundError } from '../errors';

const COLUMNS =
  'file_id, original_name, storage_path, content_hash, doc_role, mime_type, size_bytes, uploaded_at, status';

function rowToFile(row: any): FileMetadata {
  return {
    file_id: row.file_id,
    original_name: row.original_name,
    storage_path: row.storage_path,
    content_hash: row.content_hash ?? null,
    doc_role: (row.doc_role as DocRole) ?? null,
    mime_type: row.mime_type,
    size_bytes: Number(row.size_bytes),
    uploaded_at: row.uploaded_at.toISOString(),
    status: row.status as FileStatus,
  };
}

export const filesRepository = {
  async create(data: {
    original_name: string;
    storage_path: string;
    content_hash?: string | null;
    doc_role?: DocRole | null;
    mime_type: string;
    size_bytes: number;
    status?: FileStatus;
  }): Promise<FileMetadata> {
    const {
      original_name,
      storage_path,
      content_hash = null,
      doc_role = null,
      mime_type,
      size_bytes,
      status = 'uploaded',
    } = data;
    const result = await pool.query(
      `INSERT INTO files (original_name, storage_path, content_hash, doc_role, mime_type, size_bytes, status)
       VALUES ($1, $2, $3, $4, $5, $6, $7)
       RETURNING ${COLUMNS}`,
      [original_name, storage_path, content_hash, doc_role, mime_type, size_bytes, status]
    );
    return rowToFile(result.rows[0]);
  },

  async findAll(filter?: { status?: FileStatus }): Promise<FileMetadata[]> {
    let query = `SELECT ${COLUMNS} FROM files`;
    const params: any[] = [];
    if (filter?.status) {
      query += ` WHERE status = $${params.length + 1}`;
      params.push(filter.status);
    }
    query += ' ORDER BY uploaded_at DESC';
    const result = await pool.query(query, params);
    return result.rows.map(rowToFile);
  },

  async findById(file_id: string): Promise<FileMetadata | null> {
    const result = await pool.query(
      `SELECT ${COLUMNS} FROM files WHERE file_id = $1`,
      [file_id]
    );
    if (result.rows.length === 0) return null;
    return rowToFile(result.rows[0]);
  },

  async update(
    file_id: string,
    data: Partial<{
      original_name: string;
      storage_path: string;
      content_hash: string | null;
      doc_role: DocRole | null;
      mime_type: string;
      size_bytes: number;
      status: FileStatus;
    }>
  ): Promise<FileMetadata | null> {
    const fields: string[] = [];
    const params: any[] = [];
    let paramIndex = 1;
    for (const [key, value] of Object.entries(data)) {
      if (value !== undefined) {
        fields.push(`${key} = $${paramIndex}`);
        params.push(value);
        paramIndex++;
      }
    }
    if (fields.length === 0) return this.findById(file_id);
    params.push(file_id);
    const result = await pool.query(
      `UPDATE files SET ${fields.join(', ')} WHERE file_id = $${paramIndex} RETURNING ${COLUMNS}`,
      params
    );
    if (result.rows.length === 0) return null;
    return rowToFile(result.rows[0]);
  },

  async delete(file_id: string): Promise<boolean> {
    const result = await pool.query(`DELETE FROM files WHERE file_id = $1`, [file_id]);
    return (result.rowCount ?? 0) > 0;
  },
};
