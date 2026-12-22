"""PARSE13 (17 Dec 2026): 1.0 item lines PoB can't read (pure tests, no PoB)."""
from __future__ import annotations

import pytest

from builder.search import models, parse13_lines
from builder.search.models import Skill

SIEGE = "-1.5 seconds to Minion Revival timer when you cast Bunkerbuster"


def test_revival_cut_reads_the_line():
    assert parse13_lines.revival_cut([SIEGE]) == pytest.approx(1.5)
    assert parse13_lines.revival_cut(["Minions have 25% increased maximum Life"]) == 0.0


def test_cut_revive_divides_the_wait():
    seconds, how = parse13_lines.cut_revive(7.5, 0.25, 1.5)
    assert seconds == pytest.approx(7.5 / 1.375)
    assert "Siegebreaker" in how
    assert parse13_lines.cut_revive(7.5, 0.0, 1.5) == (7.5, "")
    assert parse13_lines.cut_revive(7.5, 0.25, 0.0) == (7.5, "")


def _skills():
    minion = Skill("Raise Zombie", group=3, summon={"persistent": True, "limit": 4})
    main = Skill("Lightning Arrow", group=1)
    bunker = Skill(parse13_lines.BUNKERBUSTER, group=2)
    return [main, bunker, minion], main


def _stats(casts=0.25, cut=0.0):
    return {"Life": 1000.0, "Speed": 2.0, "_minion_lives": {}, "_minion_regens": {},
            models.BUNKER_STAT: (casts, cut, "pressed x0.500 of its 0.50/s")}


def test_bunkerbuster_casts_are_minion_deaths():
    skills, main = _skills()
    rate, how = models.minion_deaths(skills, main, _stats())
    assert rate > 0 and "Bunkerbuster" in how
    # 4 minions, 0.25 kills/s, one 7.5 s revive timer for all (MECHR60): 4 x 0.25 / (4 + the mean wait x 0.25)
    assert rate == pytest.approx(4 * 0.25 / (4 + models.shared_wait(4, 0.25, models.RESUMMON_SECONDS) * 0.25))
    assert models.minion_deaths(skills, main, _stats(casts=0.0))[0] == 0
    assert models.BUNKER_STAT == parse13_lines.BUNKER_STAT


def test_siegebreaker_cut_shortens_the_revival_more_deaths_found():
    skills, main = _skills()
    plain = models.minion_deaths(skills, main, _stats())[0]
    cut, how = models.minion_deaths(skills, main, _stats(cut=1.5))
    revive = models.RESUMMON_SECONDS / (1 + 1.5 * 0.25)
    assert cut == pytest.approx(4 * 0.25 / (4 + models.shared_wait(4, 0.25, revive) * 0.25))
    assert cut > plain and "Siegebreaker" in how


def test_blind_kept_only_for_damaging_ailments():
    from builder.search import boss_hits

    stats = {boss_hits.BLIND_KEPT: 0.6}
    for what in ("Ignite", "Bleed", "Poison"):
        assert boss_hits.blind_kept(stats, what)[0] == pytest.approx(0.6)
    for what in ("Shock", "Freeze", "Maim"):
        assert boss_hits.blind_kept(stats, what) == (1.0, "")
    assert boss_hits.blind_kept({}, "Ignite") == (1.0, "")


def test_deflect_kept_takes_the_blind_share_off_bleeds_and_poisons():
    from builder.search import boss_hits

    assert boss_hits.deflect_kept({boss_hits.BLIND_KEPT: 0.5}, "Bleed")[0] == pytest.approx(0.5)
    both = {boss_hits.BLIND_KEPT: 0.5, "_deflect_stops": ("Bleed",), "DeflectChance": 40.0}
    kept, how = boss_hits.deflect_kept(both, "Bleed")
    assert kept == pytest.approx(0.6 * 0.5) and "Blinded" in how
    assert boss_hits.deflect_kept({boss_hits.BLIND_KEPT: 0.5}, "Maim")[0] == 1.0  # Maim isn't a Damaging Ailment


def test_ignite_chance_scaled_by_the_blind_share():
    from builder.search import boss_hits

    base = {"FireTakenHit": 3000.0, "AilmentThreshold": 5000.0, "_boss": "Arbiter of Ash"}
    plain = boss_hits.ignite_chance(base, 0.5)[0]
    cut, how = boss_hits.ignite_chance({**base, boss_hits.BLIND_KEPT: 0.25}, 0.5)
    assert plain > 0 and cut == pytest.approx(plain * 0.25) and "Blinded" in how


def test_solerai_line_matches():
    assert parse13_lines.SOLERAI_BLIND.match("Targets Blinded by you cannot inflict Damaging Ailments")


WATCHER = ("Minions explode on death, dealing (8-12)% of their maximum life as Physical Damage to enemies within 2 "
           "metres")


def test_watcher_line_reads_range_mid_and_number():
    assert parse13_lines.watcher_line([WATCHER]) == (10.0, 2.0)
    assert parse13_lines.watcher_line([WATCHER.replace("(8-12)", "12")]) == (12.0, 2.0)
    assert parse13_lines.watcher_line(["Minions deal 80% increased Damage"]) is None


def test_watcher_explosion_melee_in_reach_ranged_out():
    places = [{"name": "Skeletal Brute", "count": 2, "life": 3000.0, "melee": True, "range": 1.6},
              {"name": "Skeletal Sniper", "count": 2, "life": 1500.0, "melee": False, "range": 6.0}]
    dps, notes = parse13_lines.watcher_explosion((10.0, 2.0), 0.4, "test deaths", 4.0, places, 0.0, 0.0)
    # the Brutes: 0.4 x 2/4 deaths/s x 300 each; the Snipers stand 6 m off: x0
    assert dps == pytest.approx(0.2 * 300.0)
    assert "beyond" in notes[0]["basis"]
    # the boss's Armour: 300 x (1 - A / (A + 3000))
    armoured, _ = parse13_lines.watcher_explosion((10.0, 2.0), 0.4, "", 4.0, places[:1], 3000.0, 0.0)
    assert armoured == pytest.approx(0.2 * 300.0 * 0.5)
    none, notes0 = parse13_lines.watcher_explosion((10.0, 2.0), 0.0, "nothing kills them", 4.0, places, 0.0, 0.0)
    assert none == 0 and "no minion of yours dies" in notes0[0]["basis"]
