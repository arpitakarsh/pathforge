import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  ConceptNodeCreateSchema,
  ConceptNodePartialSchema,
} from '../schemas';
import { conceptsRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(ConceptNodeCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await conceptsRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.source_id) filter.source_id = req.query.source_id as string;
    if (req.query.status) filter.status = req.query.status as any;
    const items = await conceptsRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:concept_id',
  asyncHandler(async (req, res) => {
    const item = await conceptsRepository.findById(req.params.concept_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Concept not found' } });
      return;
    }
    res.json(item);
  })
);

router.patch(
  '/:concept_id',
  validate(ConceptNodePartialSchema, 'body'),
  asyncHandler(async (req, res) => {
    const item = await conceptsRepository.update(req.params.concept_id, req.body);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Concept not found' } });
      return;
    }
    res.json(item);
  })
);

router.delete(
  '/:concept_id',
  asyncHandler(async (req, res) => {
    const deleted = await conceptsRepository.delete(req.params.concept_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Concept not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
