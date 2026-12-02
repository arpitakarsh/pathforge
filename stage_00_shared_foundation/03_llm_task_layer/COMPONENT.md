# COMPONENT.md - stage_00_shared_foundation/03_llm_task_layer

## Purpose and Responsibilities

`stage_00_shared_foundation/03_llm_task_layer` is PATHFORGE's LLM task execution layer. It owns every LLM interaction in the system: structured-output LLM task runners with schema validation and automatic retry on malformed JSON/schema/grounding failures, versioned prompt templates, provider-agnostic model routing, and grounding guardrails that require chunk/page IDs in LLM responses. No other stage calls an LLM client directly; all LLM work flows through this layer.

Responsibilities:
- Route LLM requests to the configured provider/model per logical route (`extraction`, `grading`, `tutoring`). Provider is selected by `LLM_PROVIDER` through `llm_factory.py`; switching providers requires no code changes elsewhere.
- Render versioned prompt templates with typed input variables.
- Run structured-output tasks: render prompt, call provider, parse JSON, validate against a Pydantic v2 schema, and retry (bounded by `LLMSettings.max_retries`) on malformed JSON, schema validation failure, or `GroundingError`.
- Enforce grounding guardrails: when grounding is required, citations must reference available chunks and include valid 1-based page numbers when configured.
- Expose typed, JSON-serializable results. Python stages import this package directly; schemas are Pydantic v2 and can be reused by a thin HTTP/JSON wrapper.
- Make LLM calls only for LLM-appropriate tasks. Zero LLM calls for deterministic operations (those belong in `02_deterministic_logic`).
- Own no persistence: no PostgreSQL, no connection pool, no pgvector, no imports from Stages 01-05. Callers pass chunk data in as plain dicts.

## Tech Stack and Justification

- Language/runtime: pure Python 3.11+.
- LLM library: `langchain-core` (message types) used as a library. Provider packages `langchain-openai` and `langchain-google-genai` are lazily imported ONLY inside `llm_factory.py`.
- Schemas/validation: `pydantic>=2`.
- Env config: `python-dotenv` via `settings.py`.
- Testing: `pytest`, `pytest-cov`; all tests use fake/injected LLMs (`FakeLLM`, `LLM_PROVIDER=fake`), zero real network/API calls.
- No web framework, no database driver, no vector store.

Justification:
- Stage 00 recommends Python with LangChain/LangGraph as a library for `03_llm_task_layer`.
- AGENTS.md allows LangChain/LangGraph only as a library inside an allowed stack; pure Python is allowed.
- Deterministic Separation Invariant: this component makes LLM calls only for LLM tasks; deterministic logic stays in `02_deterministic_logic`.
- Stage 00 imports nothing from Stages 01-05; this package performs no DB access.

## Module Structure

```
stage_00_shared_foundation/03_llm_task_layer/
  .env.example
  .gitignore
  COMPONENT.md
  TASK.md
  pyproject.toml
  requirements.txt
  llm_task_layer/
    __init__.py          # Public API exports
    errors.py            # Typed domain errors
    guardrails.py        # Grounding validation
    llm_factory.py       # ONLY provider-package import site; LLMProvider, LangChainAdapter, FakeLLM, get_llm_provider
    models.py            # Pydantic v2 schemas
    prompts.py           # Template registry/rendering + default templates
    runner.py            # Structured-output runner with parse/validate/retry/grounding
    settings.py          # Env/settings source of truth; LLMSettings, load_settings, TASK_ROUTE_MAP
    tasks.py             # High-level task adapters + task output schemas
  tests/
    test_factory.py
    test_guardrails.py
    test_integration.py
    test_models.py
    test_prompts.py
    test_runner.py
    test_settings.py
    test_tasks.py
```

## Data Schemas (Pydantic v2)

```python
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
```

Task output schemas in `tasks.py` (also exported by `__init__.py`):

```python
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
```

## Settings and Factory Contracts

**`settings.py`** (only module reading provider/model/key env vars):
- Constants:
  - `VALID_PROVIDERS = ("openai", "gemini", "fake")`
  - `TASK_ROUTE_MAP = {"concept_extraction": "extraction", "question_generation": "extraction", "rubric_evaluation": "grading", "grounded_tutoring": "tutoring", "practice_grading": "grading", "custom": "extraction"}`
