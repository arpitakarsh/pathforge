"""High-level task adapters over :func:`llm_task_layer.runner.run_structured_task`.

Each adapter wires the correct template, task type, output schema, and (where
relevant) grounding requirement. They are thin wrappers; all the heavy lifting
(lifecycle, validation, retry, grounding) lives in the runner.
"""

from typing import Optional

from pydantic import BaseModel, Field

from .errors import LLMTaskError
from .llm_factory import LLMProvider
from .models import GroundingRequirement
from .runner import run_structured_task
from .settings import LLMSettings, TASK_ROUTE_MAP


# ---------------------------------------------------------------------------
# Output schemas per task type
# ---------------------------------------------------------------------------

class ConceptOutput(BaseModel):
    name: str
    definition: str
    difficulty: float = Field(ge=0, le=1)


class ConceptsOutput(BaseModel):
    concepts: list[ConceptOutput]


class QuestionOutput(BaseModel):
    question_text: str
    answer_text: str
    rubric: list[dict] = Field(default_factory=list)
    difficulty: float = Field(ge=0, le=1)
    tags: list[str] = Field(default_factory=list)


class QuestionsOutput(BaseModel):
    questions: list[QuestionOutput]


class RubricOutput(BaseModel):
    score: float = Field(ge=0, le=1)
    feedback: str
    misconceptions: list[str] = Field(default_factory=list)


class TutoringOutput(BaseModel):
    explanation: str
    citations: list[dict] = Field(default_factory=list)


class GradingOutput(BaseModel):
    score: float = Field(ge=0, le=1)
    feedback: str
    correct: bool


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------


def extract_concepts(
    chunks: str,
    settings: LLMSettings,
    llm: Optional[LLMProvider] = None,
    available_chunks: Optional[dict[str, dict]] = None,
) -> dict:
    """Extract atomic concepts and definitions from source chunks."""
    return _run(
        task_type="concept_extraction",
        template_id="concept_extraction",
        variables={"chunks": chunks},
        output_schema=ConceptsOutput,
        settings=settings,
        llm=llm,
        available_chunks=available_chunks,
    )


def generate_questions(
    concepts: str,
    settings: LLMSettings,
    llm: Optional[LLMProvider] = None,
    available_chunks: Optional[dict[str, dict]] = None,
) -> dict:
    """Generate assessment questions from concepts."""
    return _run(
        task_type="question_generation",
        template_id="question_generation",
        variables={"concepts": concepts},
        output_schema=QuestionsOutput,
        settings=settings,
        llm=llm,
        available_chunks=available_chunks,
    )


def evaluate_rubric(
    question: str,
    answer: str,
    rubric: str,
    settings: LLMSettings,
    llm: Optional[LLMProvider] = None,
) -> dict:
    """Evaluate a learner answer against a rubric."""
    return _run(
        task_type="rubric_evaluation",
        template_id="rubric_evaluation",
        variables={"question": question, "answer": answer, "rubric": rubric},
        output_schema=RubricOutput,
        settings=settings,
        llm=llm,
    )


def grounded_tutoring(
    question: str,
    chunks: str,
    settings: LLMSettings,
    llm: Optional[LLMProvider] = None,
    available_chunks: Optional[dict[str, dict]] = None,
    required_chunk_ids: Optional[list[str]] = None,
) -> dict:
    """Provide a source-grounded tutoring explanation (grounding required)."""
    grounding = GroundingRequirement(
        required=True,
        required_chunk_ids=required_chunk_ids or [],
        require_page_citations=True,
    )
    return _run(
        task_type="grounded_tutoring",
        template_id="grounded_tutoring",
        variables={"question": question, "chunks": chunks},
        output_schema=TutoringOutput,
        settings=settings,
        llm=llm,
        grounding=grounding,
        available_chunks=available_chunks,
    )


def grade_practice(
    question: str,
    answer: str,
    rubric: str,
    settings: LLMSettings,
    llm: Optional[LLMProvider] = None,
) -> dict:
    """Grade a practice answer against a rubric."""
    return _run(
        task_type="practice_grading",
        template_id="practice_grading",
        variables={"question": question, "answer": answer, "rubric": rubric},
        output_schema=GradingOutput,
        settings=settings,
        llm=llm,
    )


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------


def _run(
    *,
    task_type: str,
    template_id: str,
    variables: dict[str, str],
    output_schema: type[BaseModel],
    settings: LLMSettings,
    llm: Optional[LLMProvider],
    grounding: Optional[GroundingRequirement] = None,
    available_chunks: Optional[dict[str, dict]] = None,
) -> dict:
    from .models import TaskType

    result = run_structured_task(
        task_type=task_type,  # type: ignore[arg-type]
        template_id=template_id,
        variables=variables,
        output_schema=output_schema,
        grounding=grounding,
        settings=settings,
        llm=llm,
        available_chunks=available_chunks,
    )
    if not result.grounded and grounding is not None and grounding.required:
        raise LLMTaskError(
            f"Task {task_type!r} returned an ungrounded response and grounding "
            "was required."
        )
    return result.parsed
