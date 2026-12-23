"""(SEARCHB50 row 16, FRESH1's D40) A skill goes in at the level the character can use: every set-up put it in at level 20, which needs
character level 90. No PoB."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.gems import Gems, entry_level, entry_levels

SEARCH = Path(inner.__file__).parent


class FakeBuild:
    """PoB's requirement rows as the 1.0 table has them: gem level 8 needs character level 30, 20 needs 90."""

    ROWS = [{"level": gem, "levelRequirement": need, "str": 0, "dex": 0, "int": 0}
            for gem, need in ((1, 0), (7, 26), (8, 30), (14, 60), (18, 78), (19, 84), (20, 90))]

    def __init__(self, level):
        self.ctx, self.calls = SimpleNamespace(level=level), []

    def call(self, method, names, maxLevel):
        assert method == "gemRequirements" and maxLevel == 20
        self.calls.append(list(names))
        return {"gems": {n: self.ROWS if n != "Unknown" else [] for n in names}}


@pytest.mark.parametrize("character, gem", [(1, 1), (30, 8), (60, 14), (80, 18), (85, 19), (90, 20), (95, 20)])
def test_a_gem_goes_in_at_the_level_the_character_can_use(character, gem):
    assert entry_level(FakeBuild(character), "Spark") == gem


def test_the_levels_are_read_once_and_together():
    build = FakeBuild(30)
    assert entry_levels(build, ["Spark", "Arc", "Spark"]) == {"Spark": 8, "Arc": 8}
    gems = Gems.__new__(Gems)
    gems.build = build
    assert gems.entry_level("Arc") == 8 and build.calls == [["Spark", "Arc"]]


def test_a_gem_with_no_requirement_rows_keeps_the_old_level():
    assert entry_level(FakeBuild(30), "Unknown") == 20
    assert entry_level(SimpleNamespace(), "Spark") == 20  # (a stand-in build with no bridge)


def test_no_set_up_puts_a_skill_in_at_level_20_any_more():
    """Every `"level": GEM_LEVEL` a group or a what-if is made with, in the search's files: the two left are the default of gem_list (a
    gem the group already holds keeps its own level, and the main skill is in it from the set-up on) and the Soul Crystal, no gem."""
    left = []
    for path in sorted(SEARCH.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if path.stat().st_size < 3_000_000 else ():
            if isinstance(node, ast.Dict):
                left += [path.name for k, v in zip(node.keys, node.values)
                         if isinstance(k, ast.Constant) and k.value == "level" and isinstance(v, ast.Name) and v.id == "GEM_LEVEL"]
    assert left == ["gems.py", "gems.py"]
