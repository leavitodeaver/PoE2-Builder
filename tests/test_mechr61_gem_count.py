"""(MECHR61 row 4) A pasted build's own minion count (a gem at 8 is 8 minions, set with Spirit): PoB's Full DPS entry is already
multiplied by it, so our count model only adds what is left, and the death model reads all 8 (POE2T36858 / 36859)."""
from __future__ import annotations

import pytest

from builder.search import assumptions, models
from builder.search.objective import Objective


class _Objective:
    main_entry = None

    def __init__(self):
        self.entry_scales = {}


class _Build:
    def __init__(self, entries, main=None):
        self.objective, self.entries, self.main = _Objective(), entries, main
        self.objective.main_entry = main

    def groups(self):
        return [{"index": i, "enabled": True, "fullDPS": True} for i in (1, 2, 3)]

    def main_group(self):
        return {"index": 2 if self.main else 1}

    def call(self, what, **kw):
        return {"SkillDPS": self.entries} if what == "stats" else {"types": []}


def warriors(limit, count=1, group=2, name="Skeletal Warrior Minion"):
    """As the bridge gives them: the limit is the gem's count where that is above the 2 a fresh gem summons."""
    return models.Skill(name=name, group=group, summon={"limit": max(limit, count), "persistent": True, "duration": 0, "desired": limit,
                                                        "gemCount": count, "limitFrom": "count" if count > limit else "desired"})


def counted(build, *skills):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build, a.minion_cache = build, None
    return a.minion_counts(list(skills))


@pytest.mark.parametrize("count, scale, minions", [(1, 2.0, 2), (2, 1.0, 2), (8, 1.0, 8)])
def test_pobs_own_count_is_not_counted_again(count, scale, minions):
    build = _Build([{"name": "Skeletal Warrior Minion", "dps": 100.0, "count": count}])
    notes = counted(build, warriors(2, count))
    assert build.objective.entry_scales["Skeletal Warrior Minion"] == pytest.approx(scale)
    assert 100 * count * scale == 100 * minions  # (8 in one gem read as 16 before)
    assert notes[0]["label"].startswith(f"Skeletal Warrior Minion: {minions} minions")
    assert ("the gem's count, " in notes[0]["basis"]) is (count > 1)


def test_a_skill_fixed_at_one_minion_stays_one():
    """Infernal Hound and the like (skill_desired_amount_override 1): the bridge keeps the limit at 1, PoB counts the pasted 3."""
    build = _Build([{"name": "Summon Infernal Hound", "dps": 100.0, "count": 3}], main="Summon Infernal Hound")
    counted(build, models.Skill(name="Summon Infernal Hound", group=2, summon={
        "limit": 1, "persistent": True, "duration": 0, "desired": 1, "fixed": 1, "gemCount": 3, "limitFrom": "desired"}))
    assert build.objective.entry_scales["Summon Infernal Hound"] == pytest.approx(1 / 3)
    assert Objective.main_entry_scale(build.objective) == pytest.approx(1.0)  # (the main's own DPS is one minion's)


def test_two_copies_at_their_own_counts():
    # 8 in one gem, 2 in another left at a count of 1: PoB holds 8 + 1 of them, 10 stand
    build = _Build([{"name": "Skeletal Warrior Minion", "dps": 100.0, "count": 8}, {"name": "Skeletal Warrior Minion", "dps": 100.0, "count": 1}])
    counted(build, warriors(2, 8, 2), warriors(2, 1, 3))
    assert build.objective.entry_scales["Skeletal Warrior Minion"] * 900 == pytest.approx(1000)


def test_a_minion_main_keeps_its_count_in_the_main_skill_score():
    """Outside Full DPS the main's DPS is one minion's: PoB's count isn't in it, so the objective multiplies it in."""
    build = _Build([{"name": "Skeletal Warrior Minion", "dps": 100.0, "count": 8}], main="Skeletal Warrior Minion")
    counted(build, warriors(2, 8))
    assert build.objective.main_gem_count == 8
    read = Objective.main_entry_scale
    assert read(build.objective) == pytest.approx(8.0)
    build.objective.main_entry = "Spark"  # (another main: nothing)
    counted(build, warriors(2, 8))
    assert build.objective.main_gem_count == 1.0 and read(build.objective) == 1.0


def test_a_temporary_minions_pasted_count_is_left_as_it_is():
    build = _Build([{"name": "Imps", "dps": 100.0, "count": 4}])
    counted(build, models.Skill(name="Imps", group=2, summon={"limit": 4, "duration": 8, "persistent": False, "gemCount": 4}))
    assert build.objective.entry_scales["Imps"] == 1.0


def test_the_army_dies_as_an_army():
    """8 Warriors the boss reaches: more of them wait on the one timer, so a smaller share is alive than of 2."""
    def alive(skill):
        stats = {models.MINION_BOSS_KILLS_STAT: {(skill.name, 2): (0.11, "0.11/s", {})}}
        return models.minion_alive_copies([skill], None, stats, [skill], 0.0)[(skill.name, 2)][0]

    assert alive(warriors(2, 8)) < alive(warriors(2, 1)) - 0.02


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_bridge_reads_the_gems_count(engine):
    """Real PoB: a Skeletal Warrior gem at 1 is the 2 it summons, at 8 it is 8 (persistent: no Limit)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Skeletal Warrior 20/0 1")

    def summon(name="Skeletal Warrior"):
        return next(s["summon"] for s in engine.call("activeSkills")["skills"] if name in s["name"] and s.get("summon"))

    fresh = summon()
    assert (fresh["limit"], fresh["gemCount"], fresh["limitFrom"]) == (2, 1, "desired")
    engine.call("setGemCount", group=1, gem=1, count=8, fields=[])
    pasted = summon()
    assert (pasted["limit"], pasted["gemCount"], pasted["limitFrom"]) == (8, 8, "count")
    # a skill whose number the game fixes keeps it, whatever count was pasted
    engine.call("addSkillGroup", text="Summon Infernal Hound 20/0 1")
    engine.call("setGemCount", group=2, gem=1, count=3, fields=[])
    hound = summon("Infernal Hound")
    assert (hound["limit"], hound["gemCount"], hound["fixed"]) == (1, 3, 1)
