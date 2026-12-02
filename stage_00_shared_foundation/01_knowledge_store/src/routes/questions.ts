import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  QuestionBankItemCreateSchema,
  QuestionBankItemPartialSchema,
} from '../schemas';
import { questionsRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(QuestionBankItemCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await questionsRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.concept_id) filter.concept_id = req.query.concept_id as string;
    if (req.query.tags) filter.tags = String(req.query.tags).split(',');
    const items = await questionsRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:question_id',
  asyncHandler(async (req, res) => {
    const item = await questionsRepository.findById(req.params.question_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Question not found' } });
      return;
    }
    res.json(item);
  })
);

router.patch(
  '/:question_id',
  validate(QuestionBankItemPartialSchema, 'body'),
  asyncHandler(async (req, res) => {
    const item = await questionsRepository.update(req.params.question_id, req.body);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Question not found' } });
      return;
    }
    res.json(item);
  })
);

router.delete(
  '/:question_id',
  asyncHandler(async (req, res) => {
    const deleted = await questionsRepository.delete(req.params.question_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Question not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
