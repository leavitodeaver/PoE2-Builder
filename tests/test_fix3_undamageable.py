"""U420 (AUD1): minions that can't be damaged (the skill type MinionsAreUndamagable; Brutus' Brain) aren't drained by Minion Pact, taken by
Abyssal Pact, detonated or killed, and stay up all fight. Pure: no PoB."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, models, parse13_lines
from builder.search import r10_gemr1 as g


def _summon(name, group, limit=1, revives=True, **more):
    return models.Skill(name, group, summon={"limit": limit, "duration": 0, "persistent": True, "reviveSpeed": 1.0 if revives else None, **more})


RUZHAN = _summon("Ruzhan, the Blazing Sword", 2, undamageable=True)
BEETLES = _summon("Beetle Swarm", 3, revives=False, undamageable=True)
WARRIORS = _summon("Skeletal Warriors", 4, limit=4, undead=True, skeleton=True)
SLAM = models.Skill("Boneshatter", 1, attack=True, support_stats={models.MINION_PACT_STAT: 100.0, "support_minion_pact_damage_+%_final": 30.0})
STATS = {"Speed": 1.0, "Life": 2000.0, "_minion_lives": {("Ruzhan, the Blazing Sword", 2): 3000.0, ("Skeletal Warriors", 4): 3000.0},
         "_minion_regens": {}}


def test_the_mark_and_the_two_swarms_by_name(monkeypatch):
    assert models.undamageable(RUZHAN) and not models.undamageable(WARRIORS) and not models.undamageable(SLAM)
    assert models.undamageable(_summon(models.RAVENOUS_SWARM, 5)) and models.undamageable(_summon(models.AZMERIAN_SWARMS, 5))
    monkeypatch.setattr(models, "UNDAMAGEABLE_LEFT", False)
    assert not models.undamageable(RUZHAN) and models.killable([RUZHAN, WARRIORS]) == [RUZHAN, WARRIORS]


def test_what_consumes_a_reviving_minion_may_still_take_one_the_game_calls_reviving():
    """UNVERIFIED, so left: Bunkerbuster, Spinehail and Sacrifice; never a swarm, which doesn't Revive."""
    all_of = [RUZHAN, BEETLES, WARRIORS]
    assert models.killable(all_of) == [WARRIORS]
    assert models.killable(all_of, {parse13_lines.BUNKER_STAT: (0.25, 0.0, "stub")}) == [RUZHAN, WARRIORS]
    assert models.killable(all_of, {models.BOW_SACRIFICE_STAT: (1.0, "stub")}) == [RUZHAN, WARRIORS]
    brained = _summon("Skeletal Warriors", 6, undead=True, undamageable=True)
    offering = models.Skill(models.SACRIFICE, 7)
    assert models.killable([RUZHAN, brained, offering]) == [brained]


def test_minion_pact_drains_the_warriors_not_the_djinn(monkeypatch):
    """An undercount of the djinn (it was dead part of the fight) and an overcount of the Pact (it drained an invulnerable minion)."""
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    rate, how = models.minion_deaths([SLAM, RUZHAN], SLAM, STATS)
    assert rate == 0 and "no Persistent minions to be Killed" in how
    rate, _ = models.minion_deaths([SLAM, RUZHAN, WARRIORS], SLAM, STATS)
    alone, _ = models.minion_deaths([SLAM, WARRIORS], SLAM, STATS)
    assert rate == pytest.approx(alone) and rate > 0
    mods, _ = models.minion_alive_model([SLAM, RUZHAN, WARRIORS], SLAM, STATS)
    assert mods and all("Ruzhan" not in str(m) for m in mods)


def test_minion_pact_beside_a_djinn_alone_adds_nothing(monkeypatch):
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    mods, notes = models.minion_pact_model([SLAM, RUZHAN], SLAM, STATS)
    assert notes[0]["value"].startswith("x0.769") and any(m.get("value") == pytest.approx(-100 * 0.3 / 1.3, abs=1e-3) for m in mods)
    assert "can't be damaged" in notes[0]["basis"]
    assert models.minion_pact_model([SLAM, RUZHAN, WARRIORS], SLAM, STATS)[1][0]["value"].endswith("of uses")
    monkeypatch.setattr(models, "UNDAMAGEABLE_LEFT", False)
    assert "of uses" in models.minion_pact_model([SLAM, RUZHAN], SLAM, STATS)[1][0]["value"]


