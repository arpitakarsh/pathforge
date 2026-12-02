"""Tests for prompts.py (Part 1)."""

import pytest

from llm_task_layer.errors import NotFoundError, ValidationError
from llm_task_layer.models import PromptTemplate, TaskType
from llm_task_layer.prompts import (
    get_template,
    register_template,
    render_prompt,
)


def test_render_prompt_happy_path():
    system, user = render_prompt("concept_extraction", {"chunks": "chunk text here"})
    assert "chunk text here" in user
    assert "Return valid JSON only" in system


def test_render_prompt_all_default_templates():
    for tid in [
        "concept_extraction",
        "question_generation",
        "rubric_evaluation",
        "grounded_tutoring",
        "practice_grading",
    ]:
        tpl = get_template(tid)
        assert tpl.task_type in TaskType.__args__  # type: ignore[attr-defined]
        system, user = render_prompt(tid, {v: "x" for v in tpl.input_variables})
        assert isinstance(system, str)
        assert isinstance(user, str)


def test_render_prompt_substitutes_multiple_variables():
    system, user = render_prompt(
        "rubric_evaluation",
        {"question": "Q?", "answer": "A.", "rubric": "R."},
    )
    assert "Q?" in user
    assert "A." in user
    assert "R." in user


def test_render_prompt_missing_variable_raises():
    with pytest.raises(ValidationError):
        render_prompt("rubric_evaluation", {"question": "Q?"})


def test_render_prompt_unknown_template_raises():
    with pytest.raises(NotFoundError):
        render_prompt("does_not_exist", {})


def test_register_and_get_custom_template():
    custom = PromptTemplate(
        template_id="custom_tpl",
        task_type="custom",
        system_prompt="sys {v}",
        user_template="usr {v}",
        input_variables=["v"],
        version="2",
    )
    register_template(custom)
    tpl = get_template("custom_tpl")
    assert tpl.template_id == "custom_tpl"
    assert tpl.version == "2"
    system, user = render_prompt("custom_tpl", {"v": "hello"})
    assert system == "sys hello"
    assert user == "usr hello"


def test_render_prompt_extra_variables_ignored():
    system, user = render_prompt(
        "concept_extraction", {"chunks": "c", "extra": "ignored"}
    )
    assert "c" in user
    assert "ignored" not in user


def test_render_prompt_no_input_variables():
    tpl = PromptTemplate(
        template_id="no_vars",
        task_type="custom",
        system_prompt="static sys",
        user_template="static usr",
        input_variables=[],
    )
    register_template(tpl)
    system, user = render_prompt("no_vars", {})
    assert system == "static sys"
    assert user == "static usr"
