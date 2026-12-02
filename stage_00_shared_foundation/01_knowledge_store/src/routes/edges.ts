import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  PrerequisiteEdgeCreateSchema,
} from '../schemas';
import { edgesRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(PrerequisiteEdgeCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await edgesRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.concept_id) filter.concept_id = req.query.concept_id as string;
    const items = await edgesRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:edge_id',
  asyncHandler(async (req, res) => {
    const item = await edgesRepository.findById(req.params.edge_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Edge not found' } });
      return;
    }
    res.json(item);
  })
);

router.delete(
  '/:edge_id',
  asyncHandler(async (req, res) => {
    const deleted = await edgesRepository.delete(req.params.edge_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Edge not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
