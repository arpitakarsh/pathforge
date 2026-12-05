import request from 'supertest';
import { createApp } from '../src/app';
import { deleteGoalsById, pool, prepareDatabase } from './helpers/testDb';

const FIXED_NOW = new Date('2026-12-05T12:00:00.000Z');
const clock = () => new Date(FIXED_NOW.getTime());
const app = createApp({ clock });

const validInput = {
  learner_id: '3f2504e0-4f89-41d3-9a0c-0305e82c3301',
  goal: 'Pass the final exam',
  deadline: '2026-12-31',
  daily_study_hours: 2.5,
};

const createdGoalIds: string[] = [];

async function createGoal(overrides: Partial<typeof validInput> = {}) {
  const response = await request(app)
    .post('/api/v1/goals')
    .send({ ...validInput, ...overrides });
  if (response.status === 201) {
    createdGoalIds.push(response.body.goal_id);
  }
  return response;
}

beforeAll(async () => {
  await prepareDatabase();
});

afterEach(async () => {
  await deleteGoalsById(createdGoalIds.splice(0));
});

afterAll(async () => {
  await pool.end();
});

describe('POST /api/v1/goals', () => {
  it('creates a goal and returns 201 with GoalMetadata and a Location header', async () => {
    const response = await createGoal();

    expect(response.status).toBe(201);
    expect(response.headers.location).toBe(`/api/v1/goals/${response.body.goal_id}`);
    expect(response.body).toEqual({
      goal_id: expect.any(String),
      learner_id: validInput.learner_id,
      goal: validInput.goal,
      deadline: validInput.deadline,
      daily_study_hours: 2.5,
      created_at: FIXED_NOW.toISOString(),
    });
    expect(typeof response.body.daily_study_hours).toBe('number');
    expect(typeof response.body.deadline).toBe('string');
  });

  it('preserves decimal daily study hours', async () => {
    const response = await createGoal({ daily_study_hours: 1.5 });

    expect(response.status).toBe(201);
    expect(response.body.daily_study_hours).toBe(1.5);
  });

  it('rejects invalid input with 400 VALIDATION_ERROR', async () => {
    const response = await request(app)
      .post('/api/v1/goals')
      .send({ ...validInput, goal: '   ' });

    expect(response.status).toBe(400);
    expect(response.body.error.code).toBe('VALIDATION_ERROR');
  });
});

describe('GET /api/v1/goals/:goal_id', () => {
  it('returns the created goal', async () => {
    const created = await createGoal();
    const response = await request(app).get(`/api/v1/goals/${created.body.goal_id}`);

    expect(response.status).toBe(200);
    expect(response.body).toEqual(created.body);
  });

  it('returns 400 VALIDATION_ERROR for an invalid UUID', async () => {
    const response = await request(app).get('/api/v1/goals/not-a-uuid');

    expect(response.status).toBe(400);
    expect(response.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 404 GOAL_NOT_FOUND when the goal is missing', async () => {
    const response = await request(app).get(
      '/api/v1/goals/00000000-0000-4000-8000-000000000000',
    );

    expect(response.status).toBe(404);
    expect(response.body.error.code).toBe('GOAL_NOT_FOUND');
  });
});

describe('PATCH /api/v1/goals/:goal_id', () => {
  it('updates all allowed fields', async () => {
    const created = await createGoal();

    const response = await request(app)
      .patch(`/api/v1/goals/${created.body.goal_id}`)
      .send({
        goal: 'Pass with distinction',
        deadline: '2027-01-15',
        daily_study_hours: 3.5,
      });

    expect(response.status).toBe(200);
    expect(response.body).toMatchObject({
      goal_id: created.body.goal_id,
      learner_id: validInput.learner_id,
      goal: 'Pass with distinction',
      deadline: '2027-01-15',
      daily_study_hours: 3.5,
      created_at: FIXED_NOW.toISOString(),
    });
  });

  it('updates a single field and preserves the others', async () => {
    const created = await createGoal();

    const response = await request(app)
      .patch(`/api/v1/goals/${created.body.goal_id}`)
      .send({ goal: 'Updated goal' });

    expect(response.status).toBe(200);
    expect(response.body).toMatchObject({
      goal: 'Updated goal',
      deadline: validInput.deadline,
      daily_study_hours: validInput.daily_study_hours,
    });
  });

  it('returns 400 VALIDATION_ERROR for an empty body', async () => {
    const created = await createGoal();

    const response = await request(app)
      .patch(`/api/v1/goals/${created.body.goal_id}`)
      .send({});

    expect(response.status).toBe(400);
    expect(response.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 400 VALIDATION_ERROR for a field that is not patchable', async () => {
    const created = await createGoal();

    const response = await request(app)
      .patch(`/api/v1/goals/${created.body.goal_id}`)
      .send({ learner_id: '00000000-0000-4000-8000-000000000000' });

    expect(response.status).toBe(400);
    expect(response.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 400 VALIDATION_ERROR for an invalid UUID', async () => {
    const response = await request(app)
      .patch('/api/v1/goals/not-a-uuid')
      .send({ goal: 'Updated goal' });

    expect(response.status).toBe(400);
    expect(response.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 404 GOAL_NOT_FOUND when the goal is missing', async () => {
    const response = await request(app)
      .patch('/api/v1/goals/00000000-0000-4000-8000-000000000000')
      .send({ goal: 'Updated goal' });

    expect(response.status).toBe(404);
    expect(response.body.error.code).toBe('GOAL_NOT_FOUND');
  });
});
