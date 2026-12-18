"""MECHR14: no class in builder/search defines one method name twice (MECHR8's side_uses shadowed MECHD17's, so Bitter
Dead's rune / Mana Drain / Feast of Flesh / Descent called the wrong one: a TypeError on POE2T31216's Bitter Dead)."""

import ast
import inspect
from pathlib import Path

import builder.search
from builder.search.assumptions import Assumptions


def test_side_uses_is_mechd17s():
    params = list(inspect.signature(Assumptions.side_uses).parameters)
    assert params[:4] == ["self", "name", "group", "main"]
    assert list(inspect.signature(Assumptions.side_named_uses).parameters) == ["self", "main", "names", "rows"]  # (MECHR38: rows)


def test_no_method_defined_twice_in_a_class():
    found = []
    for path in sorted(Path(builder.search.__file__).parent.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                seen = set()
                for f in node.body:
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if f.name in seen and not any(isinstance(d, ast.Attribute) for d in f.decorator_list):
                            found.append(f"{path.name}:{f.lineno} {node.name}.{f.name}")
                        seen.add(f.name)
    assert found == []
