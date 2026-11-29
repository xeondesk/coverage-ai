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
  
