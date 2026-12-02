import { Router } from 'express';
import { validate, asyncHandler } from '../middleware/validation';
import {
  SourceChunkCreateSchema,
  SourceChunkSchema,
} from '../schemas';
import { chunksRepository } from '../repositories';

const router = Router();

router.post(
  '/',
  validate(SourceChunkCreateSchema, 'body'),
  asyncHandler(async (req, res) => {
    const created = await chunksRepository.create(req.body);
    res.status(201).json(created);
  })
);

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const filter: any = {};
    if (req.query.source_id) filter.source_id = req.query.source_id as string;
    if (req.query.page_number !== undefined)
      filter.page_number = Number(req.query.page_number);
    const items = await chunksRepository.findAll(filter);
    res.json(items);
  })
);

// /search must come before /:chunk_id so Express does not treat "search" as a chunk_id
router.get(
  '/search',
  asyncHandler(async (req, res) => {
    const top_k = req.query.top_k ? Number(req.query.top_k) : 10;
    const source_id = req.query.source_id as string | undefined;

    let embedding: number[] | undefined;
    if (req.query.embedding) {
      embedding = String(req.query.embedding)
        .split(',')
        .map(Number)
        .filter((n) => !isNaN(n));
    } else if (req.query.q) {
      // Text query provided without an embedding vector. The knowledge store
      // does not embed text (that is the LLM task layer's responsibility).
      res.status(400).json({
        error: {
          code: 'VALIDATION_ERROR',
          message: 'Vector search requires an embedding parameter; text embedding is handled by the LLM task layer',
        },
      });
      return;
    } else {
      res.status(400).json({
        error: {
          code: 'VALIDATION_ERROR',
          message: 'embedding parameter is required for vector search',
        },
      });
      return;
    }

    const items = await chunksRepository.search(embedding, { top_k, source_id });
    res.json(items);
  })
);

router.delete(
  '/:chunk_id',
  asyncHandler(async (req, res) => {
    const deleted = await chunksRepository.delete(req.params.chunk_id);
    if (!deleted) {
      res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Chunk not found' } });
      return;
    }
    res.json({ ok: true });
  })
);

export default router;
