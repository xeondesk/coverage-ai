from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional, Sequence

from coveragent.lsp_logic.file_map.queries.get_queries import get_queries_scheme

QUERIES_DIR = Path(__file__).resolve().parent / "src" / "coveragent" / "lsp_logic" / "file_map" / "queries"
REPEATED_LANGUAGES = ("python", "javascript", "rust", "swift", "zig")
DEFAULT_THRESHOLDS = {
    "max_total_loading_ms": 10.0,
    "max_average_loading_ms": 0.5,
    "min_languages": 35,
}


def discover_supported_languages() -> list[str]:
    languages = []
    for path in sorted(QUERIES_DIR.glob("tree-sitter-*-tags.scm")):
        language = path.name.removeprefix("tree-sitter-").removesuffix("-tags.scm")
        if language:
            languages.append(language)
    return languages


def performance_rating(total_loading_ms: float) -> str:
    if total_loading_ms < 50:
        return "excellent"
    if total_loading_ms < 100:
        return "good"
    if total_loading_ms < 200:
        return "acceptable"
    return "needs optimization"


def benchmark_query_loading(languages: Optional[Sequence[str]] = None) -> dict[str, object]:
    selected = list(languages) if languages is not None else discover_supported_languages()
    if not selected:
        raise ValueError("No query languages found to benchmark")

    get_queries_scheme("python")
    individual_times: dict[str, float] = {}
    query_sizes: dict[str, int] = {}

    total_start = time.perf_counter()
    for language in selected:
        start = time.perf_counter()
        queries = get_queries_scheme(language)
        elapsed_ms = (time.perf_counter() - start) * 1000
        individual_times[language] = elapsed_ms
        query_sizes[language] = len(queries)
    total_ms = (time.perf_counter() - total_start) * 1000

    average_ms = sum(individual_times.values()) / len(individual_times)
    slowest = max(individual_times, key=individual_times.get)
    fastest = min(individual_times, key=individual_times.get)
    total_chars = sum(query_sizes.values())

    return {
        "total_loading_ms": round(total_ms, 3),
        "average_loading_ms": round(average_ms, 3),
        "max_loading_ms": round(individual_times[slowest], 3),
        "min_loading_ms": round(individual_times[fastest], 3),
        "slowest_language": slowest,
        "fastest_language": fastest,
        "language_count": len(selected),
        "query_characters": total_chars,
        "estimated_memory_kb": round(total_chars / 1024, 2),
        "languages": [
            {
                "language": language,
                "loading_ms": round(individual_times[language], 3),
                "query_characters": query_sizes[language],
                "loaded": query_sizes[language] > 0,
            }
            for language in selected
        ],
    }


def benchmark_repeated_loading(iterations: int = 100) -> dict[str, object]:
    results = []
    for language in REPEATED_LANGUAGES:
        start = time.perf_counter()
        for _ in range(iterations):
            get_queries_scheme(language)
        total_ms = (time.perf_counter() - start) * 1000
        results.append(
            {
                "language": language,
                "total_ms": round(total_ms, 3),
                "average_ms": round(total_ms / iterations, 3),
            }
        )
    return {"iterations": iterations, "languages": results}


def check_thresholds(
    results: dict[str, object], thresholds: dict[str, object]
) -> list[str]:
    violations: list[str] = []
    total = float(results["total_loading_ms"])
    average = float(results["average_loading_ms"])
    language_count = int(results["language_count"])

    max_total = float(thresholds["max_total_loading_ms"])
    max_average = float(thresholds["max_average_loading_ms"])
    min_languages = int(thresholds["min_languages"])

    if total > max_total:
        violations.append(
            f"Total loading time {total}ms exceeded {max_total}ms"
        )
    if average > max_average:
        violations.append(
            f"Average loading time {average}ms exceeded {max_average}ms"
        )
    if language_count < min_languages:
        violations.append(
            f"Language count {language_count} is below {min_languages}"
        )
    return violations


def build_report(thresholds: dict[str, object]) -> dict[str, object]:
    query_loading = benchmark_query_loading()
    repeated_loading = benchmark_repeated_loading()
    violations = check_thresholds(query_loading, thresholds)
    total = float(query_loading["total_loading_ms"])
    return {
        "total_loading_ms": total,
        "average_loading_ms": query_loading["average_loading_ms"],
        "language_count": query_loading["language_count"],
        "performance_rating": performance_rating(total),
        "query_loading": query_loading,
        "repeated_loading": repeated_loading,
        "thresholds": thresholds,
        "passed": not violations,
        "violations": violations,
    }


def format_human_report(report: dict[str, object]) -> str:
    query_loading = report["query_loading"]
    repeated = report["repeated_loading"]
    lines = [
        "Benchmarking Tree-sitter query loading performance",
        "=" * 60,
        f"Languages: {query_loading['language_count']}",
        f"Total loading time: {query_loading['total_loading_ms']}ms",
        f"Average per language: {query_loading['average_loading_ms']}ms",
        f"Slowest language: {query_loading['slowest_language']} ({query_loading['max_loading_ms']}ms)",
        f"Fastest language: {query_loading['fastest_language']} ({query_loading['min_loading_ms']}ms)",
        f"Performance rating: {report['performance_rating']}",
        f"Estimated memory: {query_loading['estimated_memory_kb']} KB",
        "",
        f"Repeated loading ({repeated['iterations']} iterations):",
    ]
    for entry in repeated["languages"]:
        lines.append(
            f"  {entry['language']}: {entry['total_ms']}ms total, "
            f"{entry['average_ms']}ms average"
        )
    if report["violations"]:
        lines.append("")
        lines.append("Threshold violations:")
        lines.extend(f"  - {violation}" for violation in report["violations"])
    else:
        lines.append("")
        lines.append("All performance checks passed")
    return "\n".join(lines)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    parser.add_argument("--output", type=Path, help="write the JSON report to a file")
    parser.add_argument(
        "--max-total-ms",
        type=float,
        default=DEFAULT_THRESHOLDS["max_total_loading_ms"],
    )
    parser.add_argument(
        "--max-average-ms",
        type=float,
        default=DEFAULT_THRESHOLDS["max_average_loading_ms"],
    )
    parser.add_argument(
        "--min-languages",
        type=int,
        default=DEFAULT_THRESHOLDS["min_languages"],
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_argument_parser().parse_args(argv)
    thresholds = {
        "max_total_loading_ms": args.max_total_ms,
        "max_average_loading_ms": args.max_average_ms,
        "min_languages": args.min_languages,
    }
    report = build_report(thresholds)
    serialized = json.dumps(report, indent=2, sort_keys=True)

    if args.json:
        if args.output is None:
            print(serialized)
        else:
            args.output.write_text(serialized + "\n", encoding="utf-8")
    else:
        print(format_human_report(report))
        if args.output is not None:
            args.output.write_text(serialized + "\n", encoding="utf-8")

    if report["violations"]:
        for violation in report["violations"]:
            print(f"error: {violation}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
