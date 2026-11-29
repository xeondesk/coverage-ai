"""Validate Tree-sitter tag query files without loading language grammars."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

DEFAULT_QUERIES_DIR = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "coveragent"
    / "lsp_logic"
    / "file_map"
    / "queries"
)


class QuerySyntaxError(ValueError):
    def __init__(self, message: str, row: int, column: int) -> None:
        super().__init__(f"{message} at line {row}, column {column}")
        self.message = message
        self.row = row
        self.column = column


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    row: int
    column: int


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    row = 1
    column = 1
    index = 0
    length = len(source)

    def advance(text: str) -> None:
        nonlocal row, column
        for char in text:
            if char == "\n":
                row += 1
                column = 1
            else:
                column += 1

    def ident_char(char: str) -> bool:
        return char.isalnum() or char in "_-"

    while index < length:
        char = source[index]
        token_row, token_column = row, column

        if char in " \t\r":
            index += 1
            advance(char)
            continue

        if char == "\n":
            index += 1
            advance(char)
            continue

        if char == ";":
            while index < length and source[index] != "\n":
                index += 1
                advance(source[index - 1])
            continue

        if char == '"':
            start = index
            index += 1
            while index < length:
                if source[index] == "\\" and index + 1 < length:
                    index += 2
                    continue
                if source[index] == '"':
                    index += 1
                    break
                index += 1
            else:
                raise QuerySyntaxError("Unterminated string", token_row, token_column)
            text = source[start:index]
            tokens.append(Token("STRING", text, token_row, token_column))
            advance(text)
            continue

        if char == "(" and index + 1 < length and source[index + 1] == "#":
            start = index
            index += 2
            while index < length and (
                source[index].isalnum() or source[index] in "_?!-"
            ):
                index += 1
            text = source[start:index]
            tokens.append(Token("PREDICATE", text, token_row, token_column))
            advance(text)
            continue

        if char == "@":
            start = index
            index += 1
            while index < length and (
                ident_char(source[index]) or source[index] == "."
            ):
                index += 1
            text = source[start:index]
            tokens.append(Token("CAPTURE", text, token_row, token_column))
            advance(text)
            continue

        if char == "!":
            start = index
            index += 1
            while index < length and ident_char(source[index]):
                index += 1
            text = source[start:index]
            kind = "NEGATED_FIELD" if len(text) > 1 else "IDENT"
            tokens.append(Token(kind, text, token_row, token_column))
            advance(text)
            continue

        if char.isalpha() or char == "_":
            start = index
            while index < length and ident_char(source[index]):
                index += 1
            text = source[start:index]
            if index < length and source[index] == ":":
                index += 1
                kind = "FIELD"
                advance(text + ":")
            else:
                kind = "IDENT"
                advance(text)
            tokens.append(Token(kind, text, token_row, token_column))
            continue

        if char == "(":
            kind = "LPAREN"
        elif char == ")":
            kind = "RPAREN"
        elif char == "[":
            kind = "LBRACKET"
        elif char == "]":
            kind = "RBRACKET"
        elif char in "*+?":
            kind = "QUANTIFIER"
        elif char == ".":
            kind = "ANCHOR"
        else:
            raise QuerySyntaxError(
                f"Unexpected character {char!r}", token_row, token_column
            )

        index += 1
        tokens.append(Token(kind, char, token_row, token_column))
        advance(char)

    tokens.append(Token("EOF", "", row, column))
    return tokens


class QueryParser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.index = 0
        self.captures: list[str] = []
        self.pattern_count = 0

    def current(self) -> Token:
        return self.tokens[self.index]

    def consume(self, kind: Optional[str] = None) -> Token:
        token = self.current()
        if kind is not None and token.kind != kind:
            raise QuerySyntaxError(
                f"Expected {kind}, found {token.kind}", token.row, token.column
            )
        if token.kind != "EOF":
            self.index += 1
        return token

    def parse(self) -> dict[str, object]:
        while self.current().kind != "EOF":
            token = self.current()
            if token.kind == "LPAREN":
                self.parse_pattern()
            elif token.kind == "LBRACKET":
                self.parse_alternation()
            elif token.kind == "STRING":
                self.parse_pattern()
            else:
                raise QuerySyntaxError(
                    "Expected a Tree-sitter node pattern", token.row, token.column
                )
            self.pattern_count += 1
        return {
            "pattern_count": self.pattern_count,
            "captures": list(self.captures),
        }

    def parse_pattern(self) -> None:
        token = self.current()
        if token.kind == "LBRACKET":
            self.parse_alternation()
            return
        if token.kind == "STRING":
            self.consume("STRING")
            self.parse_suffixes()
            return
        if token.kind != "LPAREN":
            raise QuerySyntaxError(
                "Expected a Tree-sitter node pattern", token.row, token.column
            )

        opening = self.consume("LPAREN")
        if self.current().kind == "IDENT":
            self.consume("IDENT")
        while self.current().kind != "RPAREN":
            token = self.current()
            if token.kind == "EOF":
                raise QuerySyntaxError(
                    "Missing closing parenthesis", opening.row, opening.column
                )
            if token.kind in {"LPAREN", "LBRACKET", "STRING"}:
                self.parse_pattern()
            elif token.kind == "FIELD":
                self.consume("FIELD")
                self.parse_pattern()
            elif token.kind == "NEGATED_FIELD":
                self.consume("NEGATED_FIELD")
            elif token.kind == "ANCHOR":
                self.consume("ANCHOR")
            elif token.kind == "PREDICATE":
                self.parse_predicate()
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
            if token.kind not in {"LPAREN", "LBRACKET", "STRING"}:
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
            elif token.kind in {"STRING", "IDENT"}:
                self.consume()
            else:
                raise QuerySyntaxError(
                    f"Unexpected token {token.kind} in predicate",
                    token.row,
                    token.column,
                )
        self.consume("RPAREN")

    def parse_capture(self) -> None:
        token = self.consume("CAPTURE")
        self.captures.append(token.value[1:])

    def parse_suffixes(self) -> None:
        while self.current().kind in {"CAPTURE", "QUANTIFIER", "ANCHOR"}:
            if self.current().kind == "CAPTURE":
                self.parse_capture()
            else:
                self.consume()


def validate_source(source: str) -> dict[str, object]:
    result = QueryParser(tokenize(source)).parse()
    captures = result["captures"]
    if not isinstance(captures, list):
        raise QuerySyntaxError("Invalid captures", 1, 1)
    if not any(
        capture.startswith("name.definition.") or capture.startswith("name.reference.")
        for capture in captures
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
