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


@pytest.mark.parametrize("table, less", [({("Azmerian Wolf", 2): 0.35}, True), ({}, False), (None, False)])
def test_the_builds_own_share_is_read(table, less):
    build = SimpleNamespace(groups=lambda: [{"index": 2, "enabled": True, "skills": [{"name": "Azmerian Wolf"}]}], minion_alive=table,
                            objective=SimpleNamespace(full=False, press_scales={}, entry_scales={}),
                            call=lambda what, **kw: {"minionSkillHit": dict(HUNT), "stats": {}, "groups": {"groups": []},
                                                     "activeSkills": {"skills": []}}[what])
    wolf = models.Skill("Azmerian Wolf", 2, summon={"limit": 1, "persistent": True, "duration": 0, "companion": True, "reviveSpeed": 1.0})
    dps, _, notes = assumptions.eternal_hunt(build, models.Skill("Stampede", 1, attack=True), None, [wolf], {})
    assert (dps < 1000 * 0.75) is less and dps > 0
    if less:
        assert "15 s dead" in notes[0]["basis"]
