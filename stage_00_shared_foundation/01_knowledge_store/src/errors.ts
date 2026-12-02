export class KnowledgeStoreError extends Error {
  readonly code: string;
  readonly statusCode: number;

  constructor(code: string, message: string, statusCode: number = 500) {
    super(message);
    this.name = 'KnowledgeStoreError';
    this.code = code;
    this.statusCode = statusCode;
  }
}

export class NotFoundError extends KnowledgeStoreError {
  constructor(message: string) {
    super('NOT_FOUND', message, 404);
  }
}

export class ConflictError extends KnowledgeStoreError {
  constructor(message: string) {
    super('CONFLICT', message, 409);
  }
}

export class ValidationError extends KnowledgeStoreError {
  constructor(message: string) {
    super('VALIDATION_ERROR', message, 400);
  }
}
