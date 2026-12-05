import { Router } from 'express';
import { GoalNotFoundError, ValidationError } from '../errors';
import { asyncHandler } from '../middleware/asyncHandler';
import * as goalsRepository from '../repositories/goals.repository';
import { createGoalSchema, goalIdSchema, updateGoalSchema } from '../schemas/goals.schemas';
import { CreateGoalInput } from '../types';

export function createGoalsRouter(clock: () => Date): Router {
  const router = Router();

  router.post(
    '/goals',
    asyncHandler(async (req, res) => {
      const parsed = createGoalSchema(clock).safeParse(req.body);
      if (!parsed.success) {
        throw new ValidationError('Invalid goal input', parsed.error.issues);
      }

      const goal = await goalsRepository.create(parsed.data, clock);
      res
        .status(201)
        .location(`/api/v1/goals/${goal.goal_id}`)
        .json(goal);
    }),
  );

  router.get(
    '/goals/:goal_id',
    asyncHandler(async (req, res) => {
      const parsedGoalId = goalIdSchema.safeParse(req.params.goal_id);
      if (!parsedGoalId.success) {
        throw new ValidationError('Invalid goal_id', parsedGoalId.error.issues);
      }

      const goal = await goalsRepository.findById(parsedGoalId.data);
      if (goal === null) {
        throw new GoalNotFoundError();
      }

      res.status(200).json(goal);
    }),
  );

  router.patch(
    '/goals/:goal_id',
    asyncHandler(async (req, res) => {
      const parsedGoalId = goalIdSchema.safeParse(req.params.goal_id);
      if (!parsedGoalId.success) {
        throw new ValidationError('Invalid goal_id', parsedGoalId.error.issues);
      }

      const parsedChanges = updateGoalSchema(clock).safeParse(req.body ?? {});
      if (!parsedChanges.success) {
        throw new ValidationError('Invalid goal update', parsedChanges.error.issues);
      }

      const existing = await goalsRepository.findById(parsedGoalId.data);
      if (existing === null) {
        throw new GoalNotFoundError();
      }

      const merged: CreateGoalInput = {
        learner_id: existing.learner_id,
        goal: parsedChanges.data.goal ?? existing.goal,
        deadline: parsedChanges.data.deadline ?? existing.deadline,
        daily_study_hours:
          parsedChanges.data.daily_study_hours ?? existing.daily_study_hours,
      };

      const parsedMerged = createGoalSchema(clock).safeParse(merged);
      if (!parsedMerged.success) {
        throw new ValidationError('Invalid goal update', parsedMerged.error.issues);
      }

      const updated = await goalsRepository.update(
        parsedGoalId.data,
        parsedChanges.data,
        clock,
      );
      if (updated === null) {
        throw new GoalNotFoundError();
      }

      res.status(200).json(updated);
    }),
  );

  return router;
}
