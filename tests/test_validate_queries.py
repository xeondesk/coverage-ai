import pytest

from scripts.validate_queries import (
    QuerySyntaxError,
    language_from_filename,
    validate_directory,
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

