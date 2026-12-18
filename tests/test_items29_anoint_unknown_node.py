"""ITEMS29 (18 Dec 2026; PARSE19's robustness note via the manager 11:43): one anointable notable PoB's loaded tree
doesn't hold ("unknown passive node 2486", POE2T32866) no longer fails the gear round's whole anoint screen: that notable
is left out with a note (gear.anoint_node_deltas) and shown as a result row (inner.anoint_skip_rows)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.gear import Gear, anoint_node_deltas


class FakeBuild:
    def __init__(self, missing: set[int], error: str = "bridge error: [string \"bridge\"]:2533: unknown passive node {}"):
        self.missing, self.error, self.calls = missing, error, 0

    def node_deltas(self, cases):
        self.calls += 1
        for case in cases:
            if case["add"][0] in self.missing:
                raise RuntimeError(self.error.format(case["add"][0]))
        return [(float(case["add"][0]), {}) for case in cases]


def gear_with(build) -> Gear:
    gear = Gear.__new__(Gear)
    gear.build = build
    return gear


def test_one_unknown_node_is_skipped_with_a_note_and_the_rest_scored():
    gear = gear_with(FakeBuild({2486}))
    keys = [("Iron Reflexes", 10), ("Stars Aligned", 2486), ("Heartstopping", 20)]
    scored, kept = anoint_node_deltas(gear, keys, {"PassivePointsOver": 0})
    assert kept == [("Iron Reflexes", 10), ("Heartstopping", 20)]
    assert [s for s, _ in scored] == [10.0, 20.0]
    assert gear.anoint_skipped == ["anoint Stars Aligned (node 2486) skipped: PoB's loaded tree has no such node"]
    rows = inner.anoint_skip_rows(SimpleNamespace(gear=gear))
    assert rows and rows[0]["label"] == "Anoints not tried" and "Stars Aligned" in rows[0]["basis"]


def test_two_unknown_nodes_and_all_unknown():
    gear = gear_with(FakeBuild({1, 2}))
    scored, kept = anoint_node_deltas(gear, [("A", 1), ("B", 2), ("C", 3)], {})
    assert kept == [("C", 3)] and len(gear.anoint_skipped) == 2
    gear = gear_with(FakeBuild({1}))
    assert anoint_node_deltas(gear, [("A", 1)], {}) == ([], [])


def test_other_errors_still_raise():
    gear = gear_with(FakeBuild({1}, error="bridge error: something else {}"))
    with pytest.raises(RuntimeError):
        anoint_node_deltas(gear, [("A", 1)], {})
    # an unknown node that isn't one of the batch's: raised too
    gear = gear_with(FakeBuild({1}, error="unknown passive node 999 ({})"))
    with pytest.raises(RuntimeError):
        anoint_node_deltas(gear, [("A", 1)], {})


def test_no_skip_no_row():
    assert inner.anoint_skip_rows(SimpleNamespace(gear=SimpleNamespace())) == []
