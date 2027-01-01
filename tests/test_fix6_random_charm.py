"""(U454) "Use a Random Charm when you Deflect a Hit" (Elevore's helmet, the rune Legacy of Elevore): one more trigger of every charm worn."""
from dataclasses import replace

import pytest

from builder.search import boss_hits, flasks

GOLDEN = "\n".join(["Rarity: Unique", "Rite of Passage", "Golden Charm", "Used when you kill a Rare or Unique enemy"])
RUBY = "\n".join(["Rarity: Normal", "Ruby Charm", "Used when you take Fire damage from a Hit"])
CHARM = {"kind": "Charm", "duration": 20, "chargesUsed": 80, "chargesMax": 80}


def gain(**kw):
    return replace(flasks.Charges(), boss_types=("Fire",), **kw)


def test_a_golden_charm_is_used_on_a_lone_boss():
    """0.4 uses a second of its own and a 20 s effect that isn't renewed: up 8 / 9 of the fight."""
    free = gain(charms_free=True, random_charm=0.4)
    assert not flasks.waits_for_a_kill(GOLDEN, free) and flasks.waits_for_a_kill(GOLDEN, gain(charms_free=True))
    assert flasks.uptime(CHARM, free, None, GOLDEN) == pytest.approx(0.4 * 20 / (1 + 0.4 * 20))
    uses, how = flasks.uses_per_second(CHARM, free, GOLDEN, None)
    assert uses == pytest.approx(0.4 / 9) and "Deflect" in how
    assert flasks.uptime(CHARM, gain(charms_free=True), None, GOLDEN) == 0


def test_it_adds_to_the_charms_own_trigger():
    assert flasks.trigger_rate(RUBY, gain(boss_hits=0.5, random_charm=0.1))[0] == pytest.approx(0.6)
    assert flasks.trigger_rate("no trigger", gain(random_charm=0.1)) is None  # (a trigger we can't read: as before)


def test_with_the_rune_alone_its_charges_hold_it():
    paid = gain(charm=1.0, random_charm=0.4)  # (a charge a second: a use in 80 s)
    assert flasks.uses_per_second(CHARM, paid, GOLDEN, None)[0] == pytest.approx(1 / 80)


def test_the_rate_is_the_deflected_hits_over_the_charms_worn(monkeypatch):
    monkeypatch.setattr(boss_hits, "gain_hits", lambda stats: (1.2, "how"))
    data = {"enemySkillTime": 0.7, "deflect": 50.0, "bossDamage": {"Fire": 1.0}}
    assert flasks.Charges.from_bridge(data, random_charms=3).random_charm == pytest.approx(0.2)
    assert flasks.Charges.from_bridge(data).random_charm == 0 == flasks.Charges.from_bridge({**data, "deflect": 0}, random_charms=3).random_charm
    for line in ("Use a Random Charm when you Deflect a Hit", "{enchant}{rune}Use a Random Charm when you Deflect a Hit"):
        assert flasks.RANDOM_CHARM.match(line)
    assert not flasks.RANDOM_CHARM.match("Use a Random Charm when you Dodge Roll")
