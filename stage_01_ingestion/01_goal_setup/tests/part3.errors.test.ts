import request from 'supertest';
import { createApp } from '../src/app';
import * as goalsRepository from '../src/repositories/goals.repository';
import { deleteGoalsById, pool, prepareDatabase } from './helpers/testDb';

const FIXED_NOW = new Date('2026-12-05T12:00:00.000Z');
const clock = () => new Date(FIXED_NOW.getTime());
const app = createApp({ clock });

const validInput = {
  learner_id: '3f2504e0-4f89-41d3-9a0c-0305e82c3301',
  goal: 'Pass the final exam',
  deadline: '2026-12-31',
  daily_study_hours: 2,
};

const createdGoalIds: string[] = [];

beforeAll(async () => {
  await prepareDatabase();
});

afterEach(async () => {
  jest.restoreAllMocks();
  await deleteGoalsById(createdGoalIds.splice(0));
});

afterAll(async () => {
  await pool.end();
});

describe('error responses', () => {
  it('returns the 400 VALIDATION_ERROR shape', async () => {
    const response = await request(app)
      .post('/api/v1/goals')
      .send({ ...validInput, daily_study_hours: 0 });

    expect(response.status).toBe(400);
    expect(response.body).toEqual({
      error: {
        code: 'VALIDATION_ERROR',
        message: expect.any(String),
        details: expect.anything(),
      },
    });
    expect(response.body.error.stack).toBeUndefined();
  });

  it('returns the 404 GOAL_NOT_FOUND shape', async () => {
    const response = await request(app).get(
      '/api/v1/goals/00000000-0000-4000-8000-000000000000',
    );

    expect(response.status).toBe(404);
    expect(response.body).toEqual({
      error: {
        code: 'GOAL_NOT_FOUND',
        message: 'Goal not found',
      },
    });
  });

  it('returns 404 for an unknown route', async () => {
    const response = await request(app).get('/api/v1/unknown');

    expect(response.status).toBe(404);
    expect(response.body).toEqual({
      error: {
        code: 'NOT_FOUND',
        message: 'Route not found',
      },
    });
  });

  it('returns the 500 INTERNAL_ERROR shape without a stack trace', async () => {
    jest
      .spyOn(goalsRepository, 'create')
      .mockRejectedValueOnce(new Error('unexpected database failure'));

    const response = await request(app).post('/api/v1/goals').send(validInput);

    expect(response.status).toBe(500);
    expect(response.body).toEqual({
      error: {
        code: 'INTERNAL_ERROR',
        message: 'Internal server error',
      },
    });
    expect(response.body.error.stack).toBeUndefined();
    expect(JSON.stringify(response.body)).not.toContain('unexpected database failure');
    expect(JSON.stringify(response.body)).not.toContain('at ');
  });
});

describe('end to end', () => {
  it('returns the same goal metadata after POST and GET', async () => {
    const created = await request(app).post('/api/v1/goals').send(validInput);
    expect(created.status).toBe(201);
    createdGoalIds.push(created.body.goal_id);

    const fetched = await request(app).get(`/api/v1/goals/${created.body.goal_id}`);

    expect(fetched.status).toBe(200);
    expect(fetched.body).toEqual(created.body);
    expect(fetched.body).toMatchObject({
      learner_id: validInput.learner_id,
      goal: validInput.goal,
      deadline: validInput.deadline,
      daily_study_hours: 2,
      created_at: FIXED_NOW.toISOString(),
    });
  });
});
