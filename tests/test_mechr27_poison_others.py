"""MECHR27 (GEMR26's note): the boss's Poisoned share counts the build's other groups' Poisons
(conditions.poison_others), not the main skill's chance alone (an UNDERCOUNT: 0 where only a side skill Poisons)."""
from __future__ import annotations

import pytest

from builder.search import conditions as c


GROUPS = [{"index": 1, "gems": [{"name": "Main"}]}, {"index": 2, "gems": [{"name": "Side"}]},
          {"index": 3, "gems": [{"name": "Trig"}]}, {"index": 4, "gems": [{"name": "Zero"}]},
          {"index": 5, "gems": [{"name": "Pet"}]}]
ROW = {"HitChance": 80.0, "CritChance": 50.0, "PoisonChanceOnHit": 20.0, "PoisonChanceOnCrit": 60.0,
       "PoisonDPS": 100.0, "PoisonDuration": 3.0}
ROWS = {1: {**ROW, "name": "Main", "cooldown": 1.0},  # (the main group: left out)
        2: {**ROW, "name": "Side", "cooldown": 2.0},
        3: {**ROW, "name": "Trig", "triggered": True, "speed": 1.5},
        4: {**ROW, "name": "Zero", "cooldown": 1.0, "PoisonDPS": 0.0},  # (a 0-magnitude Poison: left out)
        5: {"name": "Pet", "triggered": True, "speed": 1.0, "PoisonChanceOnHit": 100.0}}  # (a minion row: no PoisonDPS)
HITTERS = {"Side", "Trig", "Zero", "Pet"}


def test_poison_others_rows():
    found, how = c.poison_others(ROWS, GROUPS, HITTERS, 1)
    # chance a hit = 0.5 x 20% + 0.5 x 60% = 40%; hits = uses x 80%
    assert found == [("Side", pytest.approx(0.4), pytest.approx(0.4), 3.0),
                     ("Trig", pytest.approx(1.2), pytest.approx(0.4), 3.0),
                     ("Pet", pytest.approx(1.0), pytest.approx(1.0), c.AILMENT_DURATION["Poison"])]
    assert "Side's Poisons" in how and "PoB's trigger rate" in how
    assert c.poison_others({}, GROUPS, HITTERS, 1) == ([], "")


def test_side_poison_raises_poisoned_share():
    main = {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 0.0, "PoisonDuration": 2.0}
    assert c.ailment_uptime(main, "Poison") == 0.0
    side = [("Side", 1.0, 0.5, 4.0)]
    up = c.ailment_uptime({**main, "_ailment_others": {"Poison": side}}, "Poison")
    assert 0.5 < up <= 1.0
    # with a main chance too the share only grows
    both = c.ailment_uptime({**main, "PoisonChancePerHit": 20.0, "_ailment_others": {"Poison": side}}, "Poison")
    assert both >= up


def test_bleed_others_rows():
    """MECHR27 item 2: the Bleed twin (BleedChancePerHit, BleedDuration, the BleedDPS gate)."""
    rows = {1: {"name": "Main", "cooldown": 1.0, "BleedChancePerHit": 50.0, "BleedDPS": 10.0},
            2: {"name": "Side", "cooldown": 2.0, "HitChance": 80.0, "BleedChancePerHit": 50.0, "BleedDPS": 10.0,
                "BleedDuration": 5.0},
            4: {"name": "Zero", "cooldown": 1.0, "BleedChancePerHit": 50.0, "BleedDPS": 0.0}}
    found, how = c.bleed_others(rows, GROUPS, HITTERS, 1)
    assert found == [("Side", pytest.approx(0.4), pytest.approx(0.5), 5.0)]
    assert "Side's Bleeds" in how
    up = c.ailment_uptime({"Speed": 1.0, "HitChance": 100.0, "BleedChancePerHit": 0.0, "_ailment_others": {"Bleed": found}},
                          "Bleed")
    assert up > 0.5
