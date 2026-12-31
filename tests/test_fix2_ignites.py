"""U339 (FIX1's open point): what counts "when you Ignite" (the Energy of Cast on Elemental Ailment, Glory, Siphon Elements, Fireflower)
reads the Flammability that stands on the boss, and an Ignite's Energy the whole Ignite. No Path of Building."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

LIT = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "IgniteChancePerHit": 2.0, "IgniteChanceOnHit": 2.0,
       "IgniteDuration": 4.0, "IgniteStackPotential": 0.16, "IgniteDPS": 16.0, "FireHitAverage": 100.0, "EnemyAilmentThreshold": 1000.0}
COEA = "Cast on Elemental Ailment"


def test_the_standing_flammability_and_one_ignite():
    chance, live, one = conditions.ignite_standing(LIT)
    assert live == pytest.approx(8 * 2 * 0.02) and chance == pytest.approx(0.02 + live)
    lift = conditions.flammability_ignite_scale(LIT)[0]
    assert lift > 4  # (Ignited 16% of the time by the hit's own chance, most of the time with the Flammability)
    # Path of Building's 16 a second is an Ignite of 100 a second, up 16% of the time, before the tool's lift
    assert one * lift == pytest.approx(1 / 0.16)


def test_a_consumed_ignite_takes_its_flammability_along():
    chance, live, one = conditions.ignite_standing({**LIT, "_consumes": {"Ignite": 1.0}})
    assert (chance, live) == (0.02, 0.0) and one == pytest.approx(1 / 0.16)
    assert conditions.ignite_standing({**LIT, "IgniteChancePerHit": 0.0}) == (0.0, 0.0, 1.0)


def test_the_ignites_the_flammability_adds_are_mostly_plain_hits():
    crits = {**LIT, "CritChance": 20.0, "IgniteChanceOnCrit": 6.0, "FireCritAverage": 300.0, "IgniteChancePerHit": 2.8,
             "IgniteStackPotential": 0.224}
    lift = conditions.flammability_ignite_scale(crits)[0]
    assert conditions.ignite_standing(crits)[2] * lift < 1 / 0.224  # a smaller mean Ignite than Path of Building's


def test_energy_from_ignites_counts_them_all_and_each_at_its_size():
    standing = conditions.ignite_standing(LIT)
    lifted = {**LIT, "IgniteDPS": 16.0 * conditions.flammability_ignite_scale(LIT)[0]}  # (what the tool reads back)
    before, _ = models.energy_gain(COEA, lifted, "Fireball")
    after, how = models.energy_gain(COEA, {**lifted, models.IGNITE_STANDING: standing}, "Fireball")
    ignites, share = 2 * 0.34, 100.0 * 4 / 1000  # Ignites a second; what one deals over the boss's threshold
    assert after == pytest.approx(ignites * share * 20) and "ignites 0.68 times" in how
    assert after > 10 * before
    assert models.hit_events("ailment", {**LIT, models.IGNITE_STANDING: standing}) == pytest.approx(ignites)


def test_other_skills_that_feed_the_energy_read_it_too():
    row = {"name": "Fireball", "HitChance": 100.0, "IgniteChancePerHit": 2.0, "IgniteDPS": 16.0, "IgniteDuration": 4.0,
           "stackPotential": {"Ignite": 0.16}}
    lit = models.with_standing(SimpleNamespace(ignite_standing=(0.34, 0.32, 1.0)), row)
    assert models.row_ignites(row) == pytest.approx(0.02) and models.row_ignites(lit) == pytest.approx(0.34)
    assert models.row_ignite_damage(lit) == pytest.approx(400.0)
    assert models.with_standing(SimpleNamespace(), row) is row
    assert models.row_ignites({**lit, "IgniteChancePerHit": 0.0}) == 0.0  # no Fire in the hit: no Ignite
    assert models.feed_hit("ailment", lit, {}, 20.0, 1000.0)[0] == pytest.approx(0.34 * 0.4 * 20.0)
    assert models.feed_events("ailment", {"row": lit}) == pytest.approx(0.34)


def test_glory_reads_it_for_your_main_skill_and_the_others(monkeypatch):
    standing = conditions.ignite_standing(LIT)
    assert models.glory_events({**LIT, models.IGNITE_STANDING: standing}, None)["ignite"] == pytest.approx(0.68)
    monkeypatch.setattr(models.Skill, "of", classmethod(lambda cls, s: SimpleNamespace(name=s["name"], attack=False)))
    monkeypatch.setattr(conditions, "_glory_lingering", lambda build, found, rows: rows)
    side = {"name": "Ember", "hits": 1.0, "ignite": 0.05, "per_use": 2.0}
    build = SimpleNamespace(call=lambda what, **_: {"skills": [{"name": "Ember", "disabled": False}]}, side_rows=[side],
                            ignite_standing=standing)
    got = conditions.glory_rows(build, None)[0]["ignite"]
    assert got == pytest.approx(1 - (1 - 0.05 - standing[1]) ** 2)  # each of a use's two hits, then the use


def test_siphon_elements_and_fireflower_read_it():
    standing, line = conditions.ignite_standing(LIT), "Take 100 Fire Damage when you Ignite an Enemy"
    assert models.ignite_self_damage([line], {**LIT, models.IGNITE_STANDING: standing})[1] == pytest.approx(0.68)
    assert models.ignite_self_damage([line], LIT)[1] == pytest.approx(0.04)
    build = SimpleNamespace(call=lambda what, **_: {"skills": []} if what == "activeSkills" else dict(LIT), ignite_standing=standing)
    assert "0.68/s Ignites" in assumptions.siphon_rates(build)[1]
