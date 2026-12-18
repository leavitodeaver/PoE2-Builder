"""MECHR19 (17 Dec 2026): Blighted Blade's "50% chance to Wither on Hit for 4 seconds with Ambushing Dagger Skills" (1.0 stat
withered_on_hit_%_chance_with_ambushing_dagger_skills; nothing read it, PoB doesn't parse it: POE2T31417). Counted in
conditions._withered_stacks at the main skill's hits x its Ambush share (build.ambush_share, the build's own Stealth
sources; none: 0) x the stated duration, on a Dagger Skill main only."""
from __future__ import annotations

import pytest

from builder.search import conditions

LINE = "50% chance to Wither on Hit for 4 seconds with Ambushing Dagger Skills"


def _stats(share: float, dagger: bool = True, speed: float = 2.0) -> dict:
    return {"Speed": speed, "HitChance": 100.0, conditions.AMBUSH_SHARE_KEY: share, conditions.MAIN_DAGGER_KEY: dagger}


def test_line_matches():
    m = conditions.WITHER_AMBUSH_DAGGER.match(LINE)
    assert m and m.group(1) == "50" and m.group(2) == "4"


def test_stacks_at_the_ambush_share():
    stacks = conditions._withered_stacks([LINE], _stats(0.25))[0]
    assert stacks == pytest.approx(0.5 * 2.0 * 0.25 * 4.0)  # chance x hits/s x Ambush share x duration = 1.0


def test_no_ambush_no_stacks():
    assert conditions._withered_stacks([LINE], _stats(0.0))[0] == 0


def test_not_a_dagger_skill_no_stacks():
    assert conditions._withered_stacks([LINE], _stats(0.5, dagger=False))[0] == 0


def test_capped_at_ten():
    assert conditions._withered_stacks([LINE], _stats(1.0, speed=20.0))[0] <= conditions.WITHERED_MAX


def test_dagger_skill_reads_weapon_types():
    assert conditions.dagger_skill({"weaponTypes": ["Dagger"]})
    assert not conditions.dagger_skill({"weaponTypes": ["Dagger", "Claw", "OneHandSword"]})
    assert not conditions.dagger_skill(None)


def test_attack_main_gets_can_wither():
    assert conditions.wither_source_flags([LINE], {"Attack"})
    assert not conditions.wither_source_flags([LINE], {"Spell"})


def test_the_old_chance_regex_never_read_it():
    assert not conditions.WITHER_CHANCE.search(LINE)
