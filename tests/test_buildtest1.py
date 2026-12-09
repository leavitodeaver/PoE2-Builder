"""BUILDTEST1's pure tests (the BUILD-TEST lane's fixes)."""

from builder.search.inner import granted_skill_is


def test_a_granted_skill_is_found_by_its_gem_name_too() -> None:
    """bt03 (POE2T16614): The Dark Defiler's group lists the skill as PoB names it, "Skeletal Warrior Minion", and the
    gem as "Skeletal Warrior" (the request's name). adopt_granted_skill compared the skill's name alone and reported
    "Skeletal Warrior didn't appear after taking The Dark Defiler": a false INFEASIBLE."""
    group = {"gems": [{"name": "Skeletal Warrior", "skillId": "SummonSkeletalWarriorsPlayer", "support": False}],
             "skills": [{"id": "SummonSkeletalWarriorsPlayer", "name": "Skeletal Warrior Minion"}]}
    active = group["skills"][0]
    assert granted_skill_is(group, active, "Skeletal Warrior")
    assert granted_skill_is(group, active, "Skeletal Warrior Minion")
    assert not granted_skill_is(group, active, "Skeletal Sniper")
    # another gem's name in the group doesn't count for this skill
    other = {"gems": [*group["gems"], {"name": "Raise Zombie", "skillId": "RaiseZombiePlayer"}], "skills": group["skills"]}
    assert not granted_skill_is(other, active, "Raise Zombie")
    assert not granted_skill_is({"skills": [active]}, active, "Skeletal Warrior")  # no gems listed: the name alone


def test_an_outside_minion_gives_back_pobs_presence_regeneration() -> None:
    """AUDIT67 A67-47 (COV78-V7's OVERCOUNT): PoB gives the parsed "Allies in your Presence Regenerate N% of your
    Maximum Life / N Life per second" lines to EVERY minion (ModCache 5621-5629: ExtraAura onlyAllies LifeRegenPercent /
    LifeRegen), so PoB's minionLifeRegen held them for a copy outside your Presence too, while its note said it had none.
    A 2,000-Life minion with PoB's 200 Life/s, of which 2% of its Life (40) and the flat 75 are those lines: outside, 85."""
    from builder.search import models
    from builder.search.assumptions import Assumptions, minion_heals
    from builder.search.models import Skill
    from test_mechb111 import _GuardBuild

    lines = ["Allies in your Presence Regenerate 2% of your Maximum Life per second",
             "Allies in your Presence Regenerate 75 Life per second"]
    assert models.presence_regen_in_pob(lines, 2000.0)[0] == 115.0
    assert models.presence_regen_in_pob(["Allies in your Presence Regenerate 3% of their Maximum Life per second"],
                                        2000.0)[0] == 0.0  # (PoB parses the "their" form to nothing: nothing to take)

    class Regen(_GuardBuild):
        ROW = {**_GuardBuild.ROW, "minionLifeRegen": 200.0}

        def __init__(self):
            super().__init__(arbiter=False)

        def call(self, method, **kw):
            if method == "sourceLines":
                return {"lines": [{"text": t} for t in lines]}
            if method == "stats":
                return {"Life": 5000.0, "LifeRegen": 0.0, "LifeRegenInc": 0.0, "enemySkillTime": 0.0, "Ward": 0.0,
                        "PresenceRadius": 40.0}
            return super().call(method, **kw)

    name = "Skeletal Warrior Minion"
    found = [Skill(name, group=1, summon={"limit": 2, "duration": 0, "persistent": True, "melee": True})]
    build = Regen()
    rows = Assumptions(build).minion_rows(found)
    near = minion_heals(build, found, rows, [(name, 1)], None, 0.0, 3.0, 0.5)
    far = minion_heals(build, found, rows, [(name, 1)], None, 0.0, 8.0, 0.5)
    # inside: PoB's 200 with the "your" line read on YOUR 5,000 Life (MECHB82: + 2% x (5,000 - 2,000) = +60)
    assert near[2][(name, 1)] == 260.0
    # outside: PoB's 200 less its own 2% x 2,000 + 75 = 85; the note says what was taken back
    assert far[2][(name, 1)] == 85.0
    assert "taken back" in far[0][(name, 1)][1] and "outside your Presence" in far[0][(name, 1)][1]
