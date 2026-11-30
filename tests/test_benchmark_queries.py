import json
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

import benchmark_queries as benchmark
from benchmark_queries import (
    check_thresholds,
    discover_supported_languages,
    performance_rating,
)

THRESHOLDS = {
    "max_total_loading_ms": 10.0,
    "max_average_loading_ms": 0.5,
    "min_languages": 35,
}


def test_check_thresholds_passes_within_limits():
    results = {
        "total_loading_ms": 8.5,
        "average_loading_ms": 0.22,
        "language_count": 39,
    }

    assert check_thresholds(results, THRESHOLDS) == []


def test_check_thresholds_reports_all_violations():
    results = {
        "total_loading_ms": 12.0,
        "average_loading_ms": 0.7,
        "language_count": 30,
    }

    assert check_thresholds(results, THRESHOLDS) == [
        "Total loading time 12.0ms exceeded 10.0ms",
        "Average loading time 0.7ms exceeded 0.5ms",
        "Language count 30 is below 35",
    ]


def test_performance_rating_boundaries():
    assert performance_rating(49.9) == "excellent"
    assert performance_rating(50) == "good"
    assert performance_rating(100) == "acceptable"
    assert performance_rating(200) == "needs optimization"


def test_discover_supported_languages():
    languages = discover_supported_languages()

    assert len(languages) >= THRESHOLDS["min_languages"]
    assert "python" in languages
    assert "c_sharp" in languages


def test_discovery_ignores_unrelated_files_and_sorts_results(tmp_path, monkeypatch):
    for name in (
        "tree-sitter-rust-tags.scm",
        "tree-sitter-c_sharp-tags.scm",
        "tree-sitter--tags.scm",
        "custom-tags.scm",
        "README.md",
    ):
        (tmp_path / name).touch()
    monkeypatch.setattr(benchmark, "QUERIES_DIR", tmp_path)

    assert discover_supported_languages() == ["c_sharp", "rust"]


def test_check_thresholds_allows_exact_limits():
    assert check_thresholds(
        {
            "total_loading_ms": 10.0,
            "average_loading_ms": 0.5,
            "language_count": 35,
        },
        THRESHOLDS,
    ) == []


def test_benchmark_measures_selected_languages_and_reports_missing_query(monkeypatch):
    ticks = iter([0, 0, 0.001, 0.002, 0.006, 0.007])
    monkeypatch.setattr(benchmark, "time", SimpleNamespace(perf_counter=ticks.__next__))
    queries = {"python": "warmup", "rust": "x" * 1024, "zig": ""}
    load_query = Mock(side_effect=queries.__getitem__)
    monkeypatch.setattr(benchmark, "get_queries_scheme", load_query)

    result = benchmark.benchmark_query_loading(["rust", "zig"])

    assert load_query.call_args_list == [call("python"), call("rust"), call("zig")]
    assert result["total_loading_ms"] == 7.0
    assert result["average_loading_ms"] == 2.5
    assert result["language_count"] == 2
    assert result["estimated_memory_kb"] == 1.0
    assert (result["fastest_language"], result["min_loading_ms"]) == ("rust", 1.0)
    assert (result["slowest_language"], result["max_loading_ms"]) == ("zig", 4.0)
    assert result["languages"] == [
        {"language": "rust", "loading_ms": 1.0, "query_characters": 1024, "loaded": True},
        {"language": "zig", "loading_ms": 4.0, "query_characters": 0, "loaded": False},
    ]


def test_benchmark_rejects_empty_discovery(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "QUERIES_DIR", tmp_path)

    with pytest.raises(ValueError, match="No query languages found"):
        benchmark.benchmark_query_loading()


def test_repeated_loading_times_each_language(monkeypatch):
    ticks = iter([0, 0.004, 0.004, 0.010])
    load_query = Mock()
    monkeypatch.setattr(benchmark, "time", SimpleNamespace(perf_counter=ticks.__next__))
    monkeypatch.setattr(benchmark, "get_queries_scheme", load_query)
    monkeypatch.setattr(benchmark, "REPEATED_LANGUAGES", ("rust", "zig"))

    assert benchmark.benchmark_repeated_loading(iterations=2) == {
        "iterations": 2,
        "languages": [
            {"language": "rust", "total_ms": 4.0, "average_ms": 2.0},
            {"language": "zig", "total_ms": 6.0, "average_ms": 3.0},
        ],
    }
    assert load_query.call_args_list == [call("rust")] * 2 + [call("zig")] * 2


@pytest.fixture
def fixed_benchmark_measurements(monkeypatch):
    monkeypatch.setattr(
        benchmark,
        "benchmark_query_loading",
        lambda: {
            "total_loading_ms": 4.0,
            "average_loading_ms": 0.25,
            "language_count": 39,
            "slowest_language": "rust",
            "max_loading_ms": 0.4,
            "fastest_language": "zig",
            "min_loading_ms": 0.1,
            "estimated_memory_kb": 5.0,
        },
    )
    monkeypatch.setattr(
        benchmark,
        "benchmark_repeated_loading",
        lambda: {
            "iterations": 2,
            "languages": [{"language": "rust", "total_ms": 4.0, "average_ms": 2.0}],
        },
    )


def test_cli_writes_failed_json_report(tmp_path, capsys, fixed_benchmark_measurements):
    output = tmp_path / "benchmark.json"

    args = ["--json", "--output", str(output), "--min-languages", "40"]
    assert benchmark.main(args) == 1

    stdout, stderr = capsys.readouterr()
    violation = "Language count 39 is below 40"
    assert stdout == ""
    assert stderr.strip() == f"error: {violation}"
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["passed"] is False
    assert report["violations"] == [violation]
    assert report["thresholds"]["min_languages"] == 40
    assert report["language_count"] == 39


def test_cli_prints_successful_human_report(capsys, fixed_benchmark_measurements):
    assert benchmark.main([]) == 0

    stdout, stderr = capsys.readouterr()
    assert stderr == ""
    assert "Languages: 39" in stdout
    assert "Repeated loading (2 iterations)" in stdout
    assert "All performance checks passed" in stdout
  
