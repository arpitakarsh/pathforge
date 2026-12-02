import { Router } from 'express';
import { z } from 'zod';
import {
  validate,
  asyncHandler,
} from '../middleware/validation';
import {
  FileMetadataCreateSchema,
  FileMetadataPartialSchema,
} from '../schemas';
import { filesRepository } from '../repositories';

const FileIdParamsSchema = z.object({
  file_id: z.string().uuid('Invalid file UUID'),
});

const router = Router();

router.post(
  '/',
  validate(FileMetadataCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await filesRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter = req.query.status
      ? { status: req.query.status as any }
      : undefined;
    const items = await filesRepository.findAll(filter);
    res.json(items);
  })
);

router.get(
  '/:file_id',
  validate(FileIdParamsSchema, 'params'),
  asyncHandler(async (req, res) => {
    const item = await filesRepository.findById(req.params.file_id);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'File not found' } });
      return;
    }
    res.json(item);
  })
);

router.patch(
  '/:file_id',
  validate(FileMetadataPartialSchema, 'body'),
  asyncHandler(async (req, res) => {
    const item = await filesRepository.update(req.params.file_id, req.body);
    if (!item) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'File not found' } });
      return;
    }
    res.json(item);
  })
);

router.delete(
  '/:file_id',
  asyncHandler(async (req, res) => {
    const deleted = await filesRepository.delete(req.params.file_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'File not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
