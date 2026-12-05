import express, { Express } from 'express';
import { errorHandler, notFoundHandler } from './middleware/errorHandler';
import { createGoalsRouter } from './routes/goals.routes';

export interface CreateAppOptions {
  clock?: () => Date;
}

export function createApp(options: CreateAppOptions = {}): Express {
  const clock = options.clock ?? (() => new Date());
  const app = express();

  app.use(express.json());
  app.use('/api/v1', createGoalsRouter(clock));
  app.use(notFoundHandler);
  app.use(errorHandler);

  return app;
}
