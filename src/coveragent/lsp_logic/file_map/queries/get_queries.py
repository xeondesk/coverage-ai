import os
from pathlib import Path

# Languages reported by filename_to_lang under a different name than their
# query files / grammars (e.g. ".cs" files report "csharp", query file is
# "c_sharp").
LANGUAGE_ALIASES = {
    "csharp": "c_sharp",
}


def _language_candidates(lang: str):
    yield lang
    alias = LANGUAGE_ALIASES.get(lang)
    if alias and alias != lang:
        yield alias


def get_queries_scheme(lang: str) -> str:
    """
    Get query scheme for a language.
    This function now supports dynamic updates through the QueryManager.
    """
    try:
        # Try to use the global query manager if available
        try:
            from coveragent.lsp_logic.file_map.query_manager import (
                get_global_query_manager,
            )

            manager = get_global_query_manager()
            for candidate in _language_candidates(lang):
                query = manager.get_query(candidate)
                if query:
                    return query
        except ImportError:
            # QueryManager not available, fall back to static loading
            pass

        # Load the relevant queries (fallback method)
        curr_path = Path(__file__).parent

        for candidate in _language_candidates(lang):
            # Try tree-sitter-{lang}-tags.scm first (standard naming)
            path = os.path.join(curr_path, f"tree-sitter-{candidate}-tags.scm")
            if os.path.exists(path):
                with open(path, "r") as f:
                    return f.read()

            # Try {lang}-tags.scm naming (for zig and other languages)
            path = os.path.join(curr_path, f"{candidate}-tags.scm")
            if os.path.exists(path):
                with open(path, "r") as f:
                    return f.read()

        return ""
    except (KeyError, FileNotFoundError):
        return ""
