import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  KnowledgeProfileUpsertSchema,
  KnowledgeProfilePartialSchema,
} from '../schemas';
import { profileRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(KnowledgeProfileUpsertSchema, 'body'),
  asyncHandler(async (req, res) => {
    const upserted = await profileRepository.upsert(req.body);
    res.status(201).json(upserted);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.learner_id) filter.learner_id = req.query.learner_id as string;
    const items = await profileRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:learner_id/:concept_id',
  asyncHandler(async (req, res) => {
    const item = await profileRepository.findByLearnerAndConcept(
      req.params.learner_id,
      req.params.concept_id
    );
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Profile not found' } });
      return;
    }
    res.json(item);
  })
);

router.patch(
  '/:learner_id/:concept_id',
  validate(KnowledgeProfilePartialSchema, 'body'),
  asyncHandler(async (req, res) => {
    const item = await profileRepository.update(
      req.params.learner_id,
      req.params.concept_id,
      req.body
    );
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Profile not found' } });
      return;
    }
    res.json(item);
  })
);

export default router;
