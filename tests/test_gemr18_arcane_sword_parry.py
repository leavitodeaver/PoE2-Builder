"""GEMR18 (AUDIT100 A67-391): Arcane Parry's Arcane Wave reads the dual-sword Parry (mech-r1's key in the build's
parried_seconds) as "your Parry", not only a skill named Parry."""
from builder.search import r10_gemr1
from builder.search.models import Skill


def test_arcane_parry_source_takes_the_parry_skill_or_the_dual_sword_parry():
    assert r10_gemr1.arcane_parry_source([Skill("Parry", 2)], {})
    sword = {"_parried_seconds": {r10_gemr1.SWORD_PARRY_KEY: 1.5}}
    assert r10_gemr1.arcane_parry_source([Skill("Sword Slash", 1)], sword)
    assert not r10_gemr1.arcane_parry_source([Skill("Sword Slash", 1)], {"_parried_seconds": {}})
    # (Refutation isn't a Parry, R30-8: no source by itself)
    assert not r10_gemr1.arcane_parry_source([Skill("Refutation", 2)], {})


def test_the_key_matches_mech_r1_when_present():
    try:
        from builder.search.mechr1 import SWORD_PARRY_KEY
    except ImportError:
        return  # (gem-10 alone: the literal stands for it)
    assert SWORD_PARRY_KEY == r10_gemr1.SWORD_PARRY_KEY
