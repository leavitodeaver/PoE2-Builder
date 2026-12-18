"""MECHD22 (R10): pure tests for MECH-D's 1.0 rows."""
from __future__ import annotations

import math

import pytest


def test_bleed_on_you_takes_the_1_0_magnitude(monkeypatch):
    """1.0.0 line 550: the base Magnitude of Bleeding is 30% of the hit's Physical damage a second (was 15%); the boss's
    Bleed on you (Coat of Red's downside, Olroth's ThrowBack) doubles under the 1.0 rules and stays at 15% under 0.5's.
    Its length on you stays 5 s (line 551 lengthens it on Monsters only)."""
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "hit_sizes", lambda name: {"Physical": 2000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    texts, stats = ["50% chance to be inflicted with Bleeding when Hit"], {"enemySkillTime": 2.0}
    bleeding = 1 - math.exp(-0.25 * 5)
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert boss_hits.bleed_share() == 0.30
    new, notes = boss_hits.self_bleed(texts, stats)
    assert new == pytest.approx(bleeding * 0.30 * 1000) and "30% of the boss's average Physical hit" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.bleed_share() == 0.15
    old, _ = boss_hits.self_bleed(texts, stats)
    assert old == pytest.approx(bleeding * 0.15 * 1000) and new == pytest.approx(2 * old)
    assert boss_hits.BLEED_SECONDS == 5.0


def test_player_bleed_magnitude_takes_1_0s_base_against_pobs(monkeypatch):
    """1.0.0 line 550 on YOUR Bleeds: PoB's base is a plain factor (data.misc.BleedPercentBase x AilmentMagnitude), so
    1.0's 30% against PoB's 15% is 100% more AilmentMagnitude for Bleed, on you and on your minions; none under 0.5's rules
    and none once PoB's own data says 30% (no double count)."""
    from builder.search import mechd10

    # (FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) the PoB data in force: the vendored 0.5 data's 15% a
    # second (900 a minute), or over the approved 1.0 overlay 1.0's own 30% (1800), where nothing is added (no double count)
    base = mechd10.pob_bleed_per_minute()
    assert base in (900, 1800)
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = mechd10.bleed_magnitude_mods()
    if base == 1800:
        assert (mods, notes) == ([], [])
        return
    assert len(mods) == 2 and all(m["name"] == "AilmentMagnitude" and m["type"] == "MORE" and m["value"] == 100
                                  and m["keywordFlags"] == ["Bleed"] for m in mods)
    assert [bool(m.get("minion")) for m in mods] == [False, True] and "x2" in notes[0]["value"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechd10.bleed_magnitude_mods() == ([], [])
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(mechd10, "pob_bleed_per_minute", lambda: 1800.0)  # (PoB 1.0's data)
    assert mechd10.bleed_magnitude_mods() == ([], [])


def test_tithe_daemons_grow_to_your_character_level():
    """(MECHD22) Amanamu's Tithe's modifiers are YOURS (player twins), so their daemons' level-1 hits and damage over time
    grow to your character level by beast_level_scale, as BEAST11's beast daemons grow to the beast's (x46 at 90)."""
    import math

    from builder.search import models

    grow = models.beast_level_scale([0.1, 0.0175, 1], 90)[0]
    assert 40 < grow < 50
    base = models.tithe_mod_value("MonsterAbyssalCrystalMineWall1", {}, 10.0)[0]
    at90, _, how = models.tithe_mod_value("MonsterAbyssalCrystalMineWall1", {}, 10.0, level=90)
    assert math.isclose(at90, base * grow) and "level 90" in how
    assert math.isclose(models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 2.7, level=90)[0], 145.7 * grow)
    assert models.tithe_mod_value("MonsterAbyssSiphonAura1", {}, 4.0, level=90)[0] == 0  # (between the rings)
    assert models.tithe_mod_value(models.AMANAMU_SHADE, {}, 10.0, level=90)[:2] == \
        models.tithe_mod_value(models.AMANAMU_SHADE, {}, 10.0)[:2]  # (a speed buff: no damage to grow)


def test_tithe_headline_at_your_level_with_level_1_a_row(monkeypatch):
    """(RESEARCH101 R101-79; the manager 9 Dec 01:21) A monster skill deals its damage at its USER's level, and you hold
    Tithe's mods: the headline reads the daemons at your character level, their level-1 values (PoB's player fallback)
    a row in the note."""
    from builder.search import models
    from tests.test_mechd19 import _skeletons

    monkeypatch.setenv("POE2_RULES", "0.5")  # (the minion-death trigger, to compare like with like)
    skel, offering = _skeletons(), models.Skill("Pain Offering", 3)
    supports = {4: [models.AMANAMU]}
    plain = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0)
    at90 = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0, level=90)
    assert at90[0][0]["value"] > 40 * plain[0][0]["value"]  # (the headline: your level, ~x46)
    assert "at your character level 90" in at90[1][0]["basis"]
    assert f"row, their level-1 values (PoB's player fallback): +{plain[0][0]['value'] / 100:.1f}" in at90[1][0]["basis"]


