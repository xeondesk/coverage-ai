import argparse
import os

from unittest.mock import patch

import pytest

from coveragent.cli_ui import run_interactive_wizard


@pytest.fixture
def args():
    return argparse.Namespace()


@pytest.fixture
def settings():
    return {
        "desired_coverage": 70,
        "max_iterations": 3,
        "model": "default-model",
        "coverage_type": "cobertura",
        "report_filepath": "test_results.html",
    }


def _prompt_returning(*results):
    """Build a prompt() replacement that returns queued answer dicts."""
    calls = []

    def fake_prompt(questions, **kwargs):
        calls.append(questions)
        return results[len(calls) - 1]

    fake_prompt.calls = calls
    return fake_prompt


def test_wizard_applies_required_answers(args, settings):
    fake_prompt = _prompt_returning(
        {
            "source_file_path": "/src/foo.py",
            "test_file_path": "/tests/test_foo.py",
            "code_coverage_report_path": "/coverage.xml",
            "test_command": "pytest",
        },
        {"configure_advanced": False},
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    assert args.source_file_path == "/src/foo.py"
    assert args.test_file_path == "/tests/test_foo.py"
    assert args.code_coverage_report_path == "/coverage.xml"
    assert args.test_command == "pytest"
    assert not hasattr(args, "project_root")


def test_wizard_applies_advanced_answers(args, settings):
    fake_prompt = _prompt_returning(
        {
            "source_file_path": "/src/foo.py",
            "test_file_path": "/tests/test_foo.py",
            "code_coverage_report_path": "/coverage.xml",
            "test_command": "pytest",
        },
        {"configure_advanced": True},
        {
            "project_root": "/project",
            "test_file_output_path": "/tests/out.py",
            "desired_coverage": 80,
            "max_iterations": 5,
            "model": "gpt-4",
            "coverage_type": "lcov",
            "report_filepath": "report.html",
            "strict_coverage": True,
            "additional_instructions": "be nice",
        },
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    assert args.project_root == "/project"
    assert args.desired_coverage == 80
    assert args.max_iterations == 5
    assert args.model == "gpt-4"
    assert args.coverage_type == "lcov"
    assert args.strict_coverage is True
    assert args.additional_instructions == "be nice"


def test_empty_answers_do_not_overwrite_args(args, settings):
    args.model = "cli-model"
    fake_prompt = _prompt_returning(
        {
            "source_file_path": "/src/foo.py",
            "test_file_path": "/tests/test_foo.py",
            "code_coverage_report_path": "/coverage.xml",
            "test_command": "pytest",
        },
        {"configure_advanced": True},
        {
            "project_root": "/project",
            "test_file_output_path": "",
            "desired_coverage": 70,
            "max_iterations": 3,
            "model": "",
            "coverage_type": "cobertura",
            "report_filepath": "test_results.html",
            "strict_coverage": False,
            "additional_instructions": "",
        },
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    assert args.model == "cli-model"
    assert not hasattr(args, "test_file_output_path")
    assert not hasattr(args, "additional_instructions")


def test_question_types_are_supported_by_inquirerpy(args, settings):
    from InquirerPy.resolver import question_mapping

    fake_prompt = _prompt_returning(
        {
            "source_file_path": "/src/foo.py",
            "test_file_path": "/tests/test_foo.py",
            "code_coverage_report_path": "/coverage.xml",
            "test_command": "pytest",
        },
        {"configure_advanced": True},
        {},
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    for questions in fake_prompt.calls:
        for question in questions:
            assert question["type"] in question_mapping
            assert "name" in question
            assert "message" in question
            # InquirerPy rejects None defaults for input-style prompts
            assert question.get("default") is not None or question["type"] in (
                "confirm",
                "list",
            )


def test_filepath_prompt_validators(args, settings, tmp_path):
    existing = tmp_path / "foo.py"
    existing.write_text("x = 1")

    fake_prompt = _prompt_returning(
        {
            "source_file_path": str(existing),
            "test_file_path": str(existing),
            "code_coverage_report_path": str(existing),
            "test_command": "pytest",
        },
        {"configure_advanced": False},
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    for question in fake_prompt.calls[0]:
        if "validate" not in question:
            continue
        validate = question["validate"]
        assert validate(str(existing))
        assert not validate(str(tmp_path / "missing.py"))
        assert not validate("")
        # filter expands ~ and returns a usable path
        assert os.path.expanduser(question["filter"]("~/foo")) == os.path.expanduser(
            "~/foo"
        )


def test_number_prompt_validators_receive_strings(args, settings):
    """Regression: InquirerPy passes the raw string to validate, not an int."""
    fake_prompt = _prompt_returning(
        {
            "source_file_path": "/src/foo.py",
            "test_file_path": "/tests/test_foo.py",
            "code_coverage_report_path": "/coverage.xml",
            "test_command": "pytest",
        },
        {"configure_advanced": True},
        {},
    )
    with patch("InquirerPy.prompt", fake_prompt):
        run_interactive_wizard(args, settings)

    advanced = {q["name"]: q for q in fake_prompt.calls[2]}

    desired = advanced["desired_coverage"]["validate"]
    assert desired("75")
    assert desired("0")
    assert desired("100")
    assert not desired("101")
    assert not desired("-1")
    assert not desired("abc")
    assert desired(None)

    max_iter = advanced["max_iterations"]["validate"]
    assert max_iter("1")
    assert max_iter("10")
    assert not max_iter("0")
    assert not max_iter("-2")
    assert not max_iter("1.5")
    assert max_iter(None)

    assert advanced["desired_coverage"]["filter"]("75") == 75
    assert advanced["max_iterations"]["filter"]("4") == 4
