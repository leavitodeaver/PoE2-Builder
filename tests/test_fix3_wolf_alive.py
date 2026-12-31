"""U421 (AUD1): the Azmerian Wolf howls its Eternal Hunt itself, so the Command comes only while it lives. Pure: no PoB."""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models

HUNT = {"AverageDamage": 3000.0, "Cooldown": 15.0, "baseDPS": 400.0}


def test_howls_that_fit_into_the_lives():
    """Against a drawn fight: lives of random length, 15 s dead between them, a howl as soon as it is back and at each cooldown."""
    for alive in (0.35, 0.59, 0.9):
        rate, life, _ = models.living_howls(15.0, alive, 15.0, 4.0)
        assert life == pytest.approx(15 * alive / (1 - alive)) and rate < 1 / 15
        draw, seconds, howls = random.Random(7), 0.0, 0
        for _ in range(40000):
            lived = draw.expovariate(1 / life)
            howls += math.floor((lived - 4.0) / 15.0) + 1 if lived >= 4.0 else 0
            seconds += lived + 15.0
        assert rate == pytest.approx(howls / seconds, rel=0.03)
    assert models.living_howls(15.0, 1.0, 15.0, 4.0)[0] == pytest.approx(1 / 15)
    assert models.living_howls(15.0, 0.9999, 15.0, 4.0)[0] == pytest.approx(1 / 15, rel=0.01)
    assert models.living_howls(15.0, 0.0, 15.0, 4.0)[0] == 0


def test_the_command_takes_the_living_time_and_says_so(monkeypatch):
    """An OVERCOUNT: sample 1109's wolf lives 35 % of the fight and howled at every cooldown."""
    whole, _, plain = models.eternal_hunt_model(HUNT, 0.0, 0.0)
    assert whole == pytest.approx(5 * 3000 / 15) and "its cooldown: a press" in plain[0]["basis"]
    part, mods, notes = models.eternal_hunt_model(HUNT, 0.0, 0.0, None, 0.35, 15.0)
    rate = models.living_howls(15.0, 0.35, 15.0, 4.0)[0]
    assert part == pytest.approx(5 * 3000 * rate) and notes[0]["uses"] == pytest.approx(rate)
    assert "alive 35% of the fight" in notes[0]["basis"] and "one every 23.1 s" in notes[0]["basis"] and "is back" in notes[0]["play"]
    monkeypatch.setattr(models, "WOLF_ALIVE", False)
    assert models.eternal_hunt_model(HUNT, 0.0, 0.0, None, 0.35, 15.0)[0] == pytest.approx(whole)


def test_a_dead_wolf_and_the_wolfs_own_attacks():
    assert models.eternal_hunt_model(HUNT, 0.0, 0.0, None, 0.0, 15.0)[0] == 0
    # (its own DPS is an average over the fight, dead time and all: a second of howl costs that of a second alive)
    rate = models.living_howls(15.0, 0.5, 15.0, 4.0)[0]
    assert models.eternal_hunt_model(HUNT, 0.0, 400.0, None, 0.5, 15.0)[0] == pytest.approx(15000 * rate - 400 * 4 * rate / 0.5)


def test_the_presses_another_rule_reads_are_a_ceiling_too():
    slow = models.eternal_hunt_model(HUNT, 0.0, 0.0, 1 / 60, 0.59, 15.0)[2][0]["uses"]
    assert 0 < slow <= 1 / 60


def _build(group, name, hit, table, dead, limit=1):
    summon = {"limit": limit, "persistent": True, "duration": 0, "reviveSpeed": 1.0}
    return SimpleNamespace(groups=lambda: [{"index": group, "enabled": True, "skills": [{"name": name}], "gems": [{"name": name, "level": 20}]}],
                           minion_alive=table, minion_dead=dead, ailment_uptimes={"Frozen": (0.5, "stub")},
                           objective=SimpleNamespace(full=False, press_scales={}, entry_scales={}),
                           call=lambda what, **kw: {"minionSkillHit": dict(hit), "stats": {}, "groups": {"groups": []}, "sourceLines": {"lines": []},
                                                    "activeSkills": {"skills": [{"name": name, "group": group, "summon": summon}]}}[what])


@pytest.mark.parametrize("table, dead, less", [({("Azmerian Wolf", 2): 0.35}, {("Azmerian Wolf", 2): 15.0}, True), ({}, {}, False),
                                               (None, None, False)])
def test_the_builds_own_share_is_read(table, dead, less):
    dps, _, notes = assumptions.eternal_hunt(_build(2, "Azmerian Wolf", HUNT, table, dead), models.Skill("Stampede", 1, attack=True))
    assert (dps < 1000 * 0.75) is less and dps > 0
    if less:
        assert "15 s dead" in notes[0]["basis"]


# (U440) its siblings: the other Commands of minions that die ------------------------------------------------------------------------------

def test_a_command_of_several_minions_waits_for_a_living_one():
    rate, how = models.living_press(4.0, 0.5, 7.5, 1.0, 0.8, "Skeletal Sniper", 3)
    one = models.living_howls(4.0, 0.5, 7.5, 1.0)[0]
    assert rate == pytest.approx(3 * one) and "each of your 3 Skeletal Sniper" in how
    assert models.living_press(4.0, 0.5, 7.5, 1.0, 0.1, "Skeletal Sniper", 3)[0] == 0.1  # (never more than without deaths)
    assert models.living_press(4.0, 1.0, 0.0, 1.0, 0.25, "Skeletal Sniper") == (0.25, "")
    assert models.living_press(4.0, 0.0, 7.5, 1.0, 0.25, "Skeletal Sniper")[0] == 0


def test_the_brutes_roar_and_the_snipers_arrow_need_a_living_minion():
    """OVERCOUNTS: both were carried out at every cooldown, dead or not."""
    roar = {"AverageDamage": 9000.0, "Cooldown": 3.0, "baseDPS": 0.0}
    name = "Skeletal Brute"
    main = models.Skill("Stampede", 1, attack=True)
    whole = assumptions.shattering_roar_hit(_build(2, name, roar, {}, {}), main)
    part = assumptions.shattering_roar_hit(_build(2, name, roar, {(name, 2): 0.4}, {(name, 2): 7.5}), main)
    assert 0 < part[0] < 0.6 * whole[0] and "alive 40% of the fight" in part[2][0]["basis"]
    shot = {"AverageDamage": 2000.0, "Cooldown": 4.0, "CastRate": 1.0}
    args = (shot, {}, {}, 0.0, "stub", False, 0.0, 0.0, 0.0)
    whole = models.sniper_gas_arrow_model(*args)
    part = models.sniper_gas_arrow_model(*args, alive=0.4, dead=7.5)
    assert 0 < part[0] < 0.6 * whole[0] and "alive 40% of the fight" in part[2][0]["basis"]
    assert part[2][0]["uses"] == pytest.approx(models.living_howls(max(4.0 * models.sniper_cooldown_scale(), 1.25), 0.4, 7.5, 1.0)[0])


def test_the_seconds_dead_are_written_beside_the_share_alive():
    warriors = models.Skill("Skeletal Warriors", 4, summon={"limit": 4, "persistent": True, "duration": 0, "reviveSpeed": 1.0})
    stats = {"Speed": 1.0, "Life": 2000.0, models.MINION_BOSS_KILLS_STAT: {("Skeletal Warriors", 4): (0.2, "stub", {})}}
    _, notes = models.minion_alive_model([warriors], None, stats)
    assert notes[0][models.MINION_REVIVAL][("Skeletal Warriors", 4)] >= 7.0
