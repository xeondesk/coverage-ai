import json

import pytest

from scripts.validate_queries import (
    QuerySyntaxError,
    language_from_filename,
    main,
    validate_directory,
    validate_file,
    validate_source,
)


def test_validate_source_accepts_tree_sitter_query():
    result = validate_source(
        "(function_definition "
        "name: (identifier) @name.definition.function) @definition.function"
    )

    assert result["pattern_count"] == 1
    assert result["captures"] == ["name.definition.function", "definition.function"]


def test_validate_source_accepts_predicates_and_anchors():
    source = (
        "((comment)* @doc .\n"
        "  (function_declaration "
        "name: (identifier) @name.definition.function)\n"
        '  (#strip! @doc "^//")) @definition.function'
    )

    result = validate_source(source)

    assert result["pattern_count"] == 1


def test_validate_source_ignores_delimiters_and_captures_in_comments_and_strings():
    source = (
        "; mismatched ] and @name.definition.comment\n"
        r'["\"" "(;@name.definition.literal" _] @name.reference.call'
    )

    assert validate_source(source) == {
        "pattern_count": 1,
        "captures": ["name.reference.call"],
    }


def test_validate_source_rejects_bare_node_type():
    with pytest.raises(QuerySyntaxError, match="Expected a Tree-sitter node pattern"):
        validate_source("locals (attribute) @definition.variable")


def test_validate_source_rejects_unbalanced_parentheses():
    with pytest.raises(QuerySyntaxError, match="Missing closing parenthesis"):
        validate_source("(function_definition name: (identifier) @name.definition.function")


def test_validate_source_requires_name_capture():
    with pytest.raises(QuerySyntaxError, match="No @name.definition"):
        validate_source("(function_definition) @definition.function")


def test_language_from_filename():
    assert language_from_filename("tree-sitter-c_sharp-tags.scm") == "c_sharp"
    assert language_from_filename("custom-tags.scm") == "custom"


def test_validate_directory_rejects_missing_directory(tmp_path):
    with pytest.raises(NotADirectoryError):
        validate_directory(tmp_path / "missing")


def test_validate_source_accepts_alternation_with_reference_only_capture():
    result = validate_source("[(identifier) (field_identifier)] @name.reference.member")

    assert result["pattern_count"] == 1
    assert result["captures"] == ["name.reference.member"]


def test_validate_file_reports_invalid_utf8(tmp_path):
    path = tmp_path / "tree-sitter-python-tags.scm"
    path.write_bytes(bytes([0xFF]))

    result = validate_file(path)

    assert result["file"] == path.name
    assert result["language"] == "python"
    assert result["valid"] is False
    assert result["error"]


def test_cli_reports_mixed_results_in_filename_order(tmp_path, capsys):
    valid = tmp_path / "tree-sitter-python-tags.scm"
    valid.write_text("(identifier) @name.definition.variable", encoding="utf-8")
    invalid = tmp_path / "tree-sitter-go-tags.scm"
    invalid.write_text("; comment\n  bare_node", encoding="utf-8")
    (tmp_path / "README.md").write_text("Not a query file", encoding="utf-8")

    assert main(["--queries-dir", str(tmp_path), "--json"]) == 1

    stdout, stderr = capsys.readouterr()
    assert stderr == ""
    report = json.loads(stdout)
    assert report["file_count"] == 2
    assert report["invalid_count"] == 1
    failure, success = report["files"]
    assert failure["file"] == invalid.name
    assert failure["valid"] is False
    assert (failure["row"], failure["column"]) == (2, 3)
    assert success["file"] == valid.name
    assert success["valid"] is True
    assert success["captures"] == ["name.definition.variable"]


def test_cli_succeeds_for_valid_directory(tmp_path, capsys):
    (tmp_path / "go-tags.scm").write_text(
        "(identifier) @name.definition.variable", encoding="utf-8"
    )

    assert main(["--queries-dir", str(tmp_path)]) == 0
    assert "All query files passed" in capsys.readouterr().out

