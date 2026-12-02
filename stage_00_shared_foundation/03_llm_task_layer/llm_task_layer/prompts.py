"""Prompt template registry and rendering.

Templates are versioned and typed. render_prompt substitutes {placeholder}
variables into the system and user prompts. Default built-in templates are
registered for the five task types.
"""

from typing import Dict

from .errors import NotFoundError, ValidationError
from .models import PromptTemplate, TaskType

# In-memory template registry keyed by template_id.
_templates: Dict[str, PromptTemplate] = {}


def register_template(template: PromptTemplate) -> None:
    """Register (or overwrite) a prompt template."""
    _templates[template.template_id] = template


def get_template(template_id: str) -> PromptTemplate:
    """Return a registered template by id.

    Raises:
        NotFoundError: if no template with template_id is registered.
    """
    if template_id not in _templates:
        raise NotFoundError(f"Prompt template not found: {template_id!r}")
    return _templates[template_id]


def render_prompt(template_id: str, variables: dict[str, str]) -> tuple[str, str]:
    """Render (system_prompt, user_prompt) for a template.

    {placeholder} tokens in system_prompt and user_template are substituted
    from variables.

    Args:
        template_id: id of a registered template.
        variables: mapping of placeholder name -> string value.

    Returns:
        A (system_prompt, user_prompt) tuple.

    Raises:
        NotFoundError: if the template is not registered.
        ValidationError: if a required input variable is missing.
    """
    template = get_template(template_id)

    missing = [v for v in template.input_variables if v not in variables]
    if missing:
        raise ValidationError(
            "Missing required input variable(s) for template "
            f"{template_id!r}: " + ", ".join(missing)
        )

    system_prompt = _substitute(template.system_prompt, variables)
    user_prompt = _substitute(template.user_template, variables)
    return system_prompt, user_prompt


def _substitute(text: str, variables: dict[str, str]) -> str:
    result = text
    for key, value in variables.items():
        result = result.replace("{" + key + "}", value)
    return result


# ---------------------------------------------------------------------------
# Default built-in templates (registered at import time)
# ---------------------------------------------------------------------------

_DEFAULT_TEMPLATES = [
    PromptTemplate(
        template_id="concept_extraction",
        task_type="concept_extraction",
        system_prompt=(
            "You extract atomic concepts and definitions from study source chunks. "
            "Return valid JSON only."
        ),
        user_template=(
            "Extract concepts from the following source chunks:\n{chunks}\n"
            "Return JSON: {\"concepts\": [{\"name\": ..., \"definition\": ..., "
            "\"difficulty\": 0-1}]}"
        ),
        input_variables=["chunks"],
        version="1",
    ),
    PromptTemplate(
        template_id="question_generation",
        task_type="question_generation",
        system_prompt=(
            "You generate assessment questions from concepts. Return valid JSON only."
        ),
        user_template=(
            "Generate questions for the following concepts:\n{concepts}\n"
            "Return JSON: {\"questions\": [{\"question_text\": ..., \"answer_text\": ..., "
            "\"rubric\": [...], \"difficulty\": 0-1, \"tags\": [...]}]}"
        ),
        input_variables=["concepts"],
        version="1",
    ),
    PromptTemplate(
        template_id="rubric_evaluation",
        task_type="rubric_evaluation",
        system_prompt=(
            "You evaluate a learner answer against a rubric. Return valid JSON only."
        ),
        user_template=(
            "Question: {question}\nAnswer: {answer}\nRubric: {rubric}\n"
            "Return JSON: {\"score\": 0-1, \"feedback\": ..., \"misconceptions\": [...]}"
        ),
        input_variables=["question", "answer", "rubric"],
        version="1",
    ),
    PromptTemplate(
        template_id="grounded_tutoring",
        task_type="grounded_tutoring",
        system_prompt=(
            "You provide a source-grounded tutoring explanation. Cite every claim "
            "with its chunk id and page number. Return valid JSON only."
        ),
        user_template=(
            "Question: {question}\nContext chunks: {chunks}\n"
            "Return JSON: {\"explanation\": ..., \"citations\": [{\"chunk_id\": ..., "
            "\"page_number\": ..., \"quote\": ...}]}"
        ),
        input_variables=["question", "chunks"],
        version="1",
    ),
    PromptTemplate(
        template_id="practice_grading",
        task_type="practice_grading",
        system_prompt=(
            "You grade a practice answer against a rubric. Return valid JSON only."
        ),
        user_template=(
            "Question: {question}\nAnswer: {answer}\nRubric: {rubric}\n"
            "Return JSON: {\"score\": 0-1, \"feedback\": ..., \"correct\": true|false}"
        ),
        input_variables=["question", "answer", "rubric"],
        version="1",
    ),
]

for _tmpl in _DEFAULT_TEMPLATES:
    register_template(_tmpl)