def test_tithe_1_0_feeds_on_culls_one_at_a_time_from_level_65(monkeypatch):
    """1.0.0 line 1170: "grants an Abyssal Modifier for 20 seconds when you cull an enemy with supported skills. Maximum
    1 ... Now requires level 65". Under the 1.0 rules: the adds' Culls by the supported main skill (no minion deaths),
    at most 1 held; below level 65 nothing; a supported skill that isn't the main: 0, said."""
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "1.0")
    bolt = models.Skill("Spark", 4, spell=True)
    supports = {4: [models.AMANAMU]}
    mods, notes = models.amanamu_tithe_model([bolt], bolt, {}, supports, {}, 10.0, level=90, culls=(0.05, "toy"))
    held = models.tithe_slots(0.05, cap=1)[0]
    values = [models.tithe_mod_value(x, {}, 10.0, models.AMANAMU_MINES, None, 90) for x in models.AMANAMU_POOL]
    assert held < 1 and mods[0] == models.added_input("AmanamuTithe", held * sum(v[0] for v in values) / 15)
    assert "Cull" in notes[0]["basis"] and "at most 1" in notes[0]["basis"]
    assert models.tithe_slots(10.0, cap=1)[0] <= 1.0
    assert models.amanamu_tithe_model([bolt], bolt, {}, supports, {}, 10.0, level=60, culls=(0.05, "toy"))[0] == []
    none = models.amanamu_tithe_model([bolt], bolt, {}, supports, {}, 10.0, level=90, culls=(0.0, "no adds"))
    assert none[0] == [] and none[1][0]["value"] == "0 held"
    side = models.amanamu_tithe_model([bolt], models.Skill("Fireball", 1), {}, supports, {}, 10.0, level=90,
                                      culls=(0.05, "toy"))
    assert side[0] == [] and "aren't the main skill" in side[1][0]["basis"]


def test_guatelitzi_regenerates_from_the_first_offering_death():
    """(MECHD22; COV78-V4, an OVERCOUNT) Guatelitzi's Ablation regenerates only after a supported Offering dies, for as
    long as it lived: over the real fight T, max(0, 1 - (c + D) / T) x D / (D + c), not the whole fight. No duration read:
    not counted (no source). No fight read: the steady D / (D + c), labelled."""
    from builder.search import models
    from builder.search.models import Skill

    o = Skill("Pain Offering", group=3, cast_time=0.5,
              support_stats={"recover_%_life_and_mana_per_minute_for_supported_offering_lifetime": 300})

    def regen(stats, groups):
        mods, notes = models.gem_stat_model([o], stats=stats, groups=groups)
        got = [m["scale"] for m in mods if m.get("line") == "Regenerate 1% of maximum Life per second"]
        return (got[0] if got else 0.0), notes

    row = {3: {"duration": 6.0, "castTime": 0.5}}
    whole, notes = regen({"_fight": {"seconds": 26.0}}, row)
    assert math.isclose(whole, 5 * (1 - 6.5 / 26) * (6 / 6.5), abs_tol=1e-3)
    assert "none until the first Pain Offering dies at 6.50 s" in notes[0]["basis"]
    short, _ = regen({"_fight": {"seconds": 5.0}}, row)  # (the fight ends before the first Offering dies)
    assert short == 0.0
    steady, notes = regen({}, row)
    assert math.isclose(steady, 5 * 6 / 6.5, abs_tol=1e-3) and "no real fight length read" in notes[0]["basis"]
    none, notes = regen({"_fight": {"seconds": 26.0}}, {3: {"castTime": 0.5}})
    assert none == 0.0 and "no duration" in notes[0]["basis"]
    # the main skill: its own Duration and 1 / Speed
    main_stats = {"Duration": 6.0, "Speed": 2.0, "_fight": {"seconds": 26.0}}
    mods, _ = models.gem_stat_model([o], stats=main_stats, main=o)
    got = [m["scale"] for m in mods if m.get("line") == "Regenerate 1% of maximum Life per second"]
    assert math.isclose(got[0], 5 * (1 - 6.5 / 26) * (6 / 6.5), abs_tol=1e-3)


