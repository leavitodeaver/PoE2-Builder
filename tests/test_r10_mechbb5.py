"""MECHBB5 (R10 MECH-B2): the TRAIN172 fix round's tests (AUDIT66 A66-49 / A66-69 / A66-73 / A66-75, AUDIT65
A65-171 / A65-185 / A65-191). The lane's Forge Hammer, Rolling Slam and Spirit Vessel tests come with 81e70dc86 /
04cc09273 / 77b183185 (TRAIN173)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


def test_a66_49_gas_grenades_1_0_cloud_grows_once_through_ramp16s_hook():
    import math
    from builder.search import bosses
    boss = next(({"_boss": n} for n in getattr(bosses, "PRESETS", []) if bosses.relocations({"_boss": n}, gain=False)[0] > 0),
                {"_boss": bosses.DEFAULT})
    if bosses.relocations(boss, gain=False)[0] <= 0:
        pytest.skip("no moving preset")
    before = (bosses.stay_share(boss, 1.8, 3.0)[0], bosses.stay_share(boss, 1.8, 6.0)[0],
              bosses.stay_share(boss, 1.8, 2.0)[0], "x", -math.log(max(bosses.still_there(boss, 1.8, 1.0)[0], 1e-12)))
    grown = models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before, (30.0, 100.0, "radius"))
    # the same as the shares of the radius-growing cloud itself, from the 1.8 m landing radius: grown once
    rate, metres, _ = bosses.relocations(boss, gain=False)
    body = bosses.hit_radius(boss)[0]
    assert grown[1] == pytest.approx(models.cloud_grown_share(1.8, 6.0, 30.0, 100.0, rate, metres, body, "radius"))
    assert "GROWS 30% radius a second to +100% (1.8 m -> 3.6 m" in grown[3]
    # 0.5's own (RAMP16's area reading) unchanged without the override
    assert "20% area" in models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before)[3]


class _FlareBuild:
    """A fake build: group 1 [Fireball, Mana Flare] as the main group; `triggered` / `by_totem` on Fireball."""

    def __init__(self, triggered=False, by_totem=False):
        self.flags = {"triggered": triggered, "byTotem": by_totem}

    def call(self, name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": [{"index": 1, "enabled": True, "fullDPS": True, "mainActiveSkill": 1,
                                                       "skills": [{"name": "Fireball"}, {"name": "Mana Flare"}]}]}
        assert name == "useRates"
        return {"rates": [{"index": 1, "name": "Fireball", "spell": True, "speed": 2.0, "critChance": 50.0}]}


def _flare_skills(**flags):
    return [{"name": "Fireball", "group": 1, "spell": True, **flags}, {"name": "Mana Flare", "group": 1, "triggered": True}]


@pytest.mark.parametrize("flags, word", [({"triggered": True}, "triggered"), ({"byTotem": True}, "used by a totem")])
def test_a66_69_mana_flare_supports_only_skills_you_use_yourself_under_1_0(monkeypatch, flags, word):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(assumptions, "support_granted", lambda build: set())
    a = assumptions.Assumptions(_FlareBuild())
    mods, note = a.mana_flare(_flare_skills(**flags))
    assert mods == models.trigger_rate(models.MANA_FLARE, 0.0)
    assert note["value"] == 0.0 and "1283" in note["basis"] and word in note["basis"]
    # the standing what-if rate: no spell the player uses, no rate
    standing, none = a.mana_flare([{"name": "Fireball", "group": 1, "spell": True, **flags}])
    assert none is None and standing == models.trigger_rate(models.MANA_FLARE, 0.0)


def test_a66_69_mana_flare_0_5_keeps_a_triggered_spells_flares(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    a = assumptions.Assumptions(_FlareBuild())
    standing, none = a.mana_flare([{"name": "Fireball", "group": 1, "spell": True, "triggered": True}])
    assert none is None and standing == models.trigger_rate(models.MANA_FLARE, 1.0)  # (2 x 50% crits, the 1 s cap)
    assert not models.mana_flare_not_yours_1_0({"triggered": True})
