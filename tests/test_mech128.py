"""MECH128: Frost Nexus' Chilled Ground on its OWN skills' Freezes ("Supported Skills create Chilled Ground for {0}
seconds when they Freeze an Enemy"): a side group's Frost Nexus counts (an UNDERCOUNT before: 0), and a main one no longer
takes the Freezes other groups' hits cause (an OVERCOUNT before)."""
import pytest

from builder.search import conditions as c
from builder.search import models

MAIN = {"Speed": 1.0, "HitChance": 100.0, "FreezeBuildupAvg": 10.0}  # (0.1 bars a second from the main skill)


def test_a_main_frost_nexus_alone_takes_every_freeze():
    share, how = c.frost_nexus_share(MAIN, True, ())
    assert share == pytest.approx(1.0) and "100%" in how


def test_a_main_frost_nexus_takes_only_its_share_of_the_bar():
    stats = {**MAIN, "_buildup_others": {"Freeze": 0.3, c.FREEZE_BY_GROUP: {2: 0.3}}}
    share, how = c.frost_nexus_share(stats, True, ())
    assert share == pytest.approx(0.25) and "MEDIUM" in how


def test_a_side_frost_nexus_takes_its_own_groups_share():
    stats = {**MAIN, "_buildup_others": {"Freeze": 0.3, c.FREEZE_BY_GROUP: {2: 0.2, 3: 0.1}}}
    share, how = c.frost_nexus_share(stats, False, (2, 4))
    assert share == pytest.approx(0.5) and "group 2's" in how and "group 4 with it adds no Freeze buildup" in how
    assert c.frost_nexus_share(stats, False, (5,))[0] == 0.0


def test_the_side_frost_nexus_lays_chilled_ground(monkeypatch):
    monkeypatch.setattr(models, "buildup_rate", lambda stats, kind: 0.1)
    monkeypatch.setattr(models, "immobilise_duration", lambda stats, kind: 1.0)
    monkeypatch.setattr(c, "ground_stay", lambda stats, radius, seconds, per_second, still=0.0: (1.0, 1.0, ""))
    stats = {**MAIN, "_buildup_others": {"Freeze": 0.1, c.FREEZE_BY_GROUP: {2: 0.1}}}
    assert c.chilled_ground(stats, [], set())[0] == 0.0  # (no Frost Nexus anywhere)
    side, how = c.chilled_ground(stats, [], set(), None, (2,))
    whole = c.chilled_ground(stats, [], {c.FROST_NEXUS}, None, (2,))[0]
    assert 0 < side < whole and "50% of the boss's Freezes" in how


def test_buildup_others_keeps_each_groups_freeze_fill():
    rows = {2: {"name": "Frostbolt", "FreezeBuildupAvg": 10.0, "speed": 2.0, "triggered": True, "HitChance": 100},
            (3, 2): {"name": "Comet", "FreezeBuildupAvg": 50.0, "speed": 0.1, "triggered": True, "HitChance": 100}}
    groups = [{"index": 2, "gems": [{"name": "Frostbolt"}]}, {"index": (3, 2), "gems": [{"name": "Comet"}]}]
    out = c.buildup_others(rows, groups, {"Frostbolt", "Comet"}, 1)
    assert out[c.FREEZE_BY_GROUP] == pytest.approx({2: 0.2, 3: 0.05}) and out["Freeze"] == pytest.approx(0.25)
