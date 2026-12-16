"""PARSE8: the 1.0 item lines lane (Sorrowshroud's infinite Shades)."""
from __future__ import annotations

import math

import pytest

from builder.preview import stealth


class _Build:
    def __init__(self, texts):
        self.texts = texts

    def call(self, name, **_):
        assert name == "sourceLines"
        return {"lines": [{"text": t, "source": "item:Body Armour"} for t in self.texts]}


def test_infinite_shade_duration_fills_the_shade_limit():
    seconds, part, how = stealth.shade_inputs(_Build(["Shade duration is infinite"]))
    assert math.isinf(seconds) and part == stealth.SHADE_DAMAGE and "Shade Limit binds" in how
    assert stealth.shade_inputs(_Build(["+10 to Strength"]))[0] == stealth.SHADE_SECONDS
    # one Shade every 10 s: 1 alive at 6 s, the whole limit when they never expire
    assert stealth.shades_alive(10, 6.0) == 1 and stealth.shades_alive(10, math.inf) == 3
    assert stealth.shades_alive(10, math.inf, limit=5) == 5 and stealth.shades_alive(0, math.inf) == 0
    # no Hits: the limit; Hits still kill them (one Hit each, a Hit before every Ambush: none)
    assert stealth.shades_at_ambush(10, 1, 0, 0, seconds=math.inf) == 3.0
    assert stealth.shades_at_ambush(10, 1, 1000, 1000, seconds=math.inf) == pytest.approx(3.0)
    assert stealth.shades_at_ambush(1, 0.5, 0.5, 1, seconds=math.inf) == 0.0
    assert stealth.shades_at_ambush(10, 1, 3, 3, seconds=math.inf) >= stealth.shades_at_ambush(10, 1, 3, 3)


# --- the two Full-Life lines on the existing window (conditions.opening_blow_frozen / _dazed) ---------------------------
from builder.search import conditions  # noqa: E402

FREEZE = "Freezes targets with Opening Blows"
DAZE = "Hits Daze enemies that are on full life"


def test_opening_blow_freeze_holds_the_window_and_one_freeze_after():
    stats = {"_main_types": {"Attack", "Melee"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0,
             "Speed": 2.0, "HitChance": 100}
    up, how = conditions.opening_blow_frozen([FREEZE], stats)
    assert up == pytest.approx(0.10 + 4.0 / 40.0) and "Opening Blow window" in how
    # a Spell main can't hit with the weapon; no fight length; no line: 0
    assert conditions.opening_blow_frozen([FREEZE], {**stats, "_main_types": {"Spell"}})[0] == 0
    assert conditions.opening_blow_frozen([FREEZE], {**stats, "_daze_fight_seconds": 0})[0] == 0
    assert conditions.opening_blow_frozen(["x"], stats) == (0.0, "")
    # the Frozen box adds it to no buildup at all
    got = conditions._immobilised("Freeze", "Frozen")([FREEZE], stats)
    assert got[0] is True and got[2] == pytest.approx(0.2)


def test_daze_on_full_life_line_reads_as_opening_move():
    stats = {"_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0, "Speed": 2.0, "HitChance": 100,
             "_main_skill": "Boneshatter"}
    got = conditions._dazed([DAZE], stats)
    assert got[0] is True and got[2] == pytest.approx(0.10 + conditions.DAZE_SECONDS / 40.0)
    assert "Hits Daze enemies on full life" in got[1]
    assert conditions._dazed([DAZE], {**stats, "_daze": {"cannot": True}})[0] in (0.0, False)
    assert conditions._dazed(["x"], stats) == (0.0, "")


def test_opening_blow_freeze_reaches_every_frozen_share_reader():
    # (the manager 08:27 item 1) the share rides on models.immobilised_share, so the direct readers see it once
    from builder.search import assumptions, models

    key = models.OPENING_FREEZE_KEY
    stats = {"Speed": 2.0, "HitChance": 100, key: (0.2, "Opening Blows")}
    assert models.immobilised_share(stats, "Freeze")[0] == pytest.approx(0.2)
    assert models.immobilised_share(stats, "Electrocute")[0] == 0.0  # (Freeze only)
    assert models.immobilised_share({"Speed": 2.0}, "Freeze") == (0.0, "")
    share, how = assumptions.elemental_ailment_share(stats)
    assert share == pytest.approx(0.2) and "Frozen 20%" in how

    class _B:  # dazed_stats carries the resolver's published share to Assumptions' stats
        opening_freeze = (0.2, "x")

        def call(self, name, **_):
            return {"input": {}} if name == "getConfig" else {}

        def main_group(self):
            return None
    assert models.dazed_stats(_B())[key] == (0.2, "x")
    # the Frozen box: computed once from the line when evidence's key is absent, never added twice when present
    base = {"_main_types": {"Attack"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0,
            "Speed": 2.0, "HitChance": 100}
    box = conditions._immobilised("Freeze", "Frozen")
    assert box([FREEZE], base)[2] == pytest.approx(0.2)
    assert box([FREEZE], {**base, key: conditions.opening_blow_frozen([FREEZE], base)})[2] == pytest.approx(0.2)


def test_sorrowshroud_shades_unharmed_without_a_helmet():
    # (the manager 08:27 item 2) "Shades cannot be damaged by enemies while you have no Equipped Helmet"
    from builder.preview import infiltrator

    line = "Shades cannot be damaged by enemies while you have no Equipped Helmet"

    class _B(_Build):
        def __init__(self, texts, helmet):
            super().__init__(texts)
            self.equipped = {"Helmet": object()} if helmet else {"Body Armour": object()}
            self.slots = {"Helmet": "Rarity: Rare"} if helmet else {}

        def call(self, name, **kw):
            return {"slots": self.slots} if name == "equipped" else super().call(name, **kw)

    assert infiltrator.unharmed_shades(_B([line], helmet=False))
    assert not infiltrator.unharmed_shades(_B([line], helmet=True))
    assert not infiltrator.unharmed_shades(_B(["+10 to Strength"], helmet=False))
    # never killed: the Shades at an Ambush and the soaked share read them as living their duration
    kill = infiltrator.SHADES_UNHARMED
    assert stealth.shades_at_ambush(2, 0.5, 0.5, kill) == stealth.shades_at_ambush(2, 0.5, 0, 0)
    assert infiltrator.perfect_crime_share(1.0, 5.0, kill, 6.0, 3) > infiltrator.perfect_crime_share(1.0, 5.0, 1, 6.0, 3)
