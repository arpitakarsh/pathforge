import { z } from 'zod';
import { isDeadlineStrictlyAfterTodayUtc, parseUtcCalendarDate } from '../validation/deadline';

const deadlineSchema = (clock: () => Date) =>
  z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/, 'deadline must use the YYYY-MM-DD format')
    .refine((value) => parseUtcCalendarDate(value) !== null, {
      message: 'deadline must be a real calendar date',
    })
    .refine((value) => isDeadlineStrictlyAfterTodayUtc(value, clock), {
      message: 'deadline must be strictly after today',
    });

const goalTextSchema = z.string().trim().min(1, 'goal must not be empty');

const dailyStudyHoursSchema = z
  .number()
  .positive('daily_study_hours must be greater than 0')
  .max(24, 'daily_study_hours must be at most 24');

export const goalIdSchema = z.string().uuid('goal_id must be a valid UUID');

export function createGoalSchema(clock: () => Date) {
  return z
    .object({
      learner_id: z.string().uuid('learner_id must be a valid UUID'),
      goal: goalTextSchema,
      deadline: deadlineSchema(clock),
      daily_study_hours: dailyStudyHoursSchema,
    })
    .strict();
}

export function updateGoalSchema(clock: () => Date) {
  return z
    .object({
      goal: goalTextSchema.optional(),
      deadline: deadlineSchema(clock).optional(),
      daily_study_hours: dailyStudyHoursSchema.optional(),
    })
    .strict()
    .refine((value) => Object.keys(value).length > 0, {
      message: 'at least one of goal, deadline or daily_study_hours is required',
    });
}
