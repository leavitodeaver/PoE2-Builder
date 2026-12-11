"""(GGG3, BUILDTEST7 F4b) An ascendancy note's point count on PoB's tree 1_0 is PoB's own (pointBudget), not the preview's
cost table: bt5's Master at Arms noted "6 of 8" while PoB counted 7 (3 choose-one nodes, 3 small nodes and Warband:
Introduction; its 3 options cost nothing). Pure: a stand-in build."""
from __future__ import annotations

from builder.preview import master_at_arms


class _Build:
    def __init__(self, budget):
        self.budget = budget

    def call(self, method, **_):
        assert method == "pointBudget"
        if self.budget is None:
            raise RuntimeError("no bridge")
        return self.budget


def test_real_allocation_reads_pobs_count():
    build = _Build({"ascendancyUsed": 7, "ascendancy": 8, "used": 100, "passives": 120})
    text = master_at_arms.points_text(build, {"real": True}, 6, 8)
    assert text.startswith("7 of 8 points") and "PoB's count" in text


def test_virtual_allocation_keeps_its_own_count():
    build = _Build({"ascendancyUsed": 0, "ascendancy": 8})
    assert master_at_arms.points_text(build, {"formative": "x"}, 6, 8) == "6 of 8 points"


def test_no_bridge_falls_back():
    assert master_at_arms.points_text(_Build(None), {"real": True}, 6, 8) == "6 of 8 points"


def test_both_notes_use_it():
    from builder import ROOT

    for name in ("master_at_arms", "knight"):
        text = (ROOT / "builder" / "preview" / f"{name}.py").read_text(encoding="utf-8")
        assert "points_text(build, alloc, points(alloc), POINTS)" in text, name
