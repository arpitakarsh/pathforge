import { Request, Response, NextFunction } from 'express';
import { KnowledgeStoreError } from '../errors';

export function errorHandler(
  err: KnowledgeStoreError | Error,
  _req: Request,
  res: Response,
  _next: NextFunction
): void {
  // Typed domain errors -> mapped HTTP status
  if (err instanceof KnowledgeStoreError) {
    res.status(err.statusCode).json({
      error: {
        code: err.code,
        message: err.message,
      },
    });
    return;
  }

  // PostgreSQL unique violation (23505) -> 409
  if ((err as any)?.code === '23505') {
    res.status(409).json({
      error: {
        code: 'CONFLICT',
        message: 'Duplicate key or constraint violation',
      },
    });
    return;
  }

  // PostgreSQL foreign key violation (23503) -> 400/409
  if ((err as any)?.code === '23503') {
    res.status(400).json({
      error: {
        code: 'FOREIGN_KEY_VIOLATION',
        message: 'Referenced record does not exist',
      },
    });
    return;
  }

  // Unexpected -> 500, no stack trace leaked
  res.status(500).json({
    error: {
      code: 'INTERNAL_ERROR',
      message: 'An unexpected error occurred',
    },
  });
}