- `@dataclass(frozen=True) class LLMSettings`: `provider: str`, `route_models: dict[str, str]`, `openai_api_key: str | None`, `google_api_key: str | None`, `temperature: float`, `max_tokens: int | None`, `timeout_seconds: float`, `max_retries: int`.
  - `model_for_route(self, route: str) -> str` — returns model name for logical route; raises `SettingsError` for unknown route.
  - `require_key(self) -> None` — raises `SettingsError` if selected real provider lacks its API key; no-op for `fake`.
- `load_settings() -> LLMSettings`
  - Reads `LLM_PROVIDER` (default `fake`), `MODEL_EXTRACTION/GRADING/TUTORING`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`, `LLM_TEMPERATURE` (default `0.0`), `LLM_MAX_TOKENS` (default `None`), `LLM_TIMEOUT_SECONDS` (default `60.0`), `LLM_MAX_RETRIES` (default `3`).
  - Raises `SettingsError` for invalid provider or invalid float/int env values for temperature/timeout/max_retries.
  - `LLM_MAX_TOKENS` is parsed with `int(...)` when present; invalid values surface as `ValueError` from parsing.

**`llm_factory.py`** (ONLY file importing provider packages; lazy imports inside provider builders):
- `class LangChainAdapter`: wraps a LangChain chat model; `__init__(self, client) -> None`; `invoke(self, messages: List) -> str` returns `response.content` or `str(response)`.
- `@runtime_checkable class LLMProvider(Protocol)`: `invoke(self, messages: List) -> str`.
- `class FakeLLM`: deterministic fake implementing `LLMProvider`; `__init__(self, responses=None)`; `invoke(self, messages: List) -> str`; records `calls`; raises `AssertionError` when responses are exhausted.
- `get_llm_provider(route: str, settings: LLMSettings) -> LLMProvider`
  - Validates route is in `TASK_ROUTE_MAP.values()` else raises `SettingsError`.
  - Calls `settings.require_key()`.
  - `fake` -> `FakeLLM()`; `openai` -> lazy `langchain_openai.ChatOpenAI` wrapped by `LangChainAdapter`; `gemini` -> lazy `langchain_google_genai.ChatGoogleGenerativeAI` wrapped by `LangChainAdapter`.
  - Unsupported provider raises `ProviderError`.

## Prompt, Runner, Guardrail, and Task Contracts

**`prompts.py`**:
- `register_template(template: PromptTemplate) -> None`
- `get_template(template_id: str) -> PromptTemplate` — raises `NotFoundError` if missing.
- `render_prompt(template_id: str, variables: dict[str, str]) -> tuple[str, str]`
  - Substitutes `{placeholder}` tokens in system and user template.
  - Raises `NotFoundError` for unknown template; `ValidationError` when required `input_variables` are missing.
  - Extra variables are ignored.
- Default templates registered at import: `concept_extraction`, `question_generation`, `rubric_evaluation`, `grounded_tutoring`, `practice_grading`.

**`runner.py`**:
- `run_structured_task(task_type: TaskType, template_id: str, variables: dict[str, str], output_schema: Type[BaseModel], grounding: Optional[GroundingRequirement] = None, settings: Optional[LLMSettings] = None, llm: Optional[LLMProvider] = None, available_chunks: Optional[dict[str, dict]] = None, sleep: Callable[[float], None] = time.sleep) -> StructuredOutputResult`
  - Validates `output_schema` is a Pydantic `BaseModel` subclass else raises `ValidationError`.
  - Resolves route via `TASK_ROUTE_MAP[task_type]`; uses injected `settings` or `load_settings()`; uses injected `llm` or `get_llm_provider(route, cfg)`.
  - Renders prompt, calls LLM, parses JSON object from completion (plain JSON, fenced ` ```json ``` `, or first balanced object), validates with `output_schema.model_validate`.
  - If `grounding` is provided, validates with `validate_grounding`; on success sets `grounded=True` and extracts citations.
  - Retries on `MalformedOutputError`, `GroundingError`, and Pydantic schema validation failure up to `cfg.max_retries`; waits `sleep(0.01)` between retries.
  - Raises `RetryExhaustedError(..., retry_count=...)` when retries exhausted. `RetryExhaustedError.retry_count` contains completed retry count.
  - Returns `StructuredOutputResult` with `raw_completion`, `parsed` (model dump), `retry_count`, `model_used=cfg.model_for_route(route)`, `citations`, `grounded`.

**`guardrails.py`**:
- `validate_grounding(parsed: dict, requirement: GroundingRequirement, available_chunks: dict[str, dict]) -> bool`
  - Returns `True` when `requirement.required` is `False`.
  - When required: every `required_chunk_ids` must be cited; every cited chunk id must exist in `available_chunks`; when `require_page_citations` is true, cited page numbers must be present and `>= 1`.
  - Raises `GroundingError` on grounding violations.

**`tasks.py`** (thin adapters over `run_structured_task`):
- `extract_concepts(chunks: str, settings: LLMSettings, llm: Optional[LLMProvider] = None, available_chunks: Optional[dict[str, dict]] = None) -> dict`
- `generate_questions(concepts: str, settings: LLMSettings, llm: Optional[LLMProvider] = None, available_chunks: Optional[dict[str, dict]] = None) -> dict`
- `evaluate_rubric(question: str, answer: str, rubric: str, settings: LLMSettings, llm: Optional[LLMProvider] = None) -> dict`
- `grounded_tutoring(question: str, chunks: str, settings: LLMSettings, llm: Optional[LLMProvider] = None, available_chunks: Optional[dict[str, dict]] = None, required_chunk_ids: Optional[list[str]] = None) -> dict`
  - Sets `GroundingRequirement(required=True, required_chunk_ids=required_chunk_ids or [], require_page_citations=True)`.
  - If runner returns ungrounded result while grounding required, raises `LLMTaskError`.
- `grade_practice(question: str, answer: str, rubric: str, settings: LLMSettings, llm: Optional[LLMProvider] = None) -> dict`
- All adapters return `result.parsed` dicts validated by their task output schemas.

## Public API (`llm_task_layer/__init__.py`)

Exports: `LLMTaskError`, `ConfigurationError`, `ProviderError`, `MalformedOutputError`, `ValidationError`, `GroundingError`, `RetryExhaustedError`, `NotFoundError`, `SettingsError`, `TaskType`, `LLMModelConfig`, `Citation`, `PromptTemplate`, `GroundingRequirement`, `StructuredOutputResult`, `LLMProvider`, `LangChainAdapter`, `FakeLLM`, `get_llm_provider`, `LLMSettings`, `TASK_ROUTE_MAP`, `load_settings`, `run_structured_task`, `validate_grounding`, `extract_concepts`, `generate_questions`, `evaluate_rubric`, `grounded_tutoring`, `grade_practice`, `ConceptOutput`, `ConceptsOutput`, `RubricOutput`, `TutoringOutput`, `GradingOutput`, `QuestionsOutput`.

## Dependencies and Error Handling

Runtime dependencies (`requirements.txt`): `pydantic>=2.0,<3.0`, `langchain-core>=0.3.0`, `langchain-openai>=0.2.0`, `langchain-google-genai>=1.0.0`, `python-dotenv>=1.0.0`. Dev/test: `pytest>=8.0`, `pytest-cov>=4.0`.

Error types (all subclass `LLMTaskError`): `ConfigurationError`, `ProviderError`, `MalformedOutputError`, `ValidationError`, `GroundingError`, `RetryExhaustedError(retry_count=...)`, `NotFoundError`, `SettingsError`.

Behavioral guarantees:
- Retries are bounded by `settings.max_retries` and use injectable `sleep` (default 0.01s between retries in runner).
- `LLM_PROVIDER=fake` is default-safe and requires no API keys/network.
- Provider packages are lazily imported only in `llm_factory.py`.
- No DB access, no secrets committed; `.env` gitignored and `.env.example` contains placeholders only.

## Upstream and Downstream Dependencies

Upstream:
- `01_knowledge_store` — callers fetch source chunks with page-level provenance and pass them as `available_chunks` for grounding. This package imports nothing from `01_knowledge_store` or any Stage 01-05 component.

Downstream (all LLM work flows through this layer):
- Stage 02 Knowledge Construction: concept extraction, question generation.
- Stage 03 Adaptive Assessment: rubric evaluation.
- Stage 05 Learning Adaptation: grounded tutoring, practice grading.

## How it uses stage_00

- Imports nothing from Stages 01-05.
- Owns no persistence; persistence belongs to `01_knowledge_store`.
- Grounding data is passed in by callers as `available_chunks: dict[str, dict]`; `validate_grounding` checks citations against that in-memory data.
- Deterministic work is delegated to `02_deterministic_logic`; this component never uses LLMs for deterministic operations.
- Outputs are returned as typed/serializable dicts and `StructuredOutputResult` objects; callers persist derived artifacts through `01_knowledge_store`.
