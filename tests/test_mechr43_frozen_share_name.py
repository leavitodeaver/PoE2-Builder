"""MECHR43: the share of the fight the boss Freezes you (`frozen`, from boss_hits.chill_and_freeze_on_you) reaches
recovery.frozen_bleeding_lines as a number. Before, the Time Freeze block rebound `frozen` with a walrus to
Build.time_freeze (None or a tuple), so every "while Frozen" Armour / Life regeneration line crashed Assumptions.apply
(real PoB POE2T34661: "Regenerate 10% of maximum Life per second while Frozen" -> TypeError in frozen_bleeding_lines)."""

import ast
from pathlib import Path

from builder.search import recovery

ASSUMPTIONS = Path(__file__).resolve().parents[1] / "builder" / "search" / "assumptions.py"


def _function_calling(name: str) -> ast.FunctionDef:
    tree = ast.parse(ASSUMPTIONS.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and any(
                isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == name
                for c in ast.walk(node)):
            return node
    raise AssertionError(f"no function calls {name}")


def test_frozen_is_bound_only_by_the_chill_and_freeze_reader():
    fn = _function_calling("frozen_bleeding_lines")
    binders = []
    for node in ast.walk(fn):
        if isinstance(node, ast.NamedExpr) and node.target.id == "frozen":
            binders.append(("walrus", node.lineno))
        if isinstance(node, ast.Assign):
            for target in node.targets:
                names = [t.id for t in ast.walk(target) if isinstance(t, ast.Name)]
                if "frozen" in names:
                    call = node.value.func.attr if isinstance(node.value, ast.Call) and isinstance(
                        node.value.func, ast.Attribute) else None
                    binders.append((call, node.lineno))
        if isinstance(node, (ast.For, ast.comprehension)) and any(
                isinstance(t, ast.Name) and t.id == "frozen" for t in ast.walk(node.target)):
            binders.append(("loop", getattr(node, "lineno", 0)))
    call = min(c.lineno for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
               and c.func.attr == "frozen_bleeding_lines")
    # (the method goes on long after the call; later, unrelated `frozen` names don't reach it)
    assert [b[0] for b in binders if b[1] < call] == ["chill_and_freeze_on_you"], binders


def test_frozen_lines_take_the_share_as_a_number():
    mods, rows = recovery.frozen_bleeding_lines(
        ["Regenerate 10% of maximum Life per second while Frozen", "+500 to Armour while Frozen"], 0.2, (0.0, "none"))
    assert [(m["line"], round(m["scale"], 6)) for m in mods] == [("Regenerate 1% of maximum Life per second", 2.0)]
    assert any("while Frozen" in r["label"] for r in rows)
    mods0, _ = recovery.frozen_bleeding_lines(["Regenerate 10% of maximum Life per second while Frozen"], 0.0,
                                              (0.0, "none"))
    assert mods0 == []
