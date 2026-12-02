import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  StudyPlanCreateSchema,
  StudyPlanPartialSchema,
} from '../schemas';
import { plansRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(StudyPlanCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await plansRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.learner_id) filter.learner_id = req.query.learner_id as string;
    if (req.query.status) filter.status = req.query.status as string;
    const items = await plansRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:plan_id',
  asyncHandler(async (req, res) => {
    const item = await plansRepository.findById(req.params.plan_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Plan not found' } });
      return;
    }
    res.json(item);
  })
);

router.patch(
  '/:plan_id',
  validate(StudyPlanPartialSchema, 'body'),
  asyncHandler(async (req, res) => {
    const item = await plansRepository.update(req.params.plan_id, req.body);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Plan not found' } });
      return;
    }
    res.json(item);
  })
);

router.delete(
  '/:plan_id',
  asyncHandler(async (req, res) => {
    const deleted = await plansRepository.delete(req.params.plan_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Plan not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
