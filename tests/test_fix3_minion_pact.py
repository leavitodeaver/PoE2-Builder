"""U437: Minion Pact "only takes effect if you have a Minion with enough Life to drain the full amount" (the gem's text), so a minion under the
amount pays for no use, a bigger one for as many as its Life and what comes back to it hold, and none is Killed by it."""
import math

import pytest

from builder.search import models

MORE = "support_minion_pact_damage_+%_final"
KILLS = models.MINION_BOSS_KILLS_STAT


def minions(name, limit, group, life):
    return models.Skill(name, group, summon={"limit": limit, "duration": 0, "persistent": True}), {(name, group): float(life)}


def pact(amount=150, more=35):
    return models.Skill("Spark", 1, spell=True, support_stats={models.MINION_PACT_STAT: amount, MORE: more})


def model(main, pairs, **stats):
    skills = [s for s, _ in pairs] + [main]
    lives = {k: v for _, table in pairs for k, v in table.items()}
    stats = {"Life": 1600.0, "Speed": 1.0, "_minion_lives": lives, **stats}
    return models.minion_pact_model(skills, main, stats), models.minion_deaths(skills, main, stats)


def factor(mods):
    return 1 + mods[0]["value"] / 100


def test_small_minions_pay_for_no_use_and_none_is_killed():
    """Ten Skeletons of 1,500 Life, 2,400 asked a use: ours gave the 35% at 10 / (10 + 8) of the uses and Killed one with each."""
    (mods, notes), (deaths, how) = model(pact(), [minions("Skeletal Sniper", 10, 2, 1500)])
    assert factor(mods) == pytest.approx(1 / 1.35, abs=1e-4) and mods[0]["group"] == 1
    assert "2,400 Life" in notes[0]["basis"] and "Skeletal Sniper 1,500" in notes[0]["basis"] and "2,400" in notes[0]["play"]
    assert deaths == 0.0 and "Kills none" in how


def test_a_big_minion_pays_with_what_comes_back_to_it():
    hound = minions("Companion: Crag Leaper", 1, 3, 6000)
    copy = ("Companion: Crag Leaper", 3)
    (mods, notes), (deaths, _) = model(pact(), [hound], _minion_regens={copy: 240.0})
    assert deaths == 0.0
    assert factor(mods) == pytest.approx((1 + 0.35 * 0.1) / 1.35, abs=1e-4) and notes[0]["value"] == "10% of uses"  # (240 of 2,400 a second)
    # your heals on it count too; and a small pack beside it changes nothing
    (mods, _), _ = model(pact(), [hound, minions("Skeletal Sniper", 9, 2, 1500)], _minion_regens={copy: 240.0},
                         **{models.MINION_HEALS_STAT: {copy: 480.0}})
    assert factor(mods) == pytest.approx((1 + 0.35 * 0.3) / 1.35, abs=1e-4)
    # with all it needs coming back there is nothing to take off
    (mods, notes), _ = model(pact(), [hound], _minion_regens={copy: 2500.0})
    assert (mods, notes) == ([], [])


def test_the_quick_heal_waits_for_eight_seconds_without_the_bosss_hits():
    """A drain is no damage (KeywordPopups Sacrifice), so the 20% a second goes on through it; a hit of the boss holds it up."""
    hound, copy = minions("Companion: Crag Leaper", 1, 3, 6000), ("Companion: Crag Leaper", 3)
    for landed in (0.0, 0.05, 0.5):
        (mods, notes), _ = model(pact(), [hound], **{models.MINION_BOSS_HITS_STAT: {copy: landed}})
        share = math.exp(-8 * landed) * 0.2 * 6000 / 2400
        assert factor(mods) == pytest.approx((1 + 0.35 * share) / 1.35, abs=1e-4)
    # not read (0.5's rules, an older caller): its regeneration alone
    assert factor(model(pact(), [hound])[0][0]) == pytest.approx(1 / 1.35, abs=1e-4)


def test_a_revived_minion_is_back_with_full_life():
    """The boss Kills it: each life pays floor(6,000 / 2,400) = 2 uses, and a dead one pays none meanwhile."""
    hounds, copy = minions("Companion: Crag Leaper", 4, 3, 6000), ("Companion: Crag Leaper", 3)
    supply, how, amount = models.pact_supply([hounds[0]], 150.0, {"Life": 1600.0, "_minion_lives": hounds[1], "_minion_regens": {copy: 240.0}},
                                             alive=0.5, deaths=0.05)
    assert amount == 2400.0 and supply == pytest.approx(4 * (0.5 * 0.1 + 0.05 * 2)) and "2 uses a life" in how
    (mods, notes), (deaths, _) = model(pact(), [hounds], _minion_regens={copy: 240.0}, **{KILLS: {copy: (0.05, "the boss")}})
    assert 0 < deaths < 4 * 0.05 + 1e-9 and "Killed a second (none by the Pact)" in notes[0]["basis"]
    assert (1 + 0.35 * 0.4) / 1.35 < factor(mods) < (1 + 0.35 * 0.8) / 1.35


def test_a_side_skills_pact_drinks_from_the_same_minions_and_kills_none():
    hound, copy = minions("Companion: Crag Leaper", 1, 3, 6000), ("Companion: Crag Leaper", 3)
    side = {models.SIDE_PACT_STAT: [("Frost Bomb", 5, 1.0, 150.0, "pressed")]}
    (mods, notes), (deaths, how) = model(pact(), [hound], _minion_regens={copy: 1200.0}, **side)
    assert deaths == 0.0 and "Frost Bomb (a side skill)" in how
    assert factor(mods) == pytest.approx((1 + 0.35 * 0.25) / 1.35, abs=1e-4) and "asks for 1.00 more" in notes[0]["basis"]


def test_no_life_read_is_left_as_it_was_and_the_switch(monkeypatch):
    skill, _ = minions("Skeletal Sniper", 10, 2, 1500)
    main = pact()
    assert models.minion_pact_model([skill, main], main, {"Life": 1600.0, "Speed": 1.0}) == ([], [])
    monkeypatch.setattr(models, "PACT_FULL", False)
    (mods, notes), (deaths, how) = model(main, [minions("Skeletal Sniper", 10, 2, 1500)])
    assert deaths > 0 and "every 1 use" in how and factor(mods) > 0.85 and notes[0]["label"] == "Minion Pact: a minion to take Life from*"
