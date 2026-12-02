"""Pydantic v2 data schemas for the LLM task layer.

These schemas are versioned (v1) and shared so a thin HTTP/JSON wrapper for
TypeScript consumers can reuse them unchanged.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field

TaskType = Literal[
    "concept_extraction",
    "question_generation",
    "rubric_evaluation",
    "grounded_tutoring",
    "practice_grading",
    "custom",
]


class LLMModelConfig(BaseModel):
    """Configuration for routing to an LLM provider/model."""

    provider: str = Field(default="openai")
    model_name: str
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=1)
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=3, ge=0, le=10)


class Citation(BaseModel):
    """A source citation required in grounded responses."""

    chunk_id: str
    page_number: int = Field(ge=1)
    quote: Optional[str] = None


class PromptTemplate(BaseModel):
    """A versioned prompt template with typed input variables."""

    template_id: str
    task_type: TaskType
    system_prompt: str
    user_template: str
    input_variables: list[str] = Field(default_factory=list)
    version: str = Field(default="1")


class GroundingRequirement(BaseModel):
    """Rules enforcing that grounded responses cite real chunks/pages."""

    required: bool = Field(default=False)
    required_chunk_ids: list[str] = Field(default_factory=list)
    require_page_citations: bool = Field(default=True)


class StructuredOutputResult(BaseModel):
    """Result of a structured-output LLM task run."""

    task_type: TaskType
    template_id: str
    raw_completion: str
    parsed: dict
    validation_errors: list[str] = Field(default_factory=list)
    retry_count: int = Field(default=0)
    model_used: str
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool = Field(default=False)
