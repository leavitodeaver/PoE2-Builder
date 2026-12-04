"""MECHB99 (MECH-B; AUDIT55 A55-4, an OVERCOUNT): a totem stands where it is placed, the boss walks off. A totem main's
damage is cut by the time no totem is in reach while the player re-places it (or by the share the boss stays in reach if
never re-placed, the higher of the two), and each leaving re-places the totems (totem_deaths, so main_totem_placing)."""

from __future__ import annotations

import math

import pytest

from builder.search import bosses, models
from builder.search.models import Skill

BOSS = {"_boss": bosses.DEFAULT}


def _summoner(name: str = "Ancestral Warrior Totem", reach: float = 60.0) -> Skill:
    return Skill(name, group=1, totem_limit=1.0, level_stats={models.TOTEM_RANGE_STAT: reach})


def test_placings_end_at_the_duration_or_the_leaving():
    assert models.totem_placings(0.0, 8.0) == pytest.approx(1 / 8)
    k = 0.1
    assert models.totem_placings(k, 8.0) == pytest.approx(k / (1 - math.exp(-k * 8.0)))
    assert models.totem_placings(k, 8.0) > 1 / 8


def test_a_melee_totem_reaches_only_its_own_reach_within_its_totem_range():
    main = Skill("Sunder", group=1, attack=True, melee=True, by_totem=True)
    reach, how = models.totem_reach(main, _summoner(), {"WeaponRangeMetre": 1.3, "AreaOfEffectRadius": 25}, False)
    assert reach == pytest.approx(2.5) and "melee reach" in how
    # cast at the target (Astral Projection): its Totem range
    assert models.totem_reach(main, _summoner(), {"WeaponRangeMetre": 1.3}, True)[0] == pytest.approx(6.0)
    # a spell: its Totem range
    assert models.totem_reach(Skill("Spark", group=1, spell=True, by_totem=True), _summoner("Spell Totem", 80), {}, False)[0] == 8.0
    # no Totem range read: 0
    assert models.totem_reach(main, Skill("X", group=1, totem_limit=1.0), {}, False)[0] == 0.0


def test_the_main_is_cut_by_the_replacing_gap_and_the_leaving_feeds_the_deaths():
    main = Skill("Sunder", group=1, attack=True, melee=True, by_totem=True)
    stats = {**BOSS, "WeaponRangeMetre": 1.3, "AreaOfEffectRadius": 15}
    row = {"totemPlacementTime": 0.6, "totemDuration": 12.0}
    mods, notes, extra = models.totem_reach_model(main, _summoner(), 1, stats, row, False)
    rate, metres, _ = bosses.relocations(stats, gain=False)
    expect_k = rate * math.exp(-(1.5 + bosses.hit_radius(stats)[0]) / metres)
    assert extra == pytest.approx(models.totem_placings(expect_k, 12.0) - 1 / 12)
    factor = 1 / (1 + expect_k * 0.6)
    assert mods and mods[0]["value"] == pytest.approx(100 * (factor - 1), abs=1e-3)
    assert notes[0]["value"] == f"x{factor:.3f}"
    # the leaving rate re-places the totem in totem_deaths
    summoner = _summoner()
    before, _ = models.totem_deaths([summoner], main, {summoner.name: {"totemDuration": 12.0}})
    away: dict = {}
    after, how = models.totem_deaths([summoner], main, {summoner.name: {"totemDuration": 12.0}},
                                      leave={summoner.name: extra}, away=away)
    assert before == pytest.approx(1 / 12) and after == pytest.approx(models.totem_placings(expect_k, 12.0))
    assert away == {summoner.name: pytest.approx(extra)} and "walks out of reach" in how


def test_a_skill_set_off_by_a_totem_is_not_cut():
    # Tawhoa's Vengeance: a blast on a totem's death, not a skill the totem uses (f278047add: x1.306 UP before the gate)
    blast = Skill("Tawhoa's Vengeance", group=1)
    assert models.totem_reach_model(blast, _summoner(), 1, {**BOSS, "WeaponRangeMetre": 1.3},
                                    {"totemPlacementTime": 0.6, "totemDuration": 12.0}, False) == ([], [], 0.0)


def test_no_cut_without_a_reach_a_move_or_a_placing_time():
    main = Skill("Sunder", group=1, attack=True, melee=True, by_totem=True)
    for summoner, row in ((Skill("X", group=1, totem_limit=1.0), {"totemPlacementTime": 0.6}),
                          (_summoner(), {})):
        mods, notes, extra = models.totem_reach_model(main, summoner, 1, {**BOSS}, row, False)
        assert not mods and extra == 0.0 and notes[0]["value"] == "x1"


def test_a_long_reach_totem_is_barely_cut():
    spell = Skill("Spark", group=1, spell=True, by_totem=True)
    mods, _, extra = models.totem_reach_model(spell, _summoner("Spell Totem", 80), 2, {**BOSS},
                                              {"totemPlacementTime": 0.2, "totemDuration": 12.0}, False)
    assert 0 < extra < 0.05 and (not mods or mods[0]["value"] > -2.0)


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(models, "TOTEM_REACH", False)
    main = Skill("Sunder", group=1, attack=True, melee=True, by_totem=True)
    assert models.totem_reach_model(main, _summoner(), 1, {**BOSS, "WeaponRangeMetre": 1.3},
                                    {"totemPlacementTime": 0.6, "totemDuration": 12.0}, False) == ([], [], 0.0)


def test_crackling_barrier_thorns_follow_the_channelling_share():
    # a channelled main: PoB counts it all fight, the model takes (1 - share) of it back
    mods, notes = models.crackling_barrier_model(15, 0.8, True, "held", ["Incinerate"])
    assert mods[0]["line"] == "1 to 1 Lightning Thorns damage" and mods[0]["stat"] == "Mana"
    assert mods[0]["scale"] == pytest.approx(0.15 * -0.2)
    # a side channel: PoB counts none, the model adds the share
    mods, notes = models.crackling_barrier_model(15, 0.3, False, "pressed", ["Incinerate"], channels=2)
    assert mods[0]["scale"] == pytest.approx(0.15 * 0.3) and notes[0]["confidence"] == "MEDIUM-LOW"
    # always channelling with PoB on: nothing to add; nothing supported: nothing
    assert models.crackling_barrier_model(15, 1.0, True, "", ["Incinerate"])[0] == []
    assert models.crackling_barrier_model(15, 0.5, True, "", []) == ([], [])
