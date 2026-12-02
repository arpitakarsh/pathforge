"""stage_00_shared_foundation/03_llm_task_layer

LLM task execution layer for PATHFORGE. Owns every LLM interaction: structured-output
task runners with schema validation and retry, prompt templates, model routing, and
grounding guardrails.

Providers are switchable via a single setting (``LLM_PROVIDER``) through the
provider factory (:mod:`llm_task_layer.llm_factory`). The runner, prompts, and
guardrails depend only on the provider-neutral :class:`llm_factory.LLMProvider`
interface, never on a concrete provider class.

Public API:
- errors: typed domain errors
- settings: LLMSettings, load_settings, TASK_ROUTE_MAP
- factory: LLMProvider, LangChainAdapter, FakeLLM, get_llm_provider
- prompts: register_template, get_template, render_prompt
- runner: run_structured_task
- guardrails: validate_grounding
- tasks: extract_concepts, generate_questions, evaluate_rubric,
         grounded_tutoring, grade_practice
"""

from .errors import (
    LLMTaskError,
    ConfigurationError,
    ProviderError,
    MalformedOutputError,
    ValidationError,
    GroundingError,
    RetryExhaustedError,
    NotFoundError,
    SettingsError,
)
from .llm_factory import FakeLLM, LLMProvider, LangChainAdapter, get_llm_provider
from .models import (
    TaskType,
    LLMModelConfig,
    Citation,
    PromptTemplate,
    GroundingRequirement,
    StructuredOutputResult,
)
from .guardrails import validate_grounding
from .runner import run_structured_task
from .settings import LLMSettings, TASK_ROUTE_MAP, load_settings
from .tasks import (
    ConceptOutput,
    ConceptsOutput,
    GradingOutput,
    QuestionsOutput,
    RubricOutput,
    TutoringOutput,
    evaluate_rubric,
    extract_concepts,
    generate_questions,
    grade_practice,
    grounded_tutoring,
)

__all__ = [
    "LLMTaskError",
    "ConfigurationError",
    "ProviderError",
    "MalformedOutputError",
    "ValidationError",
    "GroundingError",
    "RetryExhaustedError",
    "NotFoundError",
    "SettingsError",
    "TaskType",
    "LLMModelConfig",
    "Citation",
    "PromptTemplate",
    "GroundingRequirement",
    "StructuredOutputResult",
    "LLMProvider",
    "LangChainAdapter",
    "FakeLLM",
    "get_llm_provider",
    "LLMSettings",
    "TASK_ROUTE_MAP",
    "load_settings",
    "run_structured_task",
    "validate_grounding",
    "extract_concepts",
    "generate_questions",
    "evaluate_rubric",
    "grounded_tutoring",
    "grade_practice",
    "ConceptOutput",
    "ConceptsOutput",
    "RubricOutput",
    "TutoringOutput",
    "GradingOutput",
    "QuestionsOutput",
]
