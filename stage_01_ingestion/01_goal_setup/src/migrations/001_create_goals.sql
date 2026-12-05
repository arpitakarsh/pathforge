CREATE TABLE IF NOT EXISTS goals (
  goal_id           UUID PRIMARY KEY,
  learner_id        UUID NOT NULL,
  goal              TEXT NOT NULL,
  deadline          DATE NOT NULL,
  daily_study_hours NUMERIC NOT NULL
                    CHECK (daily_study_hours > 0 AND daily_study_hours <= 24),
  created_at        TIMESTAMPTZ NOT NULL
);
