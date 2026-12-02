# TASK.md - stage_00_shared_foundation/03_llm_task_layer

Implement in order. Each part must have passing unit tests before the next part starts. All LLM calls are mocked/injected — zero real LLM calls in any test.

## Part 1: Project setup, config, models, routing, prompt templates

- [x] Create package scaffold (`llm_task_layer/__init__.py`, `pyproject.toml`, `pytest.ini`/`pyproject` pytest config)
- [x] `errors.py`: typed domain errors (`LLMTaskError` base, `ConfigurationError`, `ProviderError`, `MalformedOutputError`, `ValidationError`, `GroundingError`, `RetryExhaustedError`, `NotFoundError`, `SettingsError`)
- [x] `models.py`: Pydantic v2 schemas (`TaskType`, `LLMModelConfig`, `PromptTemplate`, `GroundingRequirement`, `Citation`, `StructuredOutputResult`)
- [x] `settings.py`: `load_settings()` from env vars (`LLM_PROVIDER`, per-route `MODEL_*`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`), `TASK_ROUTE_MAP`, `require_key()`
- [x] `llm_factory.py`: `LLMProvider` protocol, `LangChainAdapter`, `FakeLLM`, `get_llm_provider(route, settings)` — ONLY file importing provider packages (lazy imports)
- [x] `prompts.py`: template registry (`register_template`, `get_template`, `render_prompt`) + default built-in templates for the five task types

Tests (test_config.py, test_models.py, test_settings.py, test_factory.py, test_prompts.py):
- [x] Happy path: `LLMModelConfig` parses valid env; `load_settings()` returns config with defaults
- [x] Invalid input: missing/invalid `LLM_PROVIDER` raises `SettingsError`; temperature < 0 or > 2 raises validation error; `max_tokens` <= 0 raises validation error
- [x] Happy path: `get_llm_client`/`get_llm_provider` returns a provider for each provider (openai/gemini/fake); fake needs no keys
- [x] Invalid input: unknown provider raises clear error; missing key for a real provider raises clear error
- [x] Happy path: `render_prompt` substitutes `{variables}` into system + user template; returns both strings
- [x] Invalid input: missing required input variable raises `ValidationError`; unknown `template_id` raises `NotFoundError`
- [x] Edge case: empty variables dict with a template that has no input variables renders unchanged
- [x] Edge case: extra variables not in the template are ignored (do not break rendering)
- [x] Edge case: `LLM_PROVIDER=fake` works with no API keys; switching provider does not require runner changes

## Part 2: Provider-agnostic settings, factory, and structured runner with retry

- [x] `settings.py`: `LLMSettings`, `load_settings()`, per-route model env vars, `TASK_ROUTE_MAP`, `require_key()`
- [x] `llm_factory.py`: `LLMProvider` protocol, `LangChainAdapter`, `FakeLLM`, `get_llm_provider(route, settings)` — ONLY file importing provider packages (lazy imports)
- [x] `runner.py` refactor: `run_structured_task(...)` depends on `LLMProvider` protocol only; route via `settings.TASK_ROUTE_MAP`; injectable settings/llm/sleep; render → call → parse → validate → retry
- [x] Remove `config.py` and `routing.py`
- [x] `.env.example` with provider/route model/key placeholders; `.env` in `.gitignore`; add `langchain-openai` + `langchain-google-genai` to `requirements.txt`

Tests (test_settings.py, test_factory.py, test_runner.py):
- [x] Happy path: valid JSON completion that matches `output_schema` → `StructuredOutputResult.parsed` populated, `retry_count == 0`, `raw_completion` preserved
- [x] Invalid input: `output_schema` is not a Pydantic `BaseModel` subclass raises `ValidationError`
- [x] Edge case: malformed JSON on first attempt, valid JSON on second → success, `retry_count == 1`
- [x] Edge case: valid JSON but fails schema validation on first attempt, valid on second → success after retry
- [x] Edge case: malformed JSON on all attempts (`max_retries` exhausted) → `RetryExhaustedError` raised, `retry_count == max_retries`
- [x] Edge case: `max_retries == 0` → no retry; single malformed/invalid attempt raises immediately
- [x] Edge case: empty completion string → treated as malformed, retried, then error if never valid
- [x] Factory: returns the right class per provider (mocked provider imports, no real calls)
- [x] Factory: unknown provider raises a clear error
- [x] Factory: missing key for a real provider raises a clear error
- [x] All runner tests use `FakeLLM` (`LLM_PROVIDER=fake`), no keys or network

## Part 3: Grounding guardrails, high-level task adapters, integration

- [x] `guardrails.py`: `validate_grounding(parsed, requirement, available_chunks)` — cite required chunk ids, verify chunks exist in `available_chunks`, require valid 1-based page numbers when configured
- [x] `tasks.py`: high-level adapters `extract_concepts`, `generate_questions`, `evaluate_rubric`, `grounded_tutoring`, `grade_practice` (thin wrappers over `run_structured_task` with correct templates; `grounded_tutoring` sets `grounding.required=True`)
- [x] Wire `guardrails` and `tasks` through `llm_task_layer/__init__.py` public API

Tests (test_guardrails.py, test_tasks.py, test_integration.py):
- [x] Happy path: `validate_grounding` returns True when `parsed` cites all `required_chunk_ids`, all exist in `available_chunks`, and page citations are present/valid
- [x] Invalid input: `required=True` but a required chunk id is missing from citations → `GroundingError`
- [x] Invalid input: `require_page_citations=True` but a citation lacks a page number or page <= 0 → `GroundingError`
- [x] Invalid input: cited chunk id not present in `available_chunks` → `GroundingError`
- [x] Edge case: `required=False` → returns True without enforcing any citations
- [x] Edge case: empty `required_chunk_ids` with `required=True` → passes (nothing to cite)
- [x] Happy path: each task adapter in `tasks.py` calls `run_structured_task` with the correct `template_id` and `task_type`; `grounded_tutoring` sets `grounding.required=True`
- [x] Integration: end-to-end `run_structured_task` with fake LLM returning grounded JSON → `grounded == True`, citations populated, `retry_count == 0`
- [x] Integration: end-to-end run where LLM first returns ungrounded JSON then grounded JSON → success after retry, `grounded == True`
