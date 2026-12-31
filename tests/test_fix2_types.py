"""FIX2, U344: a main skill that is no gem to socket (a weapon's, an ascendancy's, a passive's own) had no types in the
rules for part-time states, so "is it an Attack, a Spell, a Melee skill?" was answered no for every one of them."""
from types import SimpleNamespace

import pytest

from builder.data import skill_parts
from builder.request.schema import BuildRequest
from builder.search import bosses, conditions
from builder.search.context import Context, gem_named, make_payload, skill_types_of

KINDS = {"Attack", "Spell", "Melee"}


@pytest.fixture(scope="module")
def ctx():
    return Context(make_payload(BuildRequest(main_skill="Fireball", level=90)))


@pytest.mark.parametrize("skill, kinds", [
    ("Forge of the Molten One", {"Attack", "Melee"}),  # an ascendancy's
    ("Fragments of the Past", {"Attack"}),  # its gem is spelled "Fragments Of The Past"
    ("Vile Effusion", {"Spell"}),  # Dark Effigy's Projectiles: a part, no gem
    ("Arcane Wave", {"Attack", "Melee"}),  # Arcane Parry's
    ("Fireball", {"Spell"}),
])
def test_a_skills_kinds_are_known_whoever_gives_it(ctx, skill, kinds):
    assert KINDS & set(skill_types_of(ctx, skill)) == kinds


def test_what_can_be_socketed_stays_its_own_question(ctx):
    assert "Forge of the Molten One" not in ctx.gems and gem_named(ctx, "Forge of the Molten One")
    assert gem_named(ctx, "Vile Effusion") == {} and gem_named(ctx, None) == {} and skill_types_of(ctx, "No Such Skill") == []
    assert gem_named(None, "Fireball") == {}  # (a stand-in without a context)


def test_a_name_that_is_an_attack_here_and_a_spell_there_has_no_answer(ctx):
    """Living Bolt is Living Lightning's or Conduit of the Stormy Seas': the caller asks PoB's flag of the copy."""
    assert "Living Bolt" not in skill_parts.types_by_name() and skill_types_of(ctx, "Living Bolt") == []


def rules(ctx, main, *skills, active=1):
    group = {"index": 1, "enabled": True, "mainActiveSkill": active, "skills": [{"name": n} for n in skills or (main,)]}
    return conditions.Conditions(SimpleNamespace(ctx=ctx, main_group=lambda: group, groups=lambda: [group]), main)


def test_a_melee_line_counts_for_an_ascendancys_melee_attack(ctx):
    kinds = rules(ctx, "Forge of the Molten One").main_types
    assert conditions.qualifies("Melee Hits have 25% chance to Maim", kinds)
    assert conditions.qualifies("Attacks have 25% chance to Maim on Hit", kinds)
    assert not conditions.qualifies("Spells have 25% chance to Blind Enemies on Hit", kinds)


def test_the_part_that_hits_brings_its_kind(ctx):
    """Dark Effigy itself is a Totem's Spell or neither; its hits are Vile Effusion's, a Spell. Arcane Parry's are an Attack's."""
    alone, hitting = rules(ctx, "Arcane Parry").main_types, rules(ctx, "Arcane Parry", "Arcane Parry", "Arcane Wave", active=2).main_kinds()
    assert conditions.qualifies("Attacks have 25% chance to Maim on Hit", hitting)
    assert hitting - alone <= conditions.PART_KINDS  # (what the hit is, not how the part comes about)
    assert "Spell" in rules(ctx, "Dark Effigy", "Dark Effigy", "Vile Effusion", active=2).main_kinds()


def test_a_melee_player_leaves_the_banner(ctx):
    """banner_stay asks whether the main skill is Melee: Forge of the Molten One's player walks as a Strike's does."""
    boss = {"_boss": bosses.DEFAULT}
    own, strike, spell = (conditions.banner_stay(rules(ctx, n).main_types, boss, 20.0)[0]
                          for n in ("Forge of the Molten One", "Boneshatter", "Fireball"))
    assert own == strike < spell == 1.0
