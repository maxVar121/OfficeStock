"""Подсчёт строк исходников OfficeStock по каталогам проекта."""

import ast
from pathlib import Path
import re
import tokenize


ROOT = Path(__file__).resolve().parents[1]
WEB_TOKENS = re.compile(r"""/\*[\s\S]*?\*/|//[^\n]*|"(?:(?:\\[\s\S])|[^"\\])*"|'(?:(?:\\[\s\S])|[^'\\])*'|`(?:(?:\\[\s\S])|[^`\\])*`""")
IGNORED_PYTHON = {tokenize.COMMENT, tokenize.ENCODING, tokenize.ENDMARKER, tokenize.INDENT,
                  tokenize.DEDENT, tokenize.NEWLINE, tokenize.NL}


def python_lines(path: Path) -> int:
    with tokenize.open(path) as source:
        tree = ast.parse(source.read())
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            doc = node.body[0]
            docs.update(range(doc.lineno, doc.end_lineno + 1))
    with path.open("rb") as source:
        lines = set()
        for token in tokenize.tokenize(source.readline):
            if token.type not in IGNORED_PYTHON:
                lines.update(range(token.start[0], token.end[0] + 1))
    return len(lines - docs)


def web_lines(path: Path) -> int:
    source = path.read_text(encoding="utf-8-sig")
    stripped = WEB_TOKENS.sub(
        lambda match: "\n" * match[0].count("\n") if match[0].startswith(("/*", "//")) else match[0],
        source,
    )
    return sum(bool(line.strip()) for line in stripped.splitlines())


def files(directory: str, *suffixes: str) -> set[Path]:
    return {path for path in (ROOT / directory).rglob("*") if path.suffix in suffixes and "__pycache__" not in path.parts}


def count(group: set[Path]) -> int:
    return sum(python_lines(path) if path.suffix == ".py" else web_lines(path) for path in group)


def main() -> None:
    auxiliary = {ROOT / path for path in ("backend/app/create_user.py", "backend/app/seed_demo.py",
                                          "frontend/vite.config.ts", "frontend/playwright.config.ts")}
    backend = count(files("backend/app", ".py") - auxiliary)
    frontend = count(files("frontend/src", ".ts", ".tsx") - {ROOT / "frontend/src/vite-env.d.ts"})
    css = count(files("frontend/src", ".css"))
    tests = count(files("tests", ".py") | files("frontend/tests", ".py", ".ts"))
    support = count(files("backend/migrations", ".py") | files("scripts", ".py") | auxiliary)
    for name, value in (("Backend Python", backend), ("Frontend TS/TSX", frontend), ("CSS", css),
                        ("Tests", tests), ("Migrations and scripts", support), ("Core", backend + frontend)):
        print(f"{name}: {value}")


if __name__ == "__main__":
    main()
