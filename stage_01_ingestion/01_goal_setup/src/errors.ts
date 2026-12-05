export class AppError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = new.target.name;
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export class ValidationError extends AppError {
  constructor(message = 'Validation failed', details?: unknown) {
    super(400, 'VALIDATION_ERROR', message, details);
  }
}

export class GoalNotFoundError extends AppError {
  constructor() {
    super(404, 'GOAL_NOT_FOUND', 'Goal not found');
  }
}

export class RouteNotFoundError extends AppError {
  constructor() {
    super(404, 'NOT_FOUND', 'Route not found');
  }
}
