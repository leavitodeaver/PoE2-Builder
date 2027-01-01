"""U507 (AUD1, an OVERCOUNT): Spiralling Conspiracy's ravens circle YOU and hurt what stands near you, yet their damage over time counted
on a boss 5 m away. Now it reads where the build stands, and the search tries standing within reach. Pure: stand-in builds, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, conditions, models

WIDE = bosses.hit_radius({"_boss": bosses.DEFAULT})[0]
FULL = 2.0 * math.sqrt(1 + 0.05 * 30)  # (30 ravens, 5% more area each)


class _Build:
    """A level 20 flock (a raven each 1.05 s) in group 3; Path of Building counts `counted` ravens in the radius it gives."""
    ctx = objective = None
    stats: dict = {}

    def __init__(self, metres=5.0, radius=None, counted=0.0, skills=("Spiralling Conspiracy",)):
        self.metres, self.radius, self.counted = metres, radius, counted
        self.rows = [{"index": 3, "enabled": True, "gems": [], "skills": [{"name": s} for s in skills]}]
        self.asked: list = []

    def groups(self):
        return self.rows

    def call(self, what, **given):
        if what == "minionSkillHit":
            self.asked.append((given["index"], given["active"], given["skill"]))
            return {"AreaOfEffectRadius": self.radius, "ravens": self.counted}
        level = {models.RAVEN_INTERVAL_STAT: 1050, models.RAVEN_POWER_STAT: 1}
        return {"activeSkills": {"skills": [{"name": s["name"], "levelStats": level} for s in self.rows[0]["skills"]]},
                "facts": {"passives": []}, "getConfig": {"input": {"enemyDistance": self.metres * 10}}}[what]


@pytest.fixture
def flock(monkeypatch):
    """raven_flock over a stand-in build, in a 20 s fight that starts with a full flock."""
    monkeypatch.setattr(assumptions.conditions_mod, "boss_in_presence", lambda *a: {"_boss_in_presence": True, "_boss_presence_how": "near"})
    monkeypatch.setattr(assumptions.flasks_mod, "fight_length", lambda b: (20.0, "20 s"))
    monkeypatch.setattr(assumptions.packs_mod, "kill_stats", lambda *a: {})
    monkeypatch.setattr(assumptions, "mad_flight", lambda *a: (7.0, [], [{"label": "Mad Flight"}], {}))
    return assumptions.raven_flock


def test_beyond_its_radius_the_flock_does_the_boss_no_damage_over_time(flock):
    dps, mods, notes = flock(_Build(FULL + WIDE + 0.1))
    cut = mods[-1]
    assert (cut["name"], cut["type"], cut["value"]) == ("Damage", "MORE", -100)
    # (the Minions of that group alone, and damage over time alone: Mad Flight's Hits, which you aim at the boss, stay)
    assert cut["minion"] and cut["group"] == 3 and cut["modFlags"] == ["Dot"] and dps == 7.0
    assert notes[0]["value"].startswith("0 damage over time") and f"from {FULL + WIDE:.1f} m; this build fights" in notes[0]["basis"]
    assert "mean 30.0" in notes[0]["basis"] and "doesn't reach the boss" in notes[0]["play"] and notes[1]["label"] == "Mad Flight"


@pytest.mark.parametrize("metres", [2.0, FULL + WIDE])
def test_within_it_nothing_is_taken_off(flock, metres):
    _, mods, notes = flock(_Build(metres))
    assert [m["name"] for m in mods] == ["Multiplier:MistRavenCount"] and "30.0 ravens" in notes[0]["value"]
    assert f"it reaches the boss from {FULL + WIDE:.1f} m" in notes[0]["basis"]


def test_the_switch_counts_it_at_any_distance(flock, monkeypatch):
    monkeypatch.setattr(conditions, "FLOCK_REACH", False)
    build = _Build(5.0)
    _, mods, notes = flock(build)
    assert [m["name"] for m in mods] == ["Multiplier:MistRavenCount"] and "reaches" not in notes[0]["basis"] and build.asked == []
    assert conditions.around_places(build, 5.0) == {}


def test_the_radius_is_the_engines_at_the_ravens_asked_for():
    # Path of Building gives 2.4 m with 10 ravens counted (more area on Minions): 30 ravens widen that by the ratio of their areas
    build = _Build(radius=24.0, counted=10.0)
    assert conditions.flock_metres(build, 3, 1) == pytest.approx(2.4)
    assert conditions.flock_metres(build, 3, 1, 30.0) == pytest.approx(2.4 * math.sqrt(2.5 / 1.5))
    assert build.asked[0] == (3, 1, "ApplyTangmazuSwarmAuraPlayer")
    assert conditions.flock_metres(SimpleNamespace(call=None), 3, 1) == 2.0  # (nothing read: the skill's own 2 m)
    assert conditions.flock_metres(_Build(counted=30.0), 3, 1) == pytest.approx(FULL)


def test_the_search_tries_standing_within_it():
    build = _Build(radius=10 * FULL, counted=30.0)
    reach = conditions.around_reach(build, FULL)[0]
    far = reach + 1.0
    assert conditions.around_places(build, far) == {conditions.nova_stand(far, reach): "within reach of Spiralling Conspiracy's flock"}
    assert conditions.around_places(build, 2.0) == {} and conditions.around_places(_Build(skills=("Spark",)), 5.0) == {}
