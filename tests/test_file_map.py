from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import tree_sitter

from coveragent.lsp_logic.file_map import file_map


@pytest.mark.parametrize("api", ["legacy", "grouped", "cursor"])
def test_collect_captures_preserves_all_nodes_and_tags(monkeypatch, api):
    root, first, second = object(), object(), object()
    definition = "name.definition.function"
    reference = "name.reference.call"
    expected = [(first, definition), (second, definition), (first, reference)]
    grouped = {definition: [first, second], reference: [first]}
    query = Mock(spec=["captures"])
    if api == "cursor":
        captures = Mock(return_value=grouped)
        cursor = Mock(return_value=SimpleNamespace(captures=captures))
        monkeypatch.setattr(file_map, "QueryCursor", cursor)
    else:
        captures = query.captures
        captures.return_value = grouped if api == "grouped" else iter(expected)
        monkeypatch.setattr(file_map, "QueryCursor", None)

    assert file_map._collect_captures(query, root) == expected
    captures.assert_called_once_with(root)
    if api == "cursor":
        cursor.assert_called_once_with(query)
        query.captures.assert_not_called()


@pytest.mark.parametrize(
    ("query_key", "grammar"),
    [("c_sharp", "csharp"), ("commonlisp", "common_lisp")],
)
def test_file_map_uses_grammar_alias_but_keeps_original_query_key(
    tmp_path, monkeypatch, query_key, grammar
):
    path = tmp_path / "sample"
    path.write_text("source\n", encoding="utf-8")
    root = object()
    node = SimpleNamespace(text="café".encode(), start_point=(0, 0))
    captures = {"name.definition.function": [node], "definition.function": [node]}
    # Simulate a binding with a Query constructor and no Language.query method.
    language = object()
    query = SimpleNamespace(captures=Mock(return_value=captures))
    query_constructor = Mock(return_value=query)
    parser = SimpleNamespace(parse=Mock(return_value=SimpleNamespace(root_node=root)))
    get_language = Mock(return_value=language)
    get_parser = Mock(return_value=parser)
    get_queries = Mock(return_value="query source")
    monkeypatch.setattr(file_map, "filename_to_lang", lambda _: query_key)
    monkeypatch.setattr(tree_sitter, "Query", query_constructor)
    monkeypatch.setattr(file_map, "QueryCursor", None)
    monkeypatch.setattr(file_map, "get_language", get_language)
    monkeypatch.setattr(file_map, "get_parser", get_parser)
    monkeypatch.setattr(file_map, "get_queries_scheme", get_queries)

    mapping = file_map.FileMap(str(path), project_base_path=tmp_path)
    results, _ = mapping.get_query_results()

    get_language.assert_called_once_with(grammar)
    get_parser.assert_called_once_with(grammar)
    get_queries.assert_called_once_with(query_key)
    query_constructor.assert_called_once_with(language, "query source")
    assert results == [{"fname": path.name, "name": "café", "kind": "def", "line": 0}]
