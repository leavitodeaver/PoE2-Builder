"""MISSING13 U273 (AUDIT113's A67-685, an OVERCOUNT): Deadly Resolve's slash is 3 m long and was counted from 5 m away. A build that
channels a skill with it stands within its reach, unless standing back is worth more; out of reach it counts 0."""
from types import SimpleNamespace

import pytest

from builder.search import bosses, conditions, models
from builder.search.inner import Search
from builder.search.models import Skill

TYPES = {"Crushing Earth": ["Spell", "Channel", "Area"], "Ice Shot": ["Attack", "Projectile"], "Flame Breath": ["Spell", "Channel"]}
WIDE = bosses.HIT_RADIUS[bosses.DEFAULT]


@pytest.fixture(autouse=True)
def types(monkeypatch):
    monkeypatch.setattr("builder.search.context.skill_types_of", lambda ctx, name: TYPES.get(name, []))


def build_of(main="Crushing Earth", radius=30.0, slash=True, metres=None, boss=None):
    skills = [{"name": main}] + ([{"name": models.DEADLY_RESOLVE}] if slash else [])
    group = {"index": 3, "mainActiveSkill": 1, "enabled": True, "skills": skills, "gems": [{"name": main}]}
    build = SimpleNamespace(score=0.0, stats={}, ctx=SimpleNamespace(request=SimpleNamespace(boss=boss) if boss else None),
                            groups=lambda: [group], main_group=lambda: group, asked=[])

    def call(name, **kw):
        if name == "useRates":
            build.asked.append(kw)
            return {"rates": [{"areaRadius": radius}]}
        return {"sourceLines": {"lines": []}, "stats": {"PresenceRadius": 40},
                "getConfig": {"input": {"enemyDistance": metres * 10} if metres else {}}}[name]

    build.call = call
    return build


def test_the_slash_reaches_its_radius_and_the_bosss():
    build = build_of()
    reach, how = conditions.slash_reach(build)
    assert reach == pytest.approx(3.0 + WIDE) and "3.0 m from you" in how
    assert build.asked == [{"indices": [3], "actives": [2]}]  # (the slash's own row, not the main skill's)
    assert conditions.slash_reach(build_of(boss="Atziri, the Fell Serpent"))[0] > reach  # (a wider boss is reached from further)


def test_a_halved_area_reaches_less_far_and_melee_stays_in_reach():
    assert conditions.slash_reach(build_of(radius=21.2))[0] == pytest.approx(2.12 + WIDE)
    assert conditions.slash_reach(build_of(radius=10.0))[0] == conditions.MELEE_DISTANCE
    assert conditions.slash_reach(build_of(radius=0.0))[0] == pytest.approx(conditions.SLASH_METRES + WIDE)  # (none read: the game's own)


def test_no_reach_without_the_slash_or_a_channelled_main():
    assert conditions.slash_reach(build_of(slash=False)) == (None, "")
    assert conditions.slash_reach(build_of(main="Ice Shot")) == (None, "")
    assert conditions.slash_reach(SimpleNamespace()) == (None, "") and conditions.slash_place(SimpleNamespace(), None) is None


def slashes(away):
    main, slash = Skill("Crushing Earth", group=3), Skill(models.DEADLY_RESOLVE, group=3, attack=True, triggered=True)
    mods, notes = models.deadly_resolve_model([main, slash], {"enemySkillTime": 2.0, "EvadeChance": 0}, main, True, away)
    return next(m["value"] for m in mods if m["key"] == "triggerRate"), notes[0]


def test_out_of_reach_the_slash_counts_nothing():
    rate, note = slashes((5.0, 3.3, "how far"))
    assert rate == 0.0 and note["value"] == 0 and "stands 5 m away" in note["basis"] and "within 3.3 m" in note["play"]


def test_within_reach_it_counts_as_before_and_says_where_to_stand():
    before, plain = slashes(None)
    rate, note = slashes((3.3, 3.3, "how far"))
    assert rate == before > 0 and "Stand within 3.3 m" in note["play"] and "Stand within" not in plain["play"]


def test_the_place_is_the_builds_own_distance():
    main = Skill("Crushing Earth", group=3)
    assert conditions.slash_place(build_of(metres=5.0), main)[:2] == pytest.approx((5.0, 3.0 + WIDE))
    assert conditions.slash_place(build_of(metres=2.0), main)[0] == 2.0


def search_of(build, scores):
    held = SimpleNamespace(main_types={"Spell", "Channel"}, main_skill=build.main_group()["skills"][0]["name"], distance=None)
    build.objective = SimpleNamespace(value=lambda stats: build.score, choice_key=lambda stats: (True, 0.0, build.score))
    edge = conditions.nova_stand(5.0, conditions.slash_reach(build)[0])
    search = SimpleNamespace(conditions=held, build=build, tried=[])

    def settle():
        at = held.distance[0] if held.distance else edge
        search.tried.append(at)
        build.score = scores.get(at, 0.0)
        return True

    search.settle = settle
    return search, edge


def test_the_search_stands_within_the_slash_where_that_is_worth_more():
    search, edge = search_of(build_of(), {3.3: 12.0, 5.0: 10.0})
    Search.choose_distance(search)
    assert edge == pytest.approx(3.3) and search.conditions.distance is None  # (its natural place now)
    assert {3.3, 5.0} <= set(search.tried)


def test_the_search_stands_back_where_that_is_worth_more():
    search, _ = search_of(build_of(), {3.3: 10.0, 5.0: 12.0})
    assert Search.choose_distance(search) is True
    metres, why = search.conditions.distance
    assert metres == 5.0 and "Deadly Resolve" in why


def test_a_build_without_the_slash_has_no_new_distance_to_try():
    search, _ = search_of(build_of(slash=False), {5.0: 1.0})
    Search.choose_distance(search)
    assert search.tried == [] and search.conditions.distance is None


def test_the_natural_place_follows_the_slash():
    units, why = conditions._boss_distance([], {"_main_types": {"Spell", "Channel"}, "_nova_reach": conditions.slash_reach(build_of()),
                                                "PresenceRadius": 40})
    assert units == pytest.approx(33) and "Deadly Resolve's slash" in why