def test_a_living_undead_minion_that_cannot_be_killed_counts_whole(monkeypatch):
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    brained = _summon("Skeletal Brutes", 6, limit=2, undead=True, undamageable=True)
    alive, _ = models.undead_alive([SLAM, brained, WARRIORS], SLAM, STATS)
    mortal, _ = models.undead_alive([SLAM, WARRIORS], SLAM, STATS)
    assert mortal < 4 and alive == pytest.approx(mortal + 2)


def test_the_waves_of_deaths_count_the_same_minions():
    assert conditions.Conditions._minion_waves([RUZHAN, BEETLES], {}) == (0.0, 0.0)
    assert conditions.Conditions._minion_waves([RUZHAN, WARRIORS], {})[0] == 4


def _pact(name, found, lives):
    stat = g.PACTS[name][1]

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": name, "group": 1, "levelStats": {stat: 20.0}}]}
        if what == "stats":
            return {"Life": 4000.0, "SkillDPS": []}
        return {"rates": []}

    build = SimpleNamespace(groups=lambda: [{"index": 1, "enabled": True}], call=call, minion_lives=lives, minion_regens={})
    return g.pact_for(SimpleNamespace(build=build), models.Skill(name, 1, spell=True), {"index": 1, "gems": [{"name": name, "level": 20}]},
                      {"Life": 4000.0, "Speed": 1.0, "LifeRegenRecovery": 1e5}, found=found, rows={})


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_abyssal_pact_needs_a_minion_that_can_be_damaged():
    """An OVERCOUNT (sample 1267: 1,137 DPS, a fifth of an invulnerable Navira's Life in every cast)."""
    lives = {("Ruzhan, the Blazing Sword", 2): 3000.0, ("Skeletal Warriors", 4): 3000.0}
    mods, notes = _pact("Abyssal Pact", [RUZHAN], lives)
    assert notes[0]["value"] == "0 DPS" and "can't be damaged" in notes[0]["basis"]
    assert any(m.get("key") == "triggerRate" and m["value"] == 0 for m in mods)
    mods, notes = _pact("Abyssal Pact", [RUZHAN, WARRIORS], lives)
    assert "Skeletal Warriors" in notes[0]["basis"] and "Ruzhan" not in notes[0]["basis"]


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_abyssal_pact_deals_nothing_while_its_minions_are_dead():
    """An OVERCOUNT: its base damage counted on casts that find no minion; the card's area is around the minion."""
    one = [_summon("Skeletal Reavers", 4, undead=True)]
    mods, notes = _pact("Abyssal Pact", one, {("Skeletal Reavers", 4): 3000.0})
    more = next(m["value"] for m in mods if m.get("name") == "Damage")
    f, _, _ = g.pact_supply(1.0, 0.2, 3000.0, 0.0, 1.0, models.revive_seconds(one)[0])
    lo, hi = models.PACT_DAMAGE["Abyssal Pact"][20]
    base = (lo + hi) / 2
    assert 0 < f < 1 and (base + f * 600) * (1 + more / 100) == pytest.approx(f * (base + 600), rel=1e-3)
    assert "nothing: the damage comes around the minion" in notes[0]["basis"]


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_dark_pact_beside_only_such_minions_is_left_as_it_was():
    """UNVERIFIED: its card says "the life of a Minion", not "a damageable"."""
    lives = {("Ruzhan, the Blazing Sword", 2): 3000.0, ("Skeletal Warriors", 4): 3000.0}
    assert "Ruzhan" in _pact("Dark Pact", [RUZHAN], lives)[1][0]["basis"]
    assert "Ruzhan" not in _pact("Dark Pact", [RUZHAN, WARRIORS], lives)[1][0]["basis"]
