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
