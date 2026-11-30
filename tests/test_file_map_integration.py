import pytest

from coveragent.lsp_logic.file_map.file_map import FileMap

SAMPLES = [
    (
        "sample.py",
        "def hello_world():\n    print('Hello, World!')\n",
        "hello_world",
    ),
    (
        "sample.go",
        "package main\n\nfunc HelloWorld() {}\n",
        "HelloWorld",
    ),
    (
        "sample.rs",
        'fn hello_world() { println!("Hello, World!"); }\n',
        "hello_world",
    ),
    (
        "sample.hs",
        "module Sample where\n\ndouble x = x * 2\n",
        "double",
    ),
    ("sample.cs", "class Calculator {}\n", "Calculator"),
]


@pytest.mark.parametrize(("filename", "source", "expected_symbol"), SAMPLES)
def test_file_map_finds_definitions(tmp_path, filename, source, expected_symbol):
    path = tmp_path / filename
    path.write_text(source, encoding="utf-8")

    file_map = FileMap(str(path))
    query_results = file_map.get_query_results()
    assert query_results is not None, f"FileMap skipped {filename}"
    results, captures = query_results
    definitions = [result["name"] for result in results if result["kind"] == "def"]

    assert expected_symbol in definitions
    assert captures
    assert expected_symbol in file_map.summarize()


def test_file_map_returns_empty_summary_for_unsupported_files(tmp_path):
    path = tmp_path / "sample.unknown"
    path.write_text("plain text\n", encoding="utf-8")

    assert FileMap(str(path)).summarize() == ""


def test_file_map_returns_empty_summary_when_no_tags_are_found(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text("# No definitions\n", encoding="utf-8")

    assert FileMap(str(path)).summarize() == ""
