import { Router } from 'express';
import filesRouter from './files';
import chunksRouter from './chunks';
import conceptsRouter from './concepts';
import edgesRouter from './edges';
import questionsRouter from './questions';
import profileRouter from './profile';
import plansRouter from './plans';
import sessionsRouter from './sessions';

const router = Router();

router.use('/files', filesRouter);
router.use('/chunks', chunksRouter);
router.use('/concepts', conceptsRouter);
router.use('/edges', edgesRouter);
router.use('/questions', questionsRouter);
router.use('/profile', profileRouter);
router.use('/plans', plansRouter);
router.use('/sessions', sessionsRouter);

export default router;
