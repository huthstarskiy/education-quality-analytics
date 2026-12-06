"""Подсчет содержательных строк исходного кода приложения."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def documentation_lines(source):
    result = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            statement = node.body[0]
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str):
                result.update(range(statement.lineno, statement.end_lineno + 1))
    return result


def count_file(path):
    source = path.read_text(encoding="utf-8")
    docs = documentation_lines(source) if path.suffix == ".py" else set()
    # Исключаем пустые строки, комментарии, документацию и строки из скобок.
    return sum(
        1 for number, line in enumerate(source.splitlines(), start=1)
        if number not in docs and line.strip() and not line.lstrip().startswith(("#", "//", "/*", "*"))
        and re.search(r"[\w]", line)
    )


def main():
    paths = sorted((ROOT / "eduquality").rglob("*.py")) + [ROOT / "main.py", ROOT / "wsgi.py"]
    paths += sorted((ROOT / "eduquality" / "static").glob("*.js"))
    total = 0
    for path in paths:
        number = count_file(path)
        total += number
        print(f"{path.relative_to(ROOT)}: {number}")
    print(f"Всего содержательных строк: {total}")
    print("Не учитываются HTML, CSS, SQL-схема, файлы данных, тесты, документация и ноутбук.")


if __name__ == "__main__":
    main()
