            elif token.kind == "FIELD":
                self.consume("FIELD")
                self.parse_pattern()
            elif token.kind == "NEGATED_FIELD":
                self.consume("NEGATED_FIELD")
            elif token.kind == "PREDICATE":
                self.parse_predicate()
            elif token.kind in {"LPAREN", "LBRACKET", "STRING"}:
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
                raise QuerySyntaxError("Missing predicate closing parenthesis", token.row, token.column)
            if token.kind == "CAPTURE":
                self.parse_capture()
            elif token.kind in {"STRING", "IDENT"}:
                self.consume()
            else:
                raise QuerySyntaxError(
                    f"Unexpected token {token.kind} in predicate", token.row, token.column
                )
        self.consume("RPAREN")

    def parse_capture(self) -> None:
        token = self.consume("CAPTURE")
        self.captures.append(token.value)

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
  
