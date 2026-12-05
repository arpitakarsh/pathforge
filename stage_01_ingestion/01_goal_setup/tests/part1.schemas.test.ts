import {
  createGoalSchema,
  goalIdSchema,
  updateGoalSchema,
} from '../src/schemas/goals.schemas';
import { isDeadlineStrictlyAfterTodayUtc, parseUtcCalendarDate, utcToday } from '../src/validation/deadline';

const FIXED_NOW = new Date('2026-12-05T23:30:00.000Z');
const clock = () => new Date(FIXED_NOW.getTime());

const validInput = {
  learner_id: '3f2504e0-4f89-41d3-9a0c-0305e82c3301',
  goal: 'Pass the final exam',
  deadline: '2026-12-06',
  daily_study_hours: 2.5,
};

describe('date validation', () => {
  it('derives today from the clock using UTC', () => {
    expect(utcToday(clock).toISOString()).toBe('2026-12-05T00:00:00.000Z');
  });

  it('accepts a real calendar date', () => {
    expect(parseUtcCalendarDate('2026-12-31')).not.toBeNull();
  });

  it('rejects an impossible calendar date', () => {
    expect(parseUtcCalendarDate('2026-02-30')).toBeNull();
  });

  it('rejects a malformed date', () => {
    expect(parseUtcCalendarDate('06-12-2026')).toBeNull();
  });

  it('requires a deadline strictly after today', () => {
    expect(isDeadlineStrictlyAfterTodayUtc('2026-12-06', clock)).toBe(true);
    expect(isDeadlineStrictlyAfterTodayUtc('2026-12-05', clock)).toBe(false);
    expect(isDeadlineStrictlyAfterTodayUtc('2026-12-04', clock)).toBe(false);
  });
});

describe('createGoalSchema', () => {
  const schema = createGoalSchema(clock);

  it('accepts a valid input', () => {
    expect(schema.parse(validInput)).toEqual(validInput);
  });

  it('trims goal text', () => {
    const parsed = schema.parse({ ...validInput, goal: '  Pass the final exam  ' });
    expect(parsed.goal).toBe('Pass the final exam');
  });

  it('rejects a blank goal', () => {
    expect(schema.safeParse({ ...validInput, goal: '   ' }).success).toBe(false);
  });

  it('rejects a malformed learner UUID', () => {
    expect(schema.safeParse({ ...validInput, learner_id: 'not-a-uuid' }).success).toBe(false);
  });

  it('rejects an impossible calendar date', () => {
    expect(schema.safeParse({ ...validInput, deadline: '2026-02-30' }).success).toBe(false);
  });

  it('rejects a malformed deadline format', () => {
    expect(schema.safeParse({ ...validInput, deadline: '06/12/2026' }).success).toBe(false);
  });

  it('rejects a deadline equal to today', () => {
    expect(schema.safeParse({ ...validInput, deadline: '2026-12-05' }).success).toBe(false);
  });

  it('rejects a deadline in the past', () => {
    expect(schema.safeParse({ ...validInput, deadline: '2026-12-04' }).success).toBe(false);
  });

  it('rejects zero hours', () => {
    expect(schema.safeParse({ ...validInput, daily_study_hours: 0 }).success).toBe(false);
  });

  it('rejects negative hours', () => {
    expect(schema.safeParse({ ...validInput, daily_study_hours: -1 }).success).toBe(false);
  });

  it('rejects hours above 24', () => {
    expect(schema.safeParse({ ...validInput, daily_study_hours: 24.01 }).success).toBe(false);
  });

  it('accepts decimal hours', () => {
    expect(schema.safeParse({ ...validInput, daily_study_hours: 1.5 }).success).toBe(true);
  });

  it('accepts exactly 24 hours', () => {
    expect(schema.safeParse({ ...validInput, daily_study_hours: 24 }).success).toBe(true);
  });
});

describe('updateGoalSchema', () => {
  const schema = updateGoalSchema(clock);

  it('accepts a single allowed field', () => {
    expect(schema.parse({ goal: 'New goal' })).toEqual({ goal: 'New goal' });
  });

  it('accepts all allowed fields', () => {
    const input = { goal: 'New goal', deadline: '2027-01-01', daily_study_hours: 3.5 };
    expect(schema.parse(input)).toEqual(input);
  });

  it('rejects an empty body', () => {
    expect(schema.safeParse({}).success).toBe(false);
  });

  it('rejects unknown fields', () => {
    expect(schema.safeParse({ learner_id: validInput.learner_id }).success).toBe(false);
  });

  it('rejects invalid hours', () => {
    expect(schema.safeParse({ daily_study_hours: 25 }).success).toBe(false);
  });

  it('rejects a deadline that is not after today', () => {
    expect(schema.safeParse({ deadline: '2026-12-05' }).success).toBe(false);
  });
});

describe('goalIdSchema', () => {
  it('accepts a valid UUID', () => {
    expect(goalIdSchema.safeParse(validInput.learner_id).success).toBe(true);
  });

  it('rejects a malformed UUID', () => {
    expect(goalIdSchema.safeParse('123').success).toBe(false);
  });
});
