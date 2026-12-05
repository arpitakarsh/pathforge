export interface CreateGoalInput {
  learner_id: string;
  goal: string;
  deadline: string;
  daily_study_hours: number;
}

export interface UpdateGoalInput {
  goal?: string;
  deadline?: string;
  daily_study_hours?: number;
}

export interface GoalMetadata {
  goal_id: string;
  learner_id: string;
  goal: string;
  deadline: string;
  daily_study_hours: number;
  created_at: string;
}

export interface ApiError {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}
