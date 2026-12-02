import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import { errorHandler } from '../src/middleware/errorHandler';
import apiRouter from '../src/routes';

export function createApp() {
  const app = express();

  app.use(helmet());
  app.use(cors());
  app.use(express.json());

  app.use('/api/v1', apiRouter);

  // 404 for unknown routes
  app.use((_req, res) => {
    res.status(404).json({
      error: {
        code: 'NOT_FOUND',
        message: 'Route not found',
      },
    });
  });

  // Centralized error handler (must be last)
  app.use(errorHandler);

  return app;
}
