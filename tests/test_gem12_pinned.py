"""R10 GEM12 (16 Dec 2026): the boss's Pinned box comes from the build's own Pin buildup alone (no build line turns it on),
and Sitting Duck is credited only the Pins its supported skill makes (real PoB: POE2T29406 / 29410)."""
from __future__ import annotations

from builder.search import conditions, r10_gem11


def test_pinned_box_has_no_text_rule_and_ignores_the_build_lines():
    box = next(c for c in conditions.CONDITIONS if c.var == "conditionEnemyPinned")
    assert box.text == () and box.value_fn is not None  # ("Pinned" is its label, not a text pattern)
    stats = {"Speed": 4.6, "HitChance": 100, "PinBuildupAvg": 25.0, "_main_share": 1.0}
    plain = box.value_fn([], stats)
    named = box.value_fn(["Pinned targets take 20% increased Physical damage", "Hits against Pinned Enemies ..."], stats)
    assert plain == named and plain[0] not in (0, 0.0, False)
    assert box.value_fn([], {**stats, "PinBuildupAvg": 0.0})[0] in (0, 0.0)  # no Pin source: off


class _Build:
    def __init__(self, rows, main=1, part=None):
        self.rows, self.main = rows, main
        if part is not None:
            self.pin_own_part = part

    def call(self, what, **_):
        return {"mainSocketGroup": self.main} if what == "groups" else {"skills": self.rows}


ROWS = [{"name": "Rapid Shot", "group": 1, "supportStats": {r10_gem11.SITTING_DUCK_STAT: 20}}]


def test_sitting_duck_is_scaled_by_the_main_skills_own_share_of_the_pin_fill():
    mods, notes = r10_gem11.sitting_duck_10(_Build(ROWS, part=(0.25, "the main skill's hits fill 25% of the Pin bar")))
    assert mods[0]["value"] == 5 and mods[0]["enemyCondition"] == "Pinned"
    assert "x0.25" in notes[0]["basis"] and "doesn't turn it on" in notes[0]["basis"]
    mods, _ = r10_gem11.sitting_duck_10(_Build(ROWS, part=(1.0, "the main skill's hits fill 100% of the Pin bar")))
    assert mods[0]["value"] == 20
    mods, notes = r10_gem11.sitting_duck_10(_Build(ROWS, part=(0.0, "nothing fills the boss's Pin bar")))
    assert mods == [] and notes[0]["value"] == "+0"
    mods, _ = r10_gem11.sitting_duck_10(_Build(ROWS))  # before the first conditions round: the box is off anyway
    assert mods[0]["value"] == 20
