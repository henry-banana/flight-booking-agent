import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "flight_agent"


def test_scratch_and_shared_core_do_not_import_framework():
    for path in SRC.rglob("*.py"):
        if any(
            part == "framework" or part == "framework.py"
            for part in path.relative_to(SRC).parts
        ):
            continue
        if path.name in {"compatibility.py", "composition.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = [
            alias.name
            for item in ast.walk(tree)
            if isinstance(item, ast.Import)
            for alias in item.names
        ] + [
            item.module or ""
            for item in ast.walk(tree)
            if isinstance(item, ast.ImportFrom)
        ]
        assert not [
            module
            for module in imports
            if module.startswith(("langgraph", "langchain"))
        ], path
