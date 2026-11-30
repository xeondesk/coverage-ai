"""Validate the syntax and name captures of Tree-sitter tag queries."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

DEFAULT_QUERIES_DIR = (
    Path(__file__).resolve().parents[1] / "src/coveragent/lsp_logic/file_map/queries"
)

TOKEN_RE = re.compile(
    r"""
    (?P<SKIP>\s+|;[^\n]*)
    | (?P<LPAREN>\()
    | (?P<RPAREN>\))
    | (?P<LBRACKET>\[)
    | (?P<RBRACKET>\])
    | (?P<STRING>"(?:[^"\\\n]|\\[^\n])*")
    | (?P<CAPTURE>@[-\w.]+)
    | (?P<PREDICATE>\#[-\w.]+[!?]?)
    | (?P<NEGATED_FIELD>![-\w]+)
    | (?P<FIELD>[-\w]+:)
    | (?P<IDENT>[-\w]+(?:/[-\w]+)?)
    | (?P<QUANTIFIER>[?*+])
    | (?P<ANCHOR>\.)
    """,
    re.VERBOSE,
)


class QuerySyntaxError(ValueError):
    def __init__(self, message: str, row: int, column: int):
        self.row = row
        self.column = column
        super().__init__(f"{message} (line {row}, column {column})")


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    row: int
    column: int


def tokenize(source: str) -> list[Token]:
    tokens = []
    offset = 0
    row = column = 1
    while offset < len(source):
        match = TOKEN_RE.match(source, offset)
        if match is None:
            message = (
                "Unterminated string"
                if source[offset] == '"'
                else f"Unexpected character {source[offset]!r}"
            )
            raise QuerySyntaxError(message, row, column)
        kind = match.lastgroup or ""
        value = match.group()
        if kind == "IDENT" and value == "_":
            kind = "WILDCARD"
        if kind != "SKIP":
            tokens.append(Token(kind, value, row, column))
        newlines = value.count("\n")
        if newlines:
            row += newlines
            column = len(value.rsplit("\n", 1)[1]) + 1
        else:
            column += len(value)
        offset = match.end()
    tokens.append(Token("EOF", "", row, column))
    return tokens


PATTERN_STARTS = {"LPAREN", "LBRACKET", "STRING", "WILDCARD"}


class QueryParser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0
        self.captures: list[str] = []
        self.node_captures: list[str] = []

    def current(self) -> Token:
        return self.tokens[self.index]

    def consume(self, expected: Optional[str] = None) -> Token:
        token = self.current()
        if expected is not None and token.kind != expected:
            raise QuerySyntaxError(
                f"Expected {expected}, found {token.kind}", token.row, token.column
            )
        self.index += 1
        return token

    def parse(self) -> dict[str, object]:
        pattern_count = 0
        while self.current().kind != "EOF":
            self.parse_pattern()
            pattern_count += 1
        return {"pattern_count": pattern_count, "captures": self.captures}

    def parse_pattern(self) -> None:
        token = self.current()
        if token.kind == "LPAREN":
            self.parse_parenthesized()
        elif token.kind == "LBRACKET":
            self.parse_alternation()
        elif token.kind in {"STRING", "WILDCARD"}:
            self.consume()
            self.parse_suffixes()
        else:
            raise QuerySyntaxError(
                "Expected a Tree-sitter node pattern", token.row, token.column
            )

    def parse_parenthesized(self) -> None:
        opening = self.consume("LPAREN")
        first = self.current()
        if first.kind in {"IDENT", "WILDCARD"}:
            self.consume()
        elif first.kind in PATTERN_STARTS:
            self.parse_pattern()
        elif first.kind != "EOF":
            raise QuerySyntaxError(
                "Expected a Tree-sitter node pattern", first.row, first.column
            )

        while self.current().kind != "RPAREN":
            token = self.current()
            if token.kind == "EOF":
                raise QuerySyntaxError(
                    "Missing closing parenthesis", opening.row, opening.column
                )
            if token.kind == "ANCHOR":
                self.consume()
            elif token.kind == "FIELD":
                self.consume("FIELD")
                self.parse_pattern()
            elif token.kind == "NEGATED_FIELD":
                self.consume("NEGATED_FIELD")
            elif token.kind == "ANCHOR":
                self.consume("ANCHOR")
            elif token.kind == "PREDICATE":
                self.parse_predicate()
            elif (
                token.kind == "LPAREN"
                and self.tokens[self.index + 1].kind == "PREDICATE"
            ):
                self.consume("LPAREN")
                self.parse_predicate()
            elif token.kind in PATTERN_STARTS:
                self.parse_pattern()
            elif token.kind == "IDENT":
                raise QuerySyntaxError(
                    "Child node types must be parenthesized, quoted, or part of an alternation",
                    token.row,
                    token.column,
                )
            else:
                raise QuerySyntaxError(
                    f"Unexpected token {token.kind}", token.row, token.column
                )

        self.consume("RPAREN")
        self.parse_suffixes()

    def parse_alternation(self) -> None:
        opening = self.consume("LBRACKET")
        entries = 0
        while self.current().kind != "RBRACKET":
            token = self.current()
            if token.kind == "EOF":
                raise QuerySyntaxError(
                    "Missing closing bracket", opening.row, opening.column
                )
            if token.kind not in PATTERN_STARTS:
                raise QuerySyntaxError(
                    "Alternation entries must be node patterns", token.row, token.column
                )
            self.parse_pattern()
            entries += 1
        if entries == 0:
            raise QuerySyntaxError("Empty alternation", opening.row, opening.column)
        self.consume("RBRACKET")
        self.parse_suffixes()

    def parse_predicate(self) -> None:
        self.consume("PREDICATE")
        while self.current().kind != "RPAREN":
            token = self.current()
            if token.kind == "EOF":
                raise QuerySyntaxError(
                    "Missing predicate closing parenthesis", token.row, token.column
                )
            if token.kind == "CAPTURE":
                self.parse_capture()
            elif token.kind in {"STRING", "IDENT", "WILDCARD"}:
                self.consume()
            else:
                raise QuerySyntaxError(
                    f"Unexpected token {token.kind} in predicate",
                    token.row,
                    token.column,
                )
        self.consume("RPAREN")

    def parse_capture(self, node_bound: bool = False) -> None:
        token = self.consume("CAPTURE")
        name = token.value[1:]
        self.captures.append(name)
        if node_bound:
            self.node_captures.append(name)

    def parse_suffixes(self) -> None:
        while self.current().kind in {"CAPTURE", "QUANTIFIER", "ANCHOR"}:
            if self.current().kind == "CAPTURE":
                self.parse_capture(node_bound=True)
            else:
                self.consume()


def validate_source(source: str) -> dict[str, object]:
    parser = QueryParser(tokenize(source))
    result = parser.parse()
    captures = result["captures"]
    if not isinstance(captures, list):
        raise QuerySyntaxError("Invalid captures", 1, 1)
    if not any(
        capture.startswith("name.definition.") or capture.startswith("name.reference.")
        for capture in parser.node_captures
    ):
        raise QuerySyntaxError(
            "No @name.definition.* or @name.reference.* capture found", 1, 1
        )
    return result


def language_from_filename(filename: str) -> str:
    if filename.startswith("tree-sitter-") and filename.endswith("-tags.scm"):
        return filename[len("tree-sitter-") : -len("-tags.scm")]
    if filename.endswith("-tags.scm"):
        return filename[: -len("-tags.scm")]
    return filename.removesuffix(".scm")


def validate_file(path: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "file": path.name,
        "language": language_from_filename(path.name),
        "valid": False,
    }
    try:
        source = path.read_text(encoding="utf-8")
        details = validate_source(source)
    except (OSError, QuerySyntaxError, UnicodeDecodeError) as error:
        if isinstance(error, QuerySyntaxError):
            result["error"] = str(error)
            result["row"] = error.row
            result["column"] = error.column
        else:
            result["error"] = str(error)
        return result
    result.update(details)
    result["valid"] = True
    return result


def validate_directory(queries_dir: Path) -> list[dict[str, object]]:
    if not queries_dir.is_dir():
        raise NotADirectoryError(f"Queries directory does not exist: {queries_dir}")
    return [validate_file(path) for path in sorted(queries_dir.glob("*.scm"))]


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries-dir", type=Path, default=DEFAULT_QUERIES_DIR)
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_argument_parser().parse_args(argv)
    results = validate_directory(args.queries_dir)
    invalid = [entry for entry in results if not entry["valid"]]
    report = {
        "queries_dir": str(args.queries_dir),
        "file_count": len(results),
        "invalid_count": len(invalid),
        "files": results,
    }

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Validated {report['file_count']} query files")
        if invalid:
            print("Query syntax validation failed:")
            for entry in invalid:
                print(f"  - {entry['file']}: {entry['error']}")
        else:
            print("All query files passed Tree-sitter syntax validation")

    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
