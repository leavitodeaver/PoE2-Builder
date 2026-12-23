"""SEARCHB50, FRESH1's D89: starting from a skeleton-minion build (Continue, one part only, a pasted code) added a second, bare copy
of the minion and made that one the main skill: "added Skeletal Arsonist as the main skill (your code doesn't have it)"
(POE2T37204). PoB calls the skill "Skeletal Arsonist Minion", the request and the gem "Skeletal Arsonist"."""

from __future__ import annotations

from builder.search.inner import main_group_of

ARSONIST = {"index": 3, "gems": [{"name": "Skeletal Arsonist", "skillId": "SummonSkeletalArsonistsPlayer"},
                                 {"name": "Feeding Frenzy", "skillId": "SupportFeedingFrenzy", "support": True}],
            "skills": [{"id": "SummonSkeletalArsonistsPlayer", "name": "Skeletal Arsonist Minion"}]}
SNIPER = {"index": 1, "gems": [{"name": "Skeletal Sniper", "skillId": "SummonSkeletalSnipersPlayer"}],
          "skills": [{"id": "SummonSkeletalSnipersPlayer", "name": "Skeletal Sniper Minion"}]}


def test_a_minions_own_group_is_found_by_its_gems_name():
    assert main_group_of([SNIPER, ARSONIST], "Skeletal Arsonist") == (3, 1)
    assert main_group_of([SNIPER], "Skeletal Arsonist") is None  # (another minion's group isn't it)


def test_the_codes_main_group_goes_first():
    copy = {**ARSONIST, "index": 5, "main": True}
    assert main_group_of([ARSONIST, copy], "Skeletal Arsonist") == (5, 1)


def test_a_skills_own_name_goes_before_its_gems():
    """A crossbow gem's own id is its ammunition's skill; the shot that carries the gem's plain name comes after it."""
    crossbow = {"index": 2, "main": True, "gems": [{"name": "Fragmentation Rounds", "skillId": "FragAmmo"}],
                "skills": [{"id": "FragAmmo", "name": "Load Fragmentation Rounds"}, {"id": "Frag", "name": "Fragmentation Rounds"}]}
    assert main_group_of([crossbow], "Fragmentation Rounds") == (2, 2)
