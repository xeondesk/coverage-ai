"""Clack-style interactive CLI helpers powered by Rich and InquirerPy."""

import argparse
import os
import sys

from contextlib import contextmanager
from typing import Any, Dict

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from coveragent.version import __version__

console = Console(highlight=False)

COVERAGE_TYPE_CHOICES = ["cobertura", "lcov", "jacoco"]


def is_interactive_terminal() -> bool:
    """Return True when both stdin and stdout are attached to a TTY."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def print_banner() -> None:
    """Print the startup banner."""
    title = Text.assemble(("CoverAgent", "bold cyan"), f"  v{__version__}", style="dim")
    console.print(
        Panel(
            title,
            subtitle="AI-powered unit test generation",
            border_style="cyan",
            padding=(0, 2),
        )
    )


@contextmanager
def run_status(message: str):
    """Show a spinner while a long-running phase executes (TTY only)."""
    if console.is_terminal:
        with console.status(message, spinner="dots"):
            yield
    else:
        yield


def run_interactive_wizard(
    args: argparse.Namespace, settings: Any
) -> argparse.Namespace:
    """
    Walk the user through the CoverAgent configuration using interactive prompts.

    Required values that were not supplied on the command line are always
    prompted for; an optional advanced section lets the user tune coverage
    goals, model, and reporting. Answers are written back onto ``args``.
    """
    from InquirerPy import prompt  # lazy import keeps non-interactive startup light

    print_banner()
    console.print(
        Panel(
            "Let's configure a test generation run. "
            "You will be asked for the files CoverAgent needs to get started.",
            border_style="dim",
            padding=(1, 2),
        )
    )

    required_prompts = [
        {
            "type": "filepath",
            "name": "source_file_path",
            "message": "Source file to cover",
            "only_files": True,
            "default": getattr(args, "source_file_path", "") or "",
            "validate": lambda p: bool(p) and os.path.isfile(os.path.expanduser(p)),
            "filter": lambda p: os.path.expanduser(p),
        },
        {
            "type": "filepath",
            "name": "test_file_path",
            "message": "Existing test file",
            "only_files": True,
            "default": getattr(args, "test_file_path", "") or "",
            "validate": lambda p: bool(p) and os.path.isfile(os.path.expanduser(p)),
            "filter": lambda p: os.path.expanduser(p),
        },
        {
            "type": "filepath",
            "name": "code_coverage_report_path",
            "message": "Code coverage report file",
            "only_files": True,
            "default": getattr(args, "code_coverage_report_path", "") or "",
            "validate": lambda p: bool(p) and os.path.isfile(os.path.expanduser(p)),
            "filter": lambda p: os.path.expanduser(p),
        },
        {
            "type": "input",
            "name": "test_command",
            "message": "Test command used to generate the coverage report",
            "default": getattr(args, "test_command", "") or "",
        },
    ]
    answers: Dict[str, Any] = prompt(required_prompts)

    advanced = prompt(
        [
            {
                "type": "confirm",
                "name": "configure_advanced",
                "message": "Configure advanced options?",
                "default": False,
            }
        ]
    )
    if advanced.get("configure_advanced"):
        advanced_prompts = [
            {
                "type": "filepath",
                "name": "project_root",
                "message": "Project root directory",
                "only_directories": True,
                "default": getattr(args, "project_root", "") or os.getcwd(),
                "filter": lambda p: os.path.abspath(os.path.expanduser(p)),
            },
            {
                "type": "input",
                "name": "test_file_output_path",
                "message": "Output test file path (empty to modify in place)",
                "default": getattr(args, "test_file_output_path", "") or "",
            },
            {
                "type": "number",
                "name": "desired_coverage",
                "message": "Desired coverage (%)",
                "default": getattr(args, "desired_coverage", None)
                or settings.get("desired_coverage", 70),
                "validate": lambda n: n is None
                or (str(n).lstrip("-").isdigit() and 0 <= int(n) <= 100),
                "filter": int,
            },
            {
                "type": "number",
                "name": "max_iterations",
                "message": "Maximum iterations",
                "default": getattr(args, "max_iterations", None)
                or settings.get("max_iterations", 3),
                "validate": lambda n: n is None
                or (str(n).lstrip("-").isdigit() and int(n) >= 1),
                "filter": int,
            },
            {
                "type": "input",
                "name": "model",
                "message": "LLM model",
                "default": getattr(args, "model", "") or settings.get("model") or "",
            },
            {
                "type": "list",
                "name": "coverage_type",
                "message": "Coverage report type",
                "choices": COVERAGE_TYPE_CHOICES,
                "default": getattr(args, "coverage_type", None)
                or settings.get("coverage_type", "cobertura"),
            },
            {
                "type": "input",
                "name": "report_filepath",
                "message": "HTML report output path",
                "default": getattr(args, "report_filepath", "")
                or settings.get("report_filepath", "test_results.html"),
            },
            {
                "type": "confirm",
                "name": "strict_coverage",
                "message": "Fail with non-zero exit if coverage target is missed?",
                "default": bool(getattr(args, "strict_coverage", False)),
            },
            {
                "type": "input",
                "name": "additional_instructions",
                "message": "Additional instructions for the LLM (optional)",
                "default": getattr(args, "additional_instructions", "") or "",
            },
        ]
        answers.update(prompt(advanced_prompts))

    for key, value in answers.items():
        if key == "configure_advanced":
            continue
        if value is None or value == "":
            continue
        setattr(args, key, value)

    console.print(
        Panel(
            _config_summary(args),
            title="[bold green]Run configuration[/bold green]",
            border_style="green",
            padding=(1, 2),
        )
    )
    return args


def _config_summary(args: argparse.Namespace) -> Table:
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column(style="cyan", no_wrap=True)
    table.add_column()
    rows = [
        ("Source file", getattr(args, "source_file_path", "")),
        ("Test file", getattr(args, "test_file_path", "")),
        ("Coverage report", getattr(args, "code_coverage_report_path", "")),
        ("Test command", getattr(args, "test_command", "")),
        ("Desired coverage", f"{getattr(args, 'desired_coverage', '?')}%"),
        ("Max iterations", getattr(args, "max_iterations", "?")),
        ("Model", getattr(args, "model", "?")),
    ]
    for label, value in rows:
        table.add_row(label, str(value))
    return table


def print_run_summary(agent: Any, config: Any) -> None:
    """Print a styled summary of the finished run when attached to a terminal."""
    if not console.is_terminal:
        return
    try:
        coverage = agent.test_validator.current_coverage * 100
    except (AttributeError, TypeError):
        return

    desired = getattr(config, "desired_coverage", None)
    achieved = desired is not None and coverage >= desired
    status = (
        "[bold green]Target reached[/bold green]"
        if achieved
        else "[bold yellow]Target not reached[/bold yellow]"
    )

    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column(style="cyan", no_wrap=True)
    table.add_column()
    table.add_row("Final coverage", f"{coverage:.2f}%")
    if desired is not None:
        table.add_row("Desired coverage", f"{desired}%")
    table.add_row("Status", status)
    table.add_row("Model", getattr(config, "model", "?"))
    if getattr(config, "report_filepath", None):
        table.add_row("Report", config.report_filepath)

    console.print(
        Panel(
            table,
            title="[bold]Run summary[/bold]",
            border_style="green" if achieved else "yellow",
            padding=(1, 2),
        )
    )
