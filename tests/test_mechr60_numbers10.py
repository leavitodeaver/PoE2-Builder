"""MECHR60 row 2: numbers our models kept from 0.5's files where 1.0 (game 27491293) changed them. Engine-free."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, models
from builder.search.assumptions import Assumptions
from builder.search.models import Skill

STILL = {"Speed": 2.0, "_boss": "The Bodach", "_held": (1.0, "held")}  # (GEM47's stay share reads 1)
MAIN = Skill("Frostbolt", 1, spell=True)
SIDE = {2: {"index": 2, "name": "Frost Bomb", "speed": 1 / 6, "cooldown": 6.0, "_press": None}}


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


def bomb(**stats):
    return Skill("Frost Bomb", 2, spell=True, level_stats={models.FROST_BOMB_LEVEL_STAT: 100, **stats})


def test_frost_bombs_exposure_starts_at_30_and_ends_at_46():
    # 30 + 2 x 8 pulses = 46, under its 50 cap (0.5: 20 + 16 = 36)
    assert models.frost_bomb_magnitude(1.0) == (46.0, 8)
    assert models.frost_bomb_magnitude(1.0, inside=0.0) == (30.0, 0)
    assert models.frost_bomb_magnitude(1 / 6, fuse=6.8) == (50.0, 13)  # (Long Fuse II: 56, held to the cap)


def test_frost_bombs_factor_is_on_the_magnitude_pob_applies():
    # the overlay's 30: x46/30. Before: x36/20 on 30 = 54%, over the game's own cap
    mods, notes = models.frost_bomb_exposure_model([MAIN, bomb(**{models.FROST_BOMB_BASE_STAT: 30})], STILL, MAIN, SIDE,
                                                   boss_level=82)
    assert [m["value"] for m in mods] == [pytest.approx(100 * (46 / 30 - 1), abs=0.01)]
    assert notes[0]["value"] == "100% uptime at 46%" and "from 30%" in notes[0]["basis"]
    assert "PoB's 30%" in notes[0]["basis"]
    # the 1.0 rules over PoB's 0.5 data (its 20): the same 46%
    mods, _ = models.frost_bomb_exposure_model([MAIN, bomb(**{models.FROST_BOMB_BASE_STAT: 20})], STILL, MAIN, SIDE,
                                               boss_level=82)
    assert 20 * (1 + mods[0]["value"] / 100) == pytest.approx(46, abs=0.01)


def test_splinter_totem_keeps_its_speed_and_life_in_1_0():
    support = {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_ACTIONS_STAT: 1, models.SPLINTER_DAMAGE_STAT: -20}
    assert models.splinter_speed(support) == 0.0
    stages = models.splinter_life_stages(support)
    assert [m for m, _ in stages] == [1.0, 1.0, 1.0]
    assert [s for _, s in stages] == pytest.approx([1 / 7, 2 / 7, 4 / 7])
    cycle, _ = models.splinter_cycle([Skill("Some Totem", group=1, totem_limit=3, cast_time=0.6),
                                      Skill("Splinter Totem I", group=1, support_stats=support)], 2.0)
    assert cycle == pytest.approx(7 / 2.0 + 0.6)


def test_splinter_totem_loses_both_in_0_5(rules05):
    support = {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_DAMAGE_STAT: -20}
    assert models.splinter_speed(support) == -10.0
    assert [m for m, _ in models.splinter_life_stages(support)] == pytest.approx([1.0, 0.8, 0.64])


@pytest.mark.parametrize("stat", ["base_cooldown_modifiable_repeat_interval_ms", "base_secondary_skill_effect_duration"])
def test_kelaris_interval_follows_its_gem_level_on_either_stat(stat):
    # 1.5 s between corpses at gem level 1 (0.9 s only from 20): 1.0 holds it on the first stat, 0.5 on the second
    assert models.kelari_interval(Skill(models.KELARI, 1, level_stats={stat: 1500}))[0] == pytest.approx(1.5)
    assert models.kelari_interval(Skill(models.KELARI, 1))[0] == pytest.approx(0.9)


class _Build(SimpleNamespace):
    def call(self, name, **_):
        assert name == "getConfig"
        return {"input": self.config}


def _regulation(share, held):
    holder = Assumptions.__new__(Assumptions)
    holder.build = _Build(regulation={"every": 10.0, "Frenzy": 0, "Power": 30, "Endurance": 0, "power_inc": True},
                          regulation_up={"Power": (share, "p", share, None)},
                          config={"usePowerCharges": True, "overridePowerCharges": held})
    return holder.regulation_mods([])


def test_charge_regulations_crit_is_increased_and_held_to_its_share():
    mods, notes = _regulation(0.25, 2)  # PoB holds a charge: its 30% increased is on all fight
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("CritChance", "INC", pytest.approx(-22.5))]
    assert "30% increased Critical Hit Chance 25% of the fight" in notes[0]["value"]
    mods, _ = _regulation(0.25, 0.4)  # PoB holds none: 0.25 of it added
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("CritChance", "INC", pytest.approx(7.5))]
    assert _regulation(1.0, 1)[0] == []


def test_the_1_0_crit_stat_is_its_own():
    assert conditions.REGULATION_CRIT_INC_STAT not in conditions.REGULATION_BUFF_STATS.values()