def test_elemental_storm_hinders_for_the_storm_duration_times_the_stay():
    """(MECHD22; an UNDERCOUNT) The side row's hits are Elemental Storms placed a second, not pulses: the boss is Hindered
    min(1, storms a second x the storm's Duration) x bosses.stay_share(its radius, Duration) of the fight (before: x the
    0.25 s pulse interval, 20x low at 5 s)."""
    from builder.search import bosses, conditions
    from tests.test_mechd16 import _hinder

    storm = {"name": "Elemental Storm", "group": 3,
             "levelStats": {conditions.HINDER_STORM_STAT: 1, conditions.HINDER_STORM_INTERVAL: 250}}
    rows = [{"index": 3, "name": "Elemental Storm", "hits": 0.1, "how": "toy"}]
    stats = {"Speed": 1.0, "_boss": bosses.DEFAULT}
    up, how = _hinder([storm], rows, rates={3: {"duration": 5.0, "areaRadius": 18}}, stats=stats)
    stay = bosses.stay_share(stats, 1.8, 5.0)[0]
    assert up == pytest.approx(0.5 * stay) and "storms placed on the boss" in how
    assert up > 0.1 * 0.25  # (the old reading)
    full, _ = _hinder([storm], [{**rows[0], "hits": 1 / 3}], rates={3: {"duration": 5.0, "areaRadius": 18}}, stats=stats)
    assert full == pytest.approx(stay)  # (a storm every 3 s cooldown, 5 s each: covered, capped at 1)


def test_heartstopper_scales_your_damage_over_time_taken_by_each_dot_length():
    """(MECHD22; MECH-C's reopened close) Heartstopper: 50% less damage over time in a DoT's first second, 50% more after
    (PoB applies neither). Over a DoT of length L: a 5 s Bleed 1.3x, a 4 s Ignite 1.25x, a 2 s (0.5) Poison 1.0x, a 4 s (1.0) Poison 1.25x;
    without it 1x."""
    from builder.search import assumptions, boss_hits, objective

    hs = {objective.HEARTSTOPPER_LESS: 50.0, objective.HEARTSTOPPER_MORE: 50.0}
    assert objective.heartstopper_scale({}, 5.0) == 1.0
    assert objective.heartstopper_scale(hs, 5.0) == pytest.approx(1.3)
    assert objective.heartstopper_scale(hs, 0.5) == pytest.approx(0.5)
    base = {objective.SELF_BLEED_PER_SECOND: 100.0, objective.SELF_POISON_PER_SECOND: 10.0,
            "PhysicalTakenDotMult": 1.0, "ChaosTakenDotMult": 1.0}
    assert objective.self_bleed_taken(base) == pytest.approx(110.0)
    assert objective.self_bleed_taken({**base, **hs}) == pytest.approx(130.0 + 10.0 * objective.heartstopper_scale(hs, boss_hits.poison_seconds()))
    # (RECHECK2) 1.0's Poison lasts 4 s (KeywordPopups Poison / GameConstants BasePoisonDuration, 27312575): 1.25x
    assert objective.heartstopper_scale(hs, 4.0) == pytest.approx(1.25)
    burn = {objective.BOSS_IGNITE_PER_SECOND: 40.0}
    assert objective.boss_ignite_taken({**burn, **hs}) == pytest.approx(52.0)  # (GAP3: 1.0's 5 s Ignite, x1.3)
    import os
    held = os.environ.get("POE2_RULES")  # (R10 MODEL21: put back as it was)
    os.environ["POE2_RULES"] = "0.5"
    try:
        assert objective.boss_ignite_taken({**burn, **hs}) == pytest.approx(50.0)  # (0.5's 4 s Ignite, x1.25)
    finally:
        if held is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = held
    less ="Take 50% less Damage over Time if you've started taking Damage over Time in the past second"
    more = "Take 50% more Damage over Time if you haven't started taking Damage over Time in the past second"
    assert assumptions.HEART_LESS.match(less) and assumptions.HEART_MORE.match(more)


