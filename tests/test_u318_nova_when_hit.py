"""(U318) A Nova that goes off by itself when you are Hit stays around you: Astral Projection doesn't put it on the enemy that hit you
(seen in game, 30 Dec 2026). For the other triggers the target stays the headline, UNVERIFIED, with the around-you reading beside it."""
import re
from types import SimpleNamespace

import pytest

from builder.pob import data10
from builder.search import conditions, models
from builder.search.assumptions import Assumptions

STATS = {"AreaOfEffectRadius": 13.0}


class Build:
    """One group: `skills`, the last of them the main one, Astral Projection on it or not."""

    def __init__(self, *skills: str, projection: bool = True):
        self.skills, self.on = list(skills), {models.NOVA_AT_TARGET_STAT: 1} if projection else {}
        self.ctx = SimpleNamespace(gems={skills[-1]: {"skillTypes": ["Spell", "Nova", "Area", "Triggered"]}}, request=None)

    def main_group(self):
        return {"index": 2, "mainActiveSkill": len(self.skills), "skills": [{"name": n} for n in self.skills]}

    def call(self, method, **_):
        if method == "stats":
            return dict(STATS)
        assert method == "activeSkills"
        return {"skills": [{"name": n, "group": 2, "triggered": n == self.skills[-1], "levelStats": {},
                            "supportStats": self.on if n == self.skills[-1] else {}} for n in self.skills]}


def cascade(build) -> dict:
    found = [models.Skill(n, group=2, spell=True, triggered=n == build.skills[-1], support_stats={models.CASCADES_PER_SIDE: 1})
             for n in build.skills]
    read = SimpleNamespace(build=build)
    around = Assumptions.around_you(read, found, found[-1], [])
    where = Assumptions.cascade_nova(read, found, found[-1], [])
    mods, notes = models.spell_cascade_model(found[-1], STATS, 0.3, "a 0.3 m boss", **where)
    return {"around": around, "more": mods[0]["value"], "says": notes[0]["basis"]}


@pytest.fixture(autouse=True)
def types(monkeypatch):
    import builder.search.context as context

    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: ["Spell", "Nova", "Area", "Triggered"])


@pytest.mark.parametrize("skills", [("Blazing Glare",), *((meta, "Ice Nova") for meta in models.NOVA_WHEN_HIT_METAS)])
def test_a_nova_that_goes_off_when_you_are_hit_stays_around_you(skills):
    got, without = cascade(Build(*skills)), cascade(Build(*skills, projection=False))
    assert got["around"] and got["more"] == without["more"] < 200 and "seen in game" in got["says"] and "if it did, x3" in got["says"]
    assert "seen in game" not in without["says"]  # (nothing would move it: nothing to say)
    assert ("UNVERIFIED for this gem" in got["says"]) == (len(skills) == 2)
    reach, how = conditions.nova_reach(Build(*skills))
    assert reach == conditions.nova_reach(Build(*skills, projection=False))[0] > 1.3 and "seen in game" in how
    main = models.Skill(skills[-1], group=2, spell=True, triggered=True)
    assert models.nova_reach_model(main, reach, how, 5.0)[0][0]["value"] == -100  # (from 5 m it doesn't reach the boss)


def test_another_triggers_nova_keeps_the_target_unverified_with_both_readings():
    got = cascade(Build("Cast on Critical", "Ice Nova"))
    assert not got["around"] and got["more"] == pytest.approx(200) and "UNVERIFIED" in got["says"]
    assert re.search(r"around you, its side areas x\d\.\d\d \(the row\)", got["says"])
    reach, how = conditions.nova_reach(Build("Cast on Critical", "Ice Nova"))
    assert reach is None and "UNVERIFIED for a triggered Nova" in how and "if it lands around you, it reaches" in how


def test_bone_cages_rings_follow_the_same_rule():
    hit, other = cascade(Build("Cast when Damage Taken", "Bone Cage")), cascade(Build("Cast on Critical", "Bone Cage"))
    assert "around you" in hit["says"] and "if it did, x" in hit["says"] and "UNVERIFIED): x" in other["says"]
    assert hit["more"] == cascade(Build("Cast when Damage Taken", "Bone Cage", projection=False))["more"]


def test_the_names_are_those_of_the_live_data():
    folder = data10.overlay_dir() if data10.active() else None
    if folder is None:
        pytest.skip("no 1.0 data")
    own, named = set(), set()
    for path in folder.rglob("Skills/*.lua"):
        for body in path.read_text(encoding="utf-8", errors="replace").split("\nskills[")[1:]:
            name = body.partition('name = "')[2].partition('"')[0]
            if all(x in body for x in ("[SkillType.Nova]", "[SkillType.Triggered]")) and ("cast_when_hit" in body or "cast_on_damage_taken" in body):
                own.add(name)
            named |= {name} & set(models.NOVA_WHEN_HIT_METAS)
    assert own == set(models.NOVA_WHEN_HIT) and named == set(models.NOVA_WHEN_HIT_METAS)
