"""Structured-output LLM task runner with schema validation and retry.

Depends only on the provider-neutral :class:`llm_factory.LLMProvider`
interface and on :mod:`llm_task_layer.settings`. Never on a concrete provider
class.
"""

import json
import re
import time
from typing import Callable, Optional, Type

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from .errors import (
    GroundingError,
    MalformedOutputError,
    RetryExhaustedError,
    ValidationError,
)
from .llm_factory import LLMProvider, get_llm_provider
from .models import Citation, GroundingRequirement, StructuredOutputResult, TaskType
from .prompts import render_prompt
from .settings import LLMSettings, TASK_ROUTE_MAP, load_settings


def run_structured_task(
    task_type: TaskType,
    template_id: str,
    variables: dict[str, str],
    output_schema: Type[BaseModel],
    grounding: Optional[GroundingRequirement] = None,
    settings: Optional[LLMSettings] = None,
    llm: Optional[LLMProvider] = None,
    available_chunks: Optional[dict[str, dict]] = None,
    sleep: Callable[[float], None] = time.sleep,
) -> StructuredOutputResult:
    """Run a structured-output LLM task with validation and retry.

    Args:
        task_type: kind of LLM task (maps to a logical route via settings).
        template_id: id of a registered prompt template.
        variables: placeholder values for the template.
        output_schema: Pydantic model class used to validate the parsed output.
        grounding: optional grounding requirement (enforced when not None).
        settings: optional LLM settings; defaults to :func:`load_settings`.
        llm: optional injectable provider (tests use a fake; zero network).
        available_chunks: chunk id -> chunk data for grounding validation.
        sleep: injectable sleep used between retries (default :func:`time.sleep`).

    Returns:
        A :class:`StructuredOutputResult`.

    Raises:
        ValidationError: if ``output_schema`` is not a Pydantic BaseModel subclass.
        RetryExhaustedError: if retries are exhausted without valid output.
    """
    if not (isinstance(output_schema, type) and issubclass(output_schema, BaseModel)):
        raise ValidationError("output_schema must be a Pydantic BaseModel subclass.")

    cfg = settings if settings is not None else load_settings()
    route = TASK_ROUTE_MAP[task_type]
    max_retries = cfg.max_retries

    system_prompt, user_prompt = render_prompt(template_id, variables)

    if llm is None:
        llm = get_llm_provider(route, cfg)

    retries = 0
    last_error: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        try:
            raw_completion = _call_llm(llm, system_prompt, user_prompt)
            parsed_dict = _parse_json(raw_completion)
            validated = output_schema.model_validate(parsed_dict)
            parsed = validated.model_dump()

            grounded = False
            citations: list[Citation] = []
            if grounding is not None:
                from .guardrails import validate_grounding

                if validate_grounding(
                    parsed_dict, grounding, available_chunks or {}
                ):
                    grounded = True
                    citations = _extract_citations(parsed_dict)

            return StructuredOutputResult(
                task_type=task_type,
                template_id=template_id,
                raw_completion=raw_completion,
                parsed=parsed,
                validation_errors=[],
                retry_count=retries,
                model_used=cfg.model_for_route(route),
                citations=citations,
                grounded=grounded,
            )

        except (MalformedOutputError, GroundingError) as exc:
            last_error = exc
            if attempt < max_retries:
                retries += 1
                sleep(0.01)
                continue
            raise RetryExhaustedError(
                f"Exhausted {max_retries} retries for task {task_type!r}. "
                f"Last error: {last_error}",
                retry_count=retries,
            ) from last_error

        except PydanticValidationError as exc:
            last_error = ValidationError(f"Schema validation failed: {exc}")
            if attempt < max_retries:
                retries += 1
                sleep(0.01)
                continue
            raise RetryExhaustedError(
                f"Exhausted {max_retries} retries for task {task_type!r}. "
                f"Last error: {last_error}",
                retry_count=retries,
            ) from last_error

    raise RetryExhaustedError(f"Exhausted {max_retries} retries for task {task_type!r}.")


def _call_llm(llm: LLMProvider, system_prompt: str, user_prompt: str) -> str:
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]
    return llm.invoke(messages)


def _parse_json(text: str) -> dict:
    """Parse a JSON object from the LLM completion text.

    Handles plain JSON, fenced `````json```` blocks, and extracts the first
    balanced JSON object as a fallback. Raises :class:`MalformedOutputError`
    if no valid JSON object can be found.
    """
    if not text or not text.strip():
        raise MalformedOutputError("LLM returned an empty completion.")

    # 1. Try the whole string.
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        raise MalformedOutputError("LLM completion is not a JSON object.")
    except json.JSONDecodeError:
        pass
    except MalformedOutputError:
        raise

    # 2. Try a fenced ```json ... ``` block.
    match = re.search(r"```json\s*\n?(.*?)\n?```", text, re.DOTALL | re.IGNORECASE)
    if match:
        inner = match.group(1).strip()
        try:
            data = json.loads(inner)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    # 3. Fallback: extract the first balanced JSON object.
    start = text.find("{")
    if start == -1:
        raise MalformedOutputError("No JSON object found in LLM completion.")
    depth = 0
    end = -1
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        raise MalformedOutputError(
            "No balanced JSON object found in LLM completion."
        )
    inner = text[start:end]
    try:
        data = json.loads(inner)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    raise MalformedOutputError("Could not parse LLM completion as a JSON object.")


def _extract_citations(parsed_dict: dict) -> list[Citation]:
    """Extract citation objects from a parsed dict, if present."""
    citations: list[Citation] = []
    for c in parsed_dict.get("citations", []) or []:
        if not isinstance(c, dict):
            continue
        citations.append(
            Citation(
                chunk_id=str(c.get("chunk_id", "")),
                page_number=int(c.get("page_number", 1)),
                quote=c.get("quote"),
            )
        )
    return citations