def test_bounty_multiplies_the_add_kill_charges_per_pool():
    """(MECHD22; MECHC9's open UNDERCOUNT) The Bounty supports' "N% more <pool> charges" from kills by the supported
    skill's hits: on the add presets' kills (taken as the main skill's), per pool; Devour's corpses aren't multiplied."""
    from dataclasses import replace

    from builder.search import flasks

    gain = flasks.Charges.from_bridge({}, add_kills=0.2)
    base = flasks.kill_charges(gain, "Life")
    assert base > 0 and flasks.kill_charges(gain) == base
    more = replace(gain, kill_more_life=100.0, kill_more_charm=50.0)
    assert flasks.kill_charges(more, "Life") == pytest.approx(2 * base)
    assert flasks.kill_charges(more, "Charm") == pytest.approx(1.5 * base)
    assert flasks.kill_charges(more, "Mana") == pytest.approx(base)
    corpses = replace(more, add_kills=0.0, corpse_kills=0.2)
    assert flasks.kill_charges(corpses, "Life") == pytest.approx(base)

    class _Build:
        def call(self, what, **kw):
            assert what == "activeSkills"
            return {"skills": [{"name": "Spark", "supportStats": {flasks.BOUNTY_STATS["Mana"]: 100}}]}

    got = flasks.bounty_kill_more(_Build(), replace(gain, main_skill="Spark"))
    assert (got.kill_more_mana, got.kill_more_life, got.kill_more_charm) == (100.0, 0.0, 0.0)


def test_heavy_stun_buildup_empties_faster_lowers_the_stun_bar():
    """(MECHD22; COVP2's close re-checked) "Your Heavy Stun buildup empties N% faster" speeds the bar's emptying (50% a
    second x (1 + N%)), so a parried hit leaves fewer bar-seconds; the Parried-Recently form only while parrying; the
    per-Tribute form isn't read."""
    from builder.search import recovery

    lines = ["Your Heavy Stun buildup empties 50% faster",
             "Your Heavy Stun buildup empties 35% faster if you've successfully Parried Recently",
             "Your Heavy Stun buildup empties 1% faster per 10 Tribute"]
    assert recovery.decay_faster(lines, parried=True) == 85.0
    assert recovery.decay_faster(lines, parried=False) == 50.0
    base = recovery._bar_seconds([(1.0, 0.6)], 0.0)
    fast = recovery._bar_seconds([(1.0, 0.6)], 0.0, 100.0)
    assert base == pytest.approx(0.6 * 2 + 0.36 / 1.0) and fast == pytest.approx(0.6 * 2 + 0.36 / 2.0)


def test_light_stun_immunity_after_a_stun_and_the_empowered_threshold_cut_the_stuns():
    """(MECHD22; passives-no-effect-stun-on-you's open lines) "You cannot be Light Stunned if you've been Stunned
    Recently": s / (1 + 4 s); "N% increased Stun Threshold during Empowered Attacks": the rate mixed over the Empowered
    share. Neither line: unchanged."""
    from builder.search import recovery

    stats = {"StunThreshold": 1000.0, "StunAvoidChance": 0.0}
    sizes, weights = {"Physical": 400.0}, {"Physical": 1.0}
    base, _ = recovery.stuns_taken(stats, sizes, weights, 1.0)
    assert base > 0
    cut, how = recovery.stuns_taken({**stats, "_texts": ["You cannot be Light Stunned if you've been Stunned Recently"]},
                                    sizes, weights, 1.0)
    assert cut == pytest.approx(base / (1 + 4 * base)) and "after each Stun" in how
    high, _ = recovery.stuns_taken_base({**stats, "StunThreshold": 2000.0}, sizes, weights, 1.0)
    mixed, how = recovery.stuns_taken({**stats, "_empowered_threshold": (100.0, 0.25)}, sizes, weights, 1.0)
    assert mixed == pytest.approx(0.75 * base + 0.25 * high) and mixed < base and "Empowered" in how
    assert recovery.stuns_taken({**stats, "_empowered_threshold": (100.0, 0.0)}, sizes, weights, 1.0)[0] == base
    assert recovery.EMPOWERED_THRESHOLD.match("100% increased Stun Threshold during Empowered Attacks")
