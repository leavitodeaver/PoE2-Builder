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

    assert mechd10.pob_bleed_per_minute() == 900  # (the vendored PoB 0.5 data: 15% a second)
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = mechd10.bleed_magnitude_mods()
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


def test_tithe_headline_stays_at_level_1_with_your_level_a_row():
    """(the manager 9 Dec 00:42) Until RESEARCH101 (fff) says a player twin's daemons take your level, the Tithe's
    headline (its mods) reads their level-1 values; your character level is a row in the note."""
    from builder.search import models
    from tests.test_mechd19 import _skeletons

    skel, offering = _skeletons(), models.Skill("Pain Offering", 3)
    supports = {4: [models.AMANAMU]}
    plain = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0)
    at90 = models.amanamu_tithe_model([skel, offering], None, {}, supports, {}, 10.0, level=90)
    assert at90[0] == plain[0]  # (the headline: level 1)
    assert "row, the daemons grown to your character level 90" in at90[1][0]["basis"]
    assert "RESEARCH101 (fff)" in at90[1][0]["basis"]
