import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  DailySessionLogCreateSchema,
} from '../schemas';
import { sessionsRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(DailySessionLogCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await sessionsRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.learner_id) filter.learner_id = req.query.learner_id as string;
    if (req.query.date) filter.date = req.query.date as string;
    const items = await sessionsRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:session_id',
  asyncHandler(async (req, res) => {
    const item = await sessionsRepository.findById(req.params.session_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Session not found' } });
      return;
    }
    res.json(item);
  })
);

export default router;
