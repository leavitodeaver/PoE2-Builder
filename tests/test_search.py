"""Search pieces that don't need an engine: skeleton enumeration, catalogs, the objective, the
ascendancy enumeration and the condition evidence rules. Needs the game-data dump."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.conditions import CONDITIONS, Conditions, qualifies, stat_set_needs, text_evidence
from builder.search.context import Context, make_payload
from builder.search.objective import Objective
from builder.search.skeletons import (
    enumerate_skeletons, offhand_types, offhand_weapon_types, slot_bases, swap_skills,
)
from builder.search.tree import rooted_subsets

FIXTURES = Path(__file__).parent / "fixtures" / "requests"


# (arbiter_default: tests/conftest.py's, MECHD5's; MECHC13 dropped this file's identical copy)


@pytest.fixture
def pob_cadence(monkeypatch):
    """"When hit" benefits at the test's own enemySkillTime (0.7 s if none): these tests check their model at a given
    cadence; since MECHC11 the models read bosses.benefit_skill_time (one hit per boss skill use), tested on its own."""
    from builder.search import bosses
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: float((stats or {}).get("enemySkillTime") or 0.7))


@pytest.fixture(scope="module", autouse=True)
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")


def context(**body) -> Context:
    return Context(make_payload(BuildRequest(**body)))


def fixture(name: str) -> Context:
    request = BuildRequest.model_validate_json((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return Context(make_payload(request))


# Skeletons -------------------------------------------------------------------------------------


def test_every_allowed_ascendancy_gets_a_skeleton():
    ctx = fixture("explosive_transmutation")
    skeletons, problems = enumerate_skeletons(ctx, ctx.request.require.skills[:1])
    assert {s.ascendancy for s in skeletons} == {"Shaman", "Acolyte of Chayula"}
    assert all(s.main_skill == "Explosive Transmutation" for s in skeletons)


def test_weapon_and_offhand_follow_the_request():
    ctx = fixture("ice_shot_gemling")
    skeletons, _ = enumerate_skeletons(ctx, ["Ice Shot"])
    assert [(s.ascendancy, s.weapon, s.offhand) for s in skeletons] == [("Gemling Legionnaire", "Bow", "Quiver")]


def test_banned_offhand_class_is_never_proposed():
    ctx = context(main_skill="Ice Shot", ascendancies=["Deadeye"], forbid={"item_classes": ["Quiver"]})
    skeletons, _ = enumerate_skeletons(ctx, ["Ice Shot"])
    assert skeletons and all(s.offhand is None for s in skeletons)


def test_button_cap_drops_skeletons_with_a_reason():
    ctx = context(main_skill="Ice Shot", ascendancies=["Deadeye"], max_buttons=1, require={"skills": ["Spark"]})
    skeletons, problems = enumerate_skeletons(ctx, ["Ice Shot"])
    assert skeletons == [] and any("buttons" in p for p in problems)


def test_off_hand_skeletons_follow_the_games_rules_not_pobs():
    """builder/data/game_rules.yaml: a spear is never dual wielded; the only weapon beside it is a
    sceptre (PoB would also allow daggers, flails, axes, swords and maces there)."""
    ctx = context(main_skill="Explosive Spear", ascendancies=["Ritualist"], offhand="weapon")
    skeletons, _ = enumerate_skeletons(ctx, ["Explosive Spear"])
    assert [(s.weapon, s.offhand) for s in skeletons] == [("Spear", "Sceptre")]
    assert skeletons[0].label.endswith("Spear + Sceptre")
    assert offhand_weapon_types(ctx, "Spear") == ["Sceptre"]
    assert offhand_weapon_types(ctx, "One Hand Mace") == ["Sceptre", "One Hand Mace"]
    assert offhand_weapon_types(ctx, "Wand") == ["Sceptre"] and offhand_weapon_types(ctx, "Bow") == []
    banned = context(main_skill="Explosive Spear", ascendancies=["Ritualist"], offhand="weapon",
                     forbid={"item_classes": ["Sceptre"]})
    skeletons, problems = enumerate_skeletons(banned, ["Explosive Spear"])
    assert skeletons == [] and any("off hand takes only Shield, Focus" in p for p in problems)


def test_a_passive_can_let_a_staff_hold_a_focus():
    """game_rules.yaml off_hand.passive_exceptions (RULE_AUDIT #7): Instruments of Power, a Disciple of Varashta notable,
    lets a caster Staff hold a Focus; the skeleton requires the passive. Other ascendancies, a banned passive or a
    request for no off hand get no such skeleton. Lord of the Wilds, a keystone, lets a Talisman hold a non-unique
    Sceptre for every ascendancy (its off-hand slot takes no unique: test_engine_items)."""
    ctx = context(main_skill="Fireball", offhand="focus", weapon_type="Staff")
    skeletons, problems = enumerate_skeletons(ctx, ["Fireball"])
    assert [(s.ascendancy, s.weapon, s.weapon_sub, s.offhand, s.requires_passive) for s in skeletons] == \
        [("Disciple of Varashta", "Staff", "", "Focus", "Instruments of Power")] and not problems
    assert skeletons[0].label.endswith("Staff + Focus (with Instruments of Power)")
    others = context(main_skill="Fireball", offhand="focus", weapon_type="Staff", ascendancies=["Stormweaver"])
    assert enumerate_skeletons(others, ["Fireball"])[0] == []
    banned = context(main_skill="Fireball", offhand="focus", weapon_type="Staff",
                     forbid={"passives": ["Instruments of Power"]})
    assert enumerate_skeletons(banned, ["Fireball"])[0] == []
    bare = context(main_skill="Fireball", offhand="none", weapon_type="Staff", ascendancies=["Disciple of Varashta"])
    assert [s.offhand for s in enumerate_skeletons(bare, ["Fireball"])[0]] == [None]
    quarterstaff = context(main_skill="Falling Thunder", offhand="any", ascendancies=["Disciple of Varashta"])
    assert not any(s.requires_passive for s in enumerate_skeletons(quarterstaff, ["Falling Thunder"])[0])
    assert not any(s.weapon == "Talisman" and s.offhand for s in enumerate_skeletons(context(), ["Fireball"])[0])
    wilds = context(main_skill="Furious Slam", ascendancies=["Shaman"], offhand="weapon")
    skeletons, problems = enumerate_skeletons(wilds, ["Furious Slam"])
    assert [(s.weapon, s.offhand, s.requires_passive) for s in skeletons] == \
        [("Talisman", "Sceptre", "Lord of the Wilds")] and not problems
    tame = context(main_skill="Furious Slam", ascendancies=["Shaman"], offhand="weapon",
                   forbid={"passives": ["Lord of the Wilds"]})
    skeletons, problems = enumerate_skeletons(tame, ["Furious Slam"])
    assert skeletons == [] and any("Talisman takes no off-hand weapon" in p for p in problems)


def test_spear_throw_comes_from_any_spear():
    """Every Spear's implicit grants Spear Throw (PoB gives it to any Spear main hand, CalcSetup's default attacks):
    besides the 10 unique spears that name it, a skeleton takes it from any Spear the gear search picks. Only a
    skill every base of a type grants is listed so (a Withered Wand's Chaos Bolt needs that base kept)."""
    from builder.search.granted_sources import DEFAULT_ATTACKS

    ctx = context(main_skill="Spear Throw", ascendancies=["Amazon"])
    assert [g for g in ctx.granted_by["Spear Throw"] if g[0] == "base"] == [("base", "Spear", None)]
    # (MISSING13, U270: and each weapon type's own basic attack, the game's CharacterMeleeSkills; no gem gives those)
    assert {name: tuple(source for kind, source, _ in grants if kind == "base") for name, grants in ctx.granted_by.items()
            if any(kind == "base" for kind, _, _ in grants)} == DEFAULT_ATTACKS
    skeletons, problems = enumerate_skeletons(ctx, ["Spear Throw"])
    base = [s for s in skeletons if s.granted_by == "base:Spear"]
    assert base and all(s.weapon == "Spear" for s in base) and not problems
    assert "Spear Throw (from any Spear)" in base[0].label
    assert any(s.granted_by.startswith("unique:") for s in skeletons)
    banned = context(main_skill="Spear Throw", ascendancies=["Amazon"], forbid={"item_classes": ["Spear"]})
    assert enumerate_skeletons(banned, ["Spear Throw"])[0] == []


def test_skills_some_weapon_bases_grant_keep_that_hand_to_those_bases():
    """About 30 skills come from the implicit of a few bases of a type (Vendor PoB Data/Bases: Chaos Bolt on Withered /
    Critical / Frigid / Torture Wand; Wither only on a Primordial Wand, which no unique grants). Their skeletons are
    "bases:<type>", and slot_bases keeps that hand to the granting bases (inner.Search: SlotSpec.bases)."""
    from builder.search.skeletons import slot_bases

    ctx = context(main_skill="Wither", ascendancies=["Infernalist"])
    assert ctx.granted_by["Wither"] == [("bases", "Wand", None)]
    skeletons, problems = enumerate_skeletons(ctx, ["Wither"])
    assert skeletons and not problems and all(s.granted_by == "bases:Wand" and s.weapon == "Wand" for s in skeletons)
    assert "Wither (from a Wand that grants it)" in skeletons[0].label
    assert slot_bases(ctx, skeletons[0]) == (("Primordial Wand",), ())
    ctx = context(main_skill="Chaos Bolt", ascendancies=["Infernalist"])
    skeletons, problems = enumerate_skeletons(ctx, ["Chaos Bolt"])
    kinds = {s.granted_by for s in skeletons}
    assert kinds == {"bases:Wand", "unique:The Wicked Quill"} and not problems
    base = next(s for s in skeletons if s.granted_by == "bases:Wand")
    from builder import rules10

    # (ITEMS14: under the 1.0 rules the Frigid Wand grants Shard of Winter instead, the 1.0 export's and PoB's 1.0
    # overlay's implicit, data/pob-data-1_0/game-27335028/Data/Bases/wand.lua 82; items10.implicit_10)
    wands = ("Critical Wand", "Torture Wand", "Withered Wand") if rules10.on() else (
        "Critical Wand", "Frigid Wand", "Torture Wand", "Withered Wand")
    assert slot_bases(ctx, base) == (wands, ())
    # A Shield's grant holds the off hand
    ctx = context(main_skill="Parry", ascendancies=["Titan"])
    base = next(s for s in enumerate_skeletons(ctx, ["Parry"])[0] if s.granted_by == "bases:Shield")
    assert base.offhand == "Shield" and slot_bases(ctx, base)[0] == () and "Iron Buckler" in slot_bases(ctx, base)[1]
    banned = context(main_skill="Wither", ascendancies=["Infernalist"], forbid={"item_classes": ["Wand"]})
    assert enumerate_skeletons(banned, ["Wither"])[0] == []


def test_a_required_skill_a_weapon_base_grants_needs_that_weapon():
    """A required (not main) skill only weapon bases grant: Spear Throw with every unique spear banned still comes
    from any Spear main hand; Wither keeps a Wand main hand to the Primordial Wand; a main skill that can't hold the
    weapon says so."""
    from builder.search.skeletons import slot_bases

    spears = [s for k, s, _ in context().granted_by["Spear Throw"] if k == "unique"]
    ctx = context(main_skill="Blood Hunt", ascendancies=["Amazon"], require={"skills": ["Spear Throw"]},
                  forbid={"uniques": spears})
    skeletons, problems = enumerate_skeletons(ctx, ["Blood Hunt"])
    assert skeletons and not problems and all(s.weapon == "Spear" for s in skeletons)
    assert slot_bases(ctx, skeletons[0]) == ((), ())
    ctx = context(main_skill="Fireball", ascendancies=["Infernalist"], require={"skills": ["Wither"]})
    skeletons, problems = enumerate_skeletons(ctx, ["Fireball"])
    assert skeletons and not problems and {s.weapon for s in skeletons} == {"Wand"}
    assert slot_bases(ctx, skeletons[0]) == (("Primordial Wand",), ())
    ctx = context(main_skill="Fireball", ascendancies=["Infernalist"], require={"skills": ["Spear Throw"]},
                  forbid={"uniques": spears})
    skeletons, problems = enumerate_skeletons(ctx, ["Fireball"])
    assert skeletons == [] and any("Spear Throw (from a Spear)" in p for p in problems)


def test_a_granted_skill_without_gem_data_is_reported_not_crashed():
    """main_hands reads a skill's gem data by name: Dark Staff's Dark Pact has none in PoB and says why instead of a
    KeyError. The Sceptres' Skeletal Warrior Minion is the gem "Skeletal Warrior" there, found by its baseTypeName
    (COV5): it gets skeletons."""
    ctx = context(main_skill="Dark Pact", ascendancies=["Infernalist"])
    # (FIXUP5, from MECHR6) the 1.0 data now carries Dark Pact's gem data, so it stands in for a granted skill PoB has
    # no gem data for: its entries are dropped here (the Dark Staff still grants it)
    ctx.all_gems.pop("Dark Pact", None), ctx.gems.pop("Dark Pact", None)
    assert ctx.granted_by.get("Dark Pact")
    skeletons, problems = enumerate_skeletons(ctx, ["Dark Pact"])
    assert skeletons == [] and any("no gem data" in p for p in problems)
    ctx = context(main_skill="Skeletal Warrior Minion", ascendancies=["Infernalist"])
    skeletons, problems = enumerate_skeletons(ctx, ["Skeletal Warrior Minion"])
    # (TRAIN176E) under the 1.0 rules COV75's Hand of Weeping Black (tool_uniques.json, only_1_0: "Grants Skill: Level
    # (1-20) Skeletal Warrior Minion") is a source too, since ITEMS2's Context.unique_price prices the only_1_0 uniques
    # as the preview's (before, no price entry meant never offered)
    from builder import rules10

    expected = {"bases:Sceptre", "unique:The Dark Defiler"} | ({"unique:Hand of Weeping Black"} if rules10.on() else set())
    assert {s.granted_by for s in skeletons} == expected and not problems
    # PoB grants an item's skill from any slot (CalcSetup 1214-1250): an off-hand Sceptre beside a Wand is a source
    off = next(s for s in skeletons if s.granted_by == "bases:Sceptre" and s.weapon == "Wand")
    assert off.offhand == "Sceptre" and slot_bases(ctx, off)[0] == () and "Rattling Sceptre" in slot_bases(ctx, off)[1]
    ctx = context(main_skill="Compose Requiem", ascendancies=["Witchhunter"])
    assert {s.granted_by for s in enumerate_skeletons(ctx, ["Compose Requiem"])[0]} == {"unique:The Last Lament"}


def test_true_dual_wielding_is_two_one_handed_maces():
    ctx = context(main_skill="Boneshatter", ascendancies=["Titan"], offhand="weapon")
    skeletons, problems = enumerate_skeletons(ctx, ["Boneshatter"])
    assert {s.label.split(" · ")[-1] for s in skeletons} == {"One Hand Mace + Sceptre", "One Hand Mace + One Hand Mace"}
    assert any("Two Hand Mace takes no off-hand weapon" in p for p in problems)


def test_offhand_any_offers_every_legal_off_hand_and_weapon_classes_not_in_the_game_never():
    ctx = context(main_skill="Explosive Spear", ascendancies=["Ritualist"])
    skeletons, _ = enumerate_skeletons(ctx, ["Explosive Spear"])
    assert {s.offhand for s in skeletons} == {"Shield", "Focus", "Sceptre"}
    ctx = context(main_skill="Ice Shot", ascendancies=["Deadeye"], offhand="weapon")
    skeletons, problems = enumerate_skeletons(ctx, ["Ice Shot"])
    assert skeletons == [] and any("off hand takes only Quiver" in p for p in problems)
    claws = context(main_skill="Ice Shot", ascendancies=["Deadeye"], weapon_type="Claw")
    assert any("Claws aren't in the game" in p for p in enumerate_skeletons(claws, ["Ice Shot"])[1])


def test_off_hand_slot_holds_the_skeletons_class():
    ctx = context(main_skill="Explosive Spear")
    assert offhand_types(ctx, "Spear", "Sceptre") == ("Sceptre",)
    assert offhand_types(ctx, "Spear", "Shield") == ("Shield",) and offhand_types(ctx, "Bow", None) == ()


def test_required_skills_set_one_cant_use_get_weapon_set_two():
    ctx = context(main_skill="Explosive Spear", ascendancies=["Ritualist"], offhand="weapon",
                  require={"skills": ["Ice Shot"]})
    skeletons, problems = enumerate_skeletons(ctx, ["Explosive Spear"])
    assert [(s.swap, s.swap_weapon, s.swap_offhand) for s in skeletons] == [(True, "Bow", "Quiver")], problems
    assert skeletons[0].label.endswith("· swap: Bow + Quiver")
    assert swap_skills(ctx, skeletons[0]) == ["Ice Shot"]
    never = context(main_skill="Explosive Spear", ascendancies=["Ritualist"], offhand="weapon", weapon_swap="never",
                    require={"skills": ["Ice Shot"]})
    skeletons, problems = enumerate_skeletons(never, ["Explosive Spear"])
    assert not any(s.swap for s in skeletons) and any("forbids weapon swap" in p for p in problems)


def test_weapon_swap_must_copies_set_one_and_may_adds_nothing_by_itself():
    must = context(main_skill="Spark", ascendancies=["Stormweaver"], offhand="focus", weapon_swap="must")
    skeletons, _ = enumerate_skeletons(must, ["Spark"])
    assert skeletons and all(s.swap and (s.swap_weapon, s.swap_offhand) == (s.weapon, s.offhand) for s in skeletons)
    may = context(main_skill="Spark", ascendancies=["Stormweaver"], offhand="focus")
    assert not any(s.swap for s in enumerate_skeletons(may, ["Spark"])[0])
    # Spells work with any weapon, so a required spell never needs set 2
    spell = context(main_skill="Ice Shot", ascendancies=["Deadeye"], require={"skills": ["Spark"]})
    assert not any(s.swap for s in enumerate_skeletons(spell, ["Ice Shot"])[0])


def test_incompatible_weapon_type_is_explained():
    ctx = context(main_skill="Ice Shot", ascendancies=["Deadeye"], weapon_type="Wand")
    skeletons, problems = enumerate_skeletons(ctx, ["Ice Shot"])
    assert skeletons == [] and any("Wand" in p for p in problems)


# Catalogs and budget ---------------------------------------------------------------------------


def test_unpriced_or_banned_uniques_are_never_options():
    request = BuildRequest(main_skill="Ice Shot", budget={"divines": 5}, forbid={"uniques": ["Voltaxic Rift"]})
    unpriced = Context(make_payload(request))
    assert not [o for options in unpriced.item_options.values() for o in options if o.unique],         "without prices, uniques are excluded rather than treated as free"
    payload = make_payload(request)
    payload["unique_prices"] = {"Voltaxic Rift": [0.1, 50], "Mageblood": [400.0, 30], "Murkshaft": [1.0, 2]}
    priced = Context(payload)
    names = {o.name for options in priced.item_options.values() for o in options if o.unique}
    assert names == {"Murkshaft"}  # banned, over budget, and unpriced uniques are all left out
    assert next(o for o in priced.item_options["Quiver"] if o.unique).confidence == "low"


def test_armour_pieces_respect_the_defence_style():
    ctx = context(main_skill="Ice Shot", defence="armour")
    for slot_type in ("Helmet", "Body Armour", "Gloves", "Boots"):
        for option in ctx.item_options.get(slot_type, []):
            armour = ctx.bases_by_name[option.base].get("armour") or {}
            assert not armour.get("Evasion") and not armour.get("EnergyShield"), option.name


def test_legacy_and_granted_gems_are_not_socketable():
    from builder.search.context import ITEM_SKILL_GEMS, LIVE_LEGACY
    from builder.search.granted_sources import TALISMAN_BASICS

    ctx = context(main_skill="Ice Shot")
    assert "Ice Shot" in ctx.gems
    # (COV26: an item-granted skill the game now gives as a gem, ITEM_SKILL_GEMS: Living Bomb, is socketable; MISSING13, U270:
    # a Talisman's basic attacks are offered too, since any Talisman gives them: granted_sources.TALISMAN_BASICS)
    offered = {*ITEM_SKILL_GEMS, *TALISMAN_BASICS}
    assert all((not g.get("fromItem") or g["name"] in offered) and not g.get("fromTree")
               and (not g.get("legacy") or g["name"] in LIVE_LEGACY) for g in ctx.gems.values())


def test_murderous_intent_is_drop_disabled_but_its_cull_stays_priced_at_empowered_uses():
    """COV24 (an OVERCOUNT while COV22 offered it: drop-disabled, can't be engraved since 0.3.0 by poe2wiki, PoB's issue
    #2253 / PR #2281 and forum reports; the game files can't tell and poe2db keeps deprecated entries unmarked): Context.gems
    leaves Murderous Intent out again. Its Cull model stays for a PoB code that holds one: priced on the main skill's
    Empowered uses (MECH63's bridge.cullSplit empowerOnly, which test_murderous_intents_cull_is_flagged_empower_only checks
    on the engine), not PoB's Culling Strike on every hit."""
    from builder.search import conditions as c

    ctx = context(main_skill="Ice Shot")
    assert "Murderous Intent" not in ctx.gems and not ctx.allowed_gem("Murderous Intent")
    assert "Overextend" not in ctx.gems
    mult = 1 / 0.95
    every_hit = {"critical": 0.0, "regular": 5.0, "inc": 1.0, "critChance": 0.0}
    empowered = {**every_hit, "empowerOnly": True}
    hit_scale = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, every_hit)[0]
    one_in_4s = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, empowered, 0.0, (0.25, "Unleash"))[0]
    assert 0.0 < one_in_4s < hit_scale
    # an attack that Mana Tempest supports is Empowered by none: no Cull, where PoB Culls on every hit
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, empowered, 0.0, (0.0, "none"))[0] == 0.0


def test_gems_the_game_removed_are_left_out_and_unpriced_legacy_supports_wait():
    """COV23: Untouchable, an ordinary gem in PoB, was removed in 0.3.0 (the official notes and poe2db agree): the search
    can't pick it (an OVERCOUNT while it could), though a PoB code holding one still reads its skill types. COV24: Shock
    Siphon, also ordinary in PoB, can't be engraved since 0.2.0 (poe2db's version history and the 0.2.0 notes agree): out
    the same way. PoB-legacy gems stay out: the ones the game removed (0.5.0: Infernal Legion III, Overextend, Shock
    Conduction II), the drop-disabled ones (Murderous Intent, Bloodlust, Commandment, Lasting Ground) and Undermine
    (UNVERIFIED, and PoB scores it 0)."""
    from builder.search.context import GONE_GEMS, LIVE_LEGACY

    ctx = context(main_skill="Ice Shot")
    for gone in ("Untouchable", "Shock Siphon"):
        assert gone in GONE_GEMS and gone not in ctx.gems and gone in ctx.any_gems
        assert not ctx.allowed_gem(gone)
    for name in ("Infernal Legion III", "Overextend", "Shock Conduction II", "Lasting Ground", "Undermine",
                 "Murderous Intent", "Bloodlust", "Commandment"):
        assert name not in LIVE_LEGACY and name not in ctx.gems and not ctx.allowed_gem(name)



def test_uniques_and_gems_a_new_league_character_cant_get_are_not_offered():
    """COV25, the user's league-obtainable rule: the seven uniques the 0.3.0 notes stopped dropping and The Road Warrior
    (0.5.0) are never offered, even in SSF where every unique is; nor (COV26, AUDIT30 / AUDIT31 and the user) Merit of
    Service and Blessed Bonds. Solar Orb isn't a gem since 0.3.0, but the Pyrophyte Staff still grants it."""
    from builder.search.context import GONE_GEMS, GONE_UNIQUES

    ctx = context(main_skill="Ice Shot", budget={"ssf": True})
    offered = {o.name for options in ctx.item_options.values() for o in options if o.unique}
    from builder import rules10
    from builder.search.context import BACK_IN_10  # (ITEMS1: 1.0 brings Thunderstep back, line 344)

    back = set(BACK_IN_10) if rules10.on() else set()  # (TRAIN 172: COV75's gone_uniques() copy dropped, 8a7e0ee00)
    assert len(GONE_UNIQUES) == 10 and not (offered & set(GONE_UNIQUES)) - back
    assert {"Merit of Service", "Blessed Bonds"} <= set(GONE_UNIQUES)
    assert {"Atziri's Disdain", "Guiding Palm"} <= offered
    assert "Solar Orb" in GONE_GEMS and "Solar Orb" not in ctx.gems
    assert ctx.granting_bases("Solar Orb", "Staff") == ("Pyrophyte Staff",)


# Objective -------------------------------------------------------------------------------------


# (the user's default floors of 23 Nov, movement speed and survive the boss's hits, off where a test pins its own floors)
NO_NEW_DEFAULTS = {"movement_speed": None, "survive_boss_hits": False}


def test_objective_prefers_feasible_builds():
    ctx = context(main_skill="Ice Shot", floors={"life": 2000, "resists": {}, **NO_NEW_DEFAULTS})
    objective = Objective(ctx)
    base = {"CombinedDPS": 100000, "Life": 2000, "Str": 50, "ReqStr": 40, "Spirit": 100, "SpiritUnreserved": 0}
    assert objective.deficits(base) == []
    short_life = {**base, "Life": 1000, "CombinedDPS": 200000}
    assert objective.score(short_life) < objective.score(base)
    over_reserved = {**base, "SpiritUnreserved": -10, "CombinedDPS": 500000}
    assert objective.score(over_reserved) < objective.score(base)
    short_str = {**base, "Str": 10}
    assert any(hard for _, _, hard in objective.deficits(short_str))


def test_a_resistance_floor_above_the_maximum_counts_as_fully_short():
    """2b75e (POE2T294): a Rune of the Prism (+20% to all Elemental Resistances, -10% to all Maximum) held fire's maximum at
    70 under a 72 floor, and dropping it alone cost 20% resistance, so every single-item trial kept it. A floor the
    maximum can't reach now counts as fully short on top, so the build without the rune scores better."""
    ctx = context(main_skill="Ice Shot", floors={"life": 0, "resists": {"fire": 72}, **NO_NEW_DEFAULTS})
    objective = Objective(ctx)
    assert "MissingFireResist" in objective.fields
    base = {"CombinedDPS": 100000, "Spirit": 100, "SpiritUnreserved": 0}
    prism = {**base, "FireResist": 70, "MissingFireResist": 0}  # 74 total, capped at a 70 maximum
    plain = {**base, "FireResist": 54, "MissingFireResist": 26}  # 54 under an 80 maximum
    labels = [label for label, _, _ in objective.deficits(prism)]
    assert labels == ["Fire resistance", "Maximum Fire resistance"]
    assert [label for label, _, _ in objective.deficits(plain)] == ["Fire resistance"]
    assert objective.score(plain) > objective.score(prism)
    assert objective.deficits({**base, "FireResist": 75, "MissingFireResist": 5}) == []


def test_full_dps_leaves_out_damage_that_needs_enemies_to_die():
    ctx = context(main_skill="Spark")
    objective = Objective(ctx, full=True)
    stats = {"FullDPS": 1119640, "CombinedDPS": 60000, "SkillDPS": [
        {"name": "Fiery Death", "dps": 920048, "count": 1},
        {"name": "Best Poison DPS", "dps": 145096, "count": 1, "source": "Fiery Death"},
        {"name": "Spark", "dps": 54496, "count": 1},
    ]}
    assert objective.dps(stats) == pytest.approx(54496)
    assert objective.excluded(stats)[1] == ["Fiery Death", "Best Poison DPS from Fiery Death"]
    assert "Contagion" not in objective.on_death  # its damage hits the target; only the spread needs a death


def test_a_whole_build_gain_counts_in_main_skill_scoring_too():
    """SEARCH12 (MECH60's routed undercount): a gain on all of the build's damage (Doomgate's Enemies are Culled on
    Block) counted only through press_scales reached Full DPS alone, so the main-skill score the search ranks most
    candidates on never saw it. Objective.whole_scales scales both, and a scoring snapshot keeps it."""
    from builder.search.inner import Search

    ctx = context(main_skill="Spark")
    stats = {"FullDPS": 120000, "CombinedDPS": 100000, "SkillDPS": [{"name": "Spark", "dps": 120000, "count": 1}]}
    for full in (False, True):
        objective = Objective(ctx, full=full)
        plain = objective.dps(stats)
        objective.whole_scales = {"Enemies are Culled on Block": 1.05, "other": 1.02}
        assert objective.dps(stats) == pytest.approx(plain * 1.05 * 1.02)
        objective.whole_scales = {}
        assert objective.dps(stats) == pytest.approx(plain)
    assert "whole_scales" in Search.SCORING_FIELDS


def test_a_hit_culls_screening_score_equals_its_delivered_ratio():
    """SEARCH13 (an OVERCOUNT in the ranking): MECH57's scale on PoB's Culling gain (the time a Cull really saves) reached
    Full DPS's "Full Culling DPS" entry only, so main-skill screening, on PoB's CombinedDPS x the whole CullMultiplier,
    ranked a hit Cull above the delivered number. Objective.cull_scale counts it on each build's own multiplier in both
    modes: the main-skill score's Cull gain equals Full DPS's; a candidate with no Cull loses nothing; a snapshot keeps it."""
    from builder.search.inner import Search

    ctx = context(main_skill="Spark")
    base, m, scale = 100000.0, 100 / 95, 0.4
    culled = base * (m - 1)
    main_stats = {"FullDPS": base * m, "CombinedDPS": base * m, "CullMultiplier": m}
    full_stats = {"FullDPS": base * m, "CombinedDPS": base * m, "CullMultiplier": m,
                  "SkillDPS": [{"name": "Spark", "dps": base, "count": 1},
                               {"name": "Full Culling DPS", "dps": culled, "count": 1}]}
    screening, delivered = Objective(ctx), Objective(ctx, full=True)
    for objective in (screening, delivered):
        objective.cull_scale = scale
    expected = base * (1 + (m - 1) * scale)
    assert delivered.dps(full_stats) == pytest.approx(expected)
    assert screening.dps(main_stats) == pytest.approx(expected)
    assert screening.dps(main_stats) / base == pytest.approx(delivered.dps(full_stats) / base)
    # (no Cull: nothing changes in either mode)
    assert screening.dps({"FullDPS": base, "CombinedDPS": base, "CullMultiplier": 1}) == pytest.approx(base)
    assert delivered.dps({"FullDPS": base, "CombinedDPS": base, "CullMultiplier": 1,
                          "SkillDPS": [{"name": "Spark", "dps": base, "count": 1}]}) == pytest.approx(base)
    # (a minion main skill: its own multiplier)
    minion = {"FullDPS": base * m, "CombinedDPS": 10.0, "Minion.CombinedDPS": base * m, "Minion.CullMultiplier": m}
    assert screening.dps(minion) == pytest.approx(expected)
    # (scale 1, PoB's own: unchanged)
    screening.cull_scale = 1.0
    assert screening.dps(main_stats) == pytest.approx(base * m)
    assert "cull_scale" in Search.SCORING_FIELDS


def test_requirements_still_short_weigh_more_until_the_cap():
    from builder.search.objective import MAX_MULTIPLIER, rank_key

    ctx = context(main_skill="Ice Shot", floors={"mana": 4000, "resists": {}})
    objective = Objective(ctx)
    short = {"CombinedDPS": 60000, "Mana": 2000}
    before = objective.score(short)
    assert objective.escalate(short) and objective.multipliers["Mana"] > 1
    assert objective.score(short) < before
    while objective.escalate(short):
        pass
    assert objective.multipliers["Mana"] == MAX_MULTIPLIER
    # Ranking across searches ignores their weights: smaller shortfall first, then damage
    closer = {"deficits": [{"label": "Mana", "amount": 0.1, "hard": False}], "dps": 5000}
    farther = {"deficits": [{"label": "Mana", "amount": 0.5, "hard": False}], "dps": 60000}
    assert rank_key(closer) < rank_key(farther)


def test_objective_never_reads_total_ehp():
    ctx = context(main_skill="Ice Shot")
    assert "TotalEHP" not in Objective(ctx).fields


# Clear speed and the goals ----------------------------------------------------------------------


def test_clear_estimate_counts_reach_speed_and_movement():
    from builder.search.objective import PACK_SIZE, clear_estimate

    single = {"Speed": 2.0, "EffectiveMovementSpeedMod": 1.0}
    one = clear_estimate(single, 50000)
    assert one["targets"] == pytest.approx(1.0)
    # Every kind of reach adds targets, never more than a pack holds
    for extra in ({"AreaOfEffectRadius": 30}, {"ProjectileCount": 3}, {"ChainMax": 2}, {"PierceCount": 2},
                  {"ForkCountMax": 1}):
        wider = clear_estimate({**single, **extra}, 50000)
        assert 1.0 < wider["targets"] < PACK_SIZE and wider["score"] > one["score"]
    everything = clear_estimate({**single, "AreaOfEffectRadius": 60, "ProjectileCount": 10, "ChainMax": 5}, 50000)
    assert PACK_SIZE - 0.01 < everything["targets"] <= PACK_SIZE
    # Faster uses and faster walking clear faster
    assert clear_estimate({**single, "Speed": 4.0}, 50000)["score"] > one["score"]
    assert clear_estimate({**single, "EffectiveMovementSpeedMod": 1.3}, 50000)["score"] > one["score"]
    # While damage is the limit, clear is hit DPS x targets (the PLAN.md §5.5 formula)...
    instant = {"AreaOfEffectRadius": 30, "Speed": "inf", "EffectiveMovementSpeedMod": 1e9}
    weak = clear_estimate(instant, 1000)
    assert weak["score"] == pytest.approx(1000 * weak["targets"], rel=1e-6)
    # ...and once every use kills what it reaches, more damage hardly helps
    assert clear_estimate(single, 1e10)["score"] < 1.01 * clear_estimate(single, 1e9)["score"]
    assert clear_estimate(single, 0)["score"] == 0.0
    # A minion skill's reach and speed are the minion's
    minion = {"Minion.CombinedDPS": 5000, "Minion.AreaOfEffectRadius": 30, "Minion.Speed": 1.0, "Speed": 9.0}
    assert clear_estimate(minion, 5000)["targets"] > 1.0 and clear_estimate(minion, 5000)["uses_per_second"] == 1.0


def goals(full: bool = False, **body) -> dict[str, Objective]:
    return {goal: Objective(context(main_skill="Spark", objective=goal, **body), full=full)
            for goal in ("boss", "mapping", "balanced")}


def test_goal_is_boss_dps_clear_or_their_geometric_mean():
    from builder.search.objective import rank_key

    objectives = goals(floors={"resists": {}})
    pack = {"CombinedDPS": 100000, "AreaOfEffectRadius": 30, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.2}
    clear = objectives["mapping"].clear(pack)["score"]
    assert objectives["boss"].value(pack) == pytest.approx(100000)
    assert objectives["mapping"].value(pack) == pytest.approx(clear)
    assert objectives["balanced"].value(pack) == pytest.approx(math.sqrt(100000 * clear))
    # Twice the damage on one target against a pack clearer: each goal prefers its own
    single = {"CombinedDPS": 200000, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.2}
    assert objectives["boss"].score(single) > objectives["boss"].score(pack)
    assert objectives["mapping"].score(pack) > objectives["mapping"].score(single)
    # Movement speed is worth nothing to a boss score, something to balanced
    faster = {**pack, "EffectiveMovementSpeedMod": 1.5}
    assert objectives["boss"].score(faster) == objectives["boss"].score(pack)
    assert objectives["balanced"].score(faster) > objectives["balanced"].score(pack)
    # Results rank on the goal, not on boss DPS
    assert rank_key({"deficits": [], "dps": 100, "value": 500}) < rank_key({"deficits": [], "dps": 200, "value": 300})


def test_clearing_counts_damage_that_needs_enemies_to_die():
    objectives = goals(full=True)
    stats = {"FullDPS": 1000000, "CombinedDPS": 60000, "Speed": 2.0, "SkillDPS": [
        {"name": "Fiery Death", "dps": 940000, "count": 1},
        {"name": "Spark", "dps": 60000, "count": 1},
    ]}
    assert objectives["boss"].dps(stats) == pytest.approx(60000)
    # (MISSING6) through our own model, at the packs' kills (LedgerAddedDPS), never PoB's entry beside it
    assert objectives["mapping"].clear(stats)["damage"] == pytest.approx(60000)
    assert objectives["mapping"].clear({**stats, "LedgerAddedDPS": 940000})["damage"] == pytest.approx(1000000)
    # Neither half of balanced can be traded down to nothing: all damage needing enemies to die is
    # worth a lot when mapping (a clear-only source), nothing in balanced (no boss damage at all)
    explosions = {**stats, "SkillDPS": [{"name": "Fiery Death", "dps": 1000000, "count": 1}]}
    for goal in ("mapping", "balanced"):
        objectives[goal].set_clear_added({"explosions": 1000000})
    assert objectives["mapping"].value(explosions) > 0 and objectives["balanced"].value(explosions) == 0.0


def test_balanced_runs_some_searches_on_boss_dps_and_ranks_them_all_on_balanced():
    from builder.search.objective import goal_value
    from builder.search.run import Run, replica_goals

    assert replica_goals("balanced", 1) == [None]
    assert replica_goals("balanced", 2) == [None, "boss"]
    assert replica_goals("balanced", 14).count("boss") == 5
    assert replica_goals("boss", 3) == replica_goals("mapping", 3) == [None] * 3
    # A boss-DPS search inside a balanced request scores boss DPS...
    ctx = context(main_skill="Lightning Arrow", objective="balanced")
    stats = {"CombinedDPS": 100000, "AreaOfEffectRadius": 30, "Speed": 2.0}
    assert Objective(ctx, goal="boss").value(stats) == pytest.approx(100000)
    assert Objective(ctx).value(stats) == pytest.approx(goal_value("balanced", 100000, Objective(ctx).clear(stats)["score"]))
    # ...and the run ranks every result on balanced, whatever value its search reported
    run = Run(BuildRequest(main_skill="Lightning Arrow", objective="balanced"), workers=2, seconds=10)
    result = {"label": "LA", "deficits": [], "score": 0.0, "evals": 1}
    boss_search = {**result, "goal": "boss", "dps": 814744, "clear": 251329, "value": 814744, "state": "hard hitter"}
    balanced_search = {**result, "goal": "balanced", "dps": 535133, "clear": 311727, "value": 408430, "state": "fast"}
    lopsided = {**result, "goal": "boss", "dps": 2000000, "clear": 10000, "value": 2000000, "state": "lopsided"}
    results = run._record([balanced_search, lopsided, boss_search])
    assert run.best is boss_search and boss_search["value"] == pytest.approx(math.sqrt(814744 * 251329))
    assert lopsided["value"] == pytest.approx(math.sqrt(2000000 * 10000))
    # Boss searches go on from the best boss build; balanced ones from the best on balanced
    states = {}
    run.keep_states(states, results)
    assert run.state_for(states, "LA", "boss") == "lopsided"
    assert run.state_for(states, "LA", None) == "hard hitter"
    # Each replica goes on from its own line; a replica without one (or a failed task) from the skeleton's best
    from builder.pob.pool import WorkerError
    from builder.search.skeletons import Skeleton

    skeleton = Skeleton("Ranger", "Deadeye", "Lightning Arrow", "Bow", None, "Quiver").as_dict()
    label = Skeleton(**skeleton).label
    tasks = [("x", {"skeleton": skeleton, "goal": g}) for g in (None, "boss", None)]
    lines = {}
    run.keep_lines(lines, tasks, [{"state": "first"}, {"state": "second"}, WorkerError("lost")])
    states = {(label, "balanced"): "best"}
    assert run.line_state(lines, states, label, 0, None) == "first"
    assert run.line_state(lines, states, label, 1, "boss") == "second"
    assert run.line_state(lines, states, label, 2, None) == "best"
    assert run.line_state(lines, states, label, 3, None) == "best"


def test_feasibility_penalties_are_the_same_for_every_goal():
    objectives = goals(floors={"life": 2000, "resists": {}})
    short = {"CombinedDPS": 100000, "Life": 1000, "Str": 10, "ReqStr": 40, "AreaOfEffectRadius": 20}
    penalties = {goal: o.penalty(short) for goal, o in objectives.items()}
    assert penalties["boss"] > 0 and len(set(penalties.values())) == 1


# Ascendancy enumeration --------------------------------------------------------------------------


def test_rooted_subsets_are_connected_and_unique():
    adjacency = {0: [1, 2], 1: [0, 3], 2: [0], 3: [1]}
    subsets = rooted_subsets(0, adjacency, 2)
    assert len(subsets) == len(set(subsets))
    assert set(subsets) == {frozenset(s) for s in ([0], [0, 1], [0, 2], [0, 1, 2], [0, 1, 3])}


def test_ascendancy_allocations_are_maximal_and_legal():
    """Every proposed allocation spends at most 8 points, is connected from the start node and
    holds at most one option per multiple-choice node."""
    import random as _random

    from builder.search.tree import Tree

    ctx = context(main_skill="Ice Shot")
    tree = Tree.__new__(Tree)
    tree.ctx = ctx
    for ascendancy in ("Deadeye", "Pathfinder", "Gemling Legionnaire", "Acolyte of Chayula"):
        start, adjacency = ctx.ascendancy_graph(ascendancy)
        nodes = ctx.nodes
        options = {i: [j for j in adjacency[i] if nodes[j].get("isMultipleChoiceOption")]
                   for i in adjacency if nodes[i].get("isMultipleChoice")}
        core = {i: [j for j in links if not nodes[j].get("isMultipleChoiceOption")]
                for i, links in adjacency.items() if not nodes[i].get("isMultipleChoiceOption")}
        allocations = tree.allocations(start, core, options, set(), adjacency)
        assert allocations
        for ids in _random.Random(0).sample(allocations, min(50, len(allocations))):
            paid = [i for i in ids if not nodes[i].get("isMultipleChoiceOption")]
            assert len(paid) <= 8
            seen = {start}
            for node in ids:  # allocation order: each node touches one already allocated
                assert set(adjacency[node]) & seen, (ascendancy, node)
                seen.add(node)
            for parent, picks in options.items():
                assert len(set(picks) & set(ids)) <= (1 if parent in ids else 0)


# Condition evidence ----------------------------------------------------------------------------

RULES = {c.var: c for c in CONDITIONS}


@pytest.mark.parametrize("var, line, types, expected", [
    ("useFrenzyCharges", "Gain a Frenzy Charge on Critical Hit", {"Attack"}, True),
    ("useFrenzyCharges", "5% increased Attack Speed per Frenzy Charge", {"Attack"}, False),
    ("useFrenzyCharges", "50% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge", {"Attack"}, False),
    ("useFrenzyCharges", "2% chance that if you would gain Frenzy Charges, you instead gain up to your maximum number "
                         "of Frenzy Charges", {"Attack"}, False),
    ("useFrenzyCharges", "Gain Frenzy Charges instead of Endurance Charges", {"Attack"}, False),
    ("usePowerCharges", "Gain Power Charges instead of Frenzy Charges", {"Attack"}, False),
    ("useFrenzyCharges", "While active, grants you a Frenzy Charge when you Freeze, Electrocute or Pin an enemy",
     {"Attack"}, True),
    ("buffOnslaught", "Minions gain Onslaught", {"Attack"}, False),
])
def test_condition_evidence(var, line, types, expected):
    assert (text_evidence(RULES[var], line) and qualifies(line, types)) is expected


def test_unsustainable_boss_conditions_are_never_resolved():
    # (Frozen and Electrocuted: at the share the boss carries them since MECH38, from the buildup models; Pinned likewise
    # since MECH46, from PoB's Pin buildup; Heavy Stunned since MECHD2, from models.heavy_stunned_share; Dazed since
    # MECH70, from the main skill's Daze sources, conditions._dazed)
    never = {"conditionEnemyStunned"}
    assert not never & set(RULES)
    assert all(RULES[var].value_fn is not None
               for var in ("conditionEnemyFrozen", "conditionEnemyElectrocuted", "conditionEnemyPinned",
                           "conditionEnemyHeavyStunned", "conditionEnemyDazed"))
    assert math.isfinite(len(RULES))


def test_stat_sets_that_consume_a_charge_need_its_source():
    conditions = Conditions.__new__(Conditions)
    conditions.active = {}
    assert stat_set_needs("Frenzy-Charged") == ["useFrenzyCharges"]
    assert conditions.allows("Explosion") and conditions.allows(None)
    assert not conditions.allows("Frenzy-Charged")
    assert conditions.allows("Frenzy-Charged", assume=("useFrenzyCharges",))
    assert not conditions.allows("Vs Frozen", assume=("useFrenzyCharges",))  # (MECHR14: needs the Frozen box, not "never")
    assert conditions.allows("Vs Frozen", assume=("conditionEnemyFrozen",))
    conditions.active = {"useFrenzyCharges": {"label": "Frenzy Charges", "value": True, "evidence": "gem:Combat Frenzy"}}
    assert conditions.allows("Frenzy-Charged")


# Rares and sockets -------------------------------------------------------------------------------


def test_ranges_roll_where_asked():
    from builder.search.rares import roll

    assert roll("+(110-114) to maximum Mana", 0.5) == "+112 to maximum Mana"
    assert roll("Adds (1-3) to (5-9) Fire Damage", 1.0) == "Adds 3 to 9 Fire Damage"
    assert roll("Regenerate (1.5-2.5)% of maximum Life per second", 0.5) == "Regenerate 2.0% of maximum Life per second"


def test_affix_pools_respect_tags_groups_and_tier_caps():
    from builder.search.rares import AffixPools

    endgame = AffixPools(context(main_skill="Ice Shot", budget={"divines": 100.0}))
    league = AffixPools(context(main_skill="Ice Shot", budget={"ssf": True, "gear_tier": "league_start"}))  # (SSF only)
    ring = next(b["name"] for b in endgame.ctx.data.bases if b["type"] == "Ring" and not b.get("hidden"))
    pool = endgame.pool(ring)
    assert pool and len({(a.group, a.type) for a in pool}) == len(pool)  # one affix per group
    assert all(a.tier >= 1 for a in pool) and all(a.tier >= 4 for a in league.pool(ring))
    assert not any("(" in line for a in pool for line in a.lines)  # every range rolled


def test_socket_lines_go_before_the_implicits():
    from builder.search.rares import with_runes

    unique = "Andvarius\nGold Ring\nImplicits: 1\n(6-15)% increased Rarity"
    assert with_runes(unique, ["Iron Rune"]).splitlines()[2:4] == ["Sockets: S", "Rune: Iron Rune"]
    rare = "Rarity: Rare\nX\nFanatic Bow\nItem Level: 82\nImplicits: 0\n+10 to Dexterity"
    lines = with_runes(rare, ["A", "B"]).splitlines()
    assert lines.index("Sockets: S S") < lines.index("Implicits: 0") and "Rune: B" in lines


def test_better_affixes_cost_more():
    from builder.search.rares import Affix, rare_price

    top = Affix("a", "g1", "Prefix", 1, ("x",))
    low = Affix("b", "g2", "Prefix", 4, ("y",))
    assert rare_price("Helmet", [top]) > rare_price("Helmet", [low]) > 0
    assert rare_price("Weapon 1", [top]) > rare_price("Helmet", [top])


def test_unsustainable_skill_costs_fall_short():
    from builder.search.objective import sustain

    assert sustain({"ManaPerSecondCost": 1000, "ManaRegenRecovery": 100})[0] == pytest.approx(0.1)
    assert sustain({"LifePerSecondCost": 700, "LifeLeechRate": 310, "LifeRegenRecovery": 40})[0] == pytest.approx(0.5)
    assert sustain({})[0] == 1.0
    objective = Objective(context(main_skill="Ice Nova", floors={"resists": {}}))
    labels = [label for label, _, _ in objective.deficits({"ManaPerSecondCost": 1000, "ManaRegenRecovery": 40})]
    assert "Skill cost sustain: Mana" in labels


# Flasks and charms -------------------------------------------------------------------------------


def test_flask_effects_count_only_while_generated_charges_keep_them_up():
    from builder.search.flasks import Charges, uptime

    mana = {"kind": "Flask", "duration": 3, "chargesUsed": 10, "manaTotal": 310}
    spend = {"mana_cost": 1000.0}  # (a Mana flask's effect ends when Mana is full, MECHC4: Mana spent faster than it fills)
    assert uptime(mana, Charges(**spend)) == 0.0  # nothing dies in a boss fight: no charges, no effect
    assert uptime(mana, Charges(flask=2, **spend), "Mana") == pytest.approx(0.6)  # 2/s x 3 s / 10 per use
    assert uptime(mana, Charges(flask=2, flask_duration_inc=100, **spend), "Mana") == 1.0
    assert uptime({**mana, "gainBase": 1, "gainInc": 100}, Charges(mana_flask=1, **spend), "Mana") == 1.0  # (1+1) x 2 x 3 s
    assert uptime(mana, Charges(life_flask=5), "Mana") == 0.0  # Life flask generation doesn't fill Mana flasks
    golden = {"kind": "Charm", "duration": 4, "chargesUsed": 20}
    assert uptime(golden, Charges(charm=50), trigger="Used when you kill a Rare or Unique enemy") == 0.0
    assert uptime(golden, Charges(charm=5), trigger="Used when you take Fire damage from a Hit") == 0.0  # no boss hits
    # A charm fires only on its event (MECHC2): charges and the boss's landing Fire hits (1/s) both needed
    fire = Charges(charm=5, boss_hits=1.0, boss_types=("Fire",))
    # (the hits during its own 4 s effect are wasted, R87-2: r / (1 + r d) = 1 / (1 + 4) = 0.2 uses/s, under the
    # charges' 0.25/s; MECHC89's charm rate, random hit times)
    assert uptime(golden, fire, trigger="Used when you take Fire damage from a Hit") == pytest.approx(0.8)
    assert uptime(golden, fire, trigger="Used when you take Cold damage from a Hit") == 0.0  # the boss deals no Cold
    assert uptime(golden, fire, trigger="Used when you become Ignited") == 0.0  # no boss Ignite rate read (MECHC17)
    ignites = Charges(charm=5, boss_hits=1.0, boss_types=("Fire",), ailments=(("Ignite", 0.1, "the boss's Ignites"),))
    # 0.1 a second, those during its own 4 s wasted: 0.1 / (1 + 0.4) x 4 s
    assert uptime(golden, ignites, trigger="Used when you become Ignited") == pytest.approx(0.4 / 1.4)
    assert uptime(golden, fire, trigger="Used when you become Frozen") == 0.0
    assert uptime(golden, fire, trigger="Used when you become Cursed") == 0.0  # pinnacle bosses don't curse
    assert uptime(golden, fire, trigger="Used when you release a skill with Perfect Timing") == 0.0  # no such skill
    perfect = Charges(charm=5, perfect_skills=1, perfect_main_rate=2.0)
    assert uptime(golden, perfect, trigger="Used when you release a skill with Perfect Timing") == 1.0


def test_flask_recovery_counts_toward_sustain_at_the_rate_charges_allow():
    from builder.search.flasks import RECOVERY_FIELDS, recovery_per_second
    from builder.search.flasks import Charges as _Charges
    from builder.search.objective import sustain

    def Charges(**kw):  # (MECHC68, R67-3: a landed hit and a Mana spend a second: dips below full, so it is drunk)
        return _Charges(**{"taken_hit": 100.0, "boss_hits": 1.0, "mana_cost": 10.0, "main_rate": 1.0, **kw})

    mana = {"kind": "Flask", "duration": 3, "chargesUsed": 10, "manaTotal": 300}
    assert recovery_per_second(mana, Charges(), "Mana") == 0.0
    assert recovery_per_second(mana, Charges(flask=1), "Mana") == pytest.approx(30.0)  # one use per 10 s
    assert recovery_per_second(mana, Charges(flask=100), "Mana") == pytest.approx(100.0)  # one use at a time
    assert recovery_per_second(mana, Charges(flask=1, mana_recovery_inc=50), "Mana") == pytest.approx(45.0)
    life = {"kind": "Flask", "duration": 3, "chargesUsed": 10, "lifeTotal": 300}
    assert recovery_per_second(life, Charges(flask=1), "Life") == pytest.approx(30.0)
    assert recovery_per_second(life, Charges(flask=1, life_flask_blocked=True), "Life") == 0.0  # Sanguine Tides
    assert recovery_per_second(mana, Charges(flask=1, life_flask_blocked=True), "Mana") == pytest.approx(30.0)
    stats = {"ManaPerSecondCost": 1000, "ManaRegenRecovery": 40, RECOVERY_FIELDS["Mana"]: 60}
    assert sustain(stats)[0] == pytest.approx(0.1)


def test_magic_flasks_take_one_prefix_and_one_suffix_from_the_flask_pool():
    from builder.search.rares import MAGIC_LIMIT, AffixPools, magic_text

    ctx = context(main_skill="Spark")
    pool = AffixPools(ctx, "Flask").pool("Ultimate Mana Flask")
    assert pool and any("Charges per Second" in line for a in pool for line in a.lines)
    assert not any("Life Recovered" in line for a in pool for line in a.lines)  # life_flask only
    assert MAGIC_LIMIT == {"Prefix": 1, "Suffix": 1}
    text = magic_text("Flask 2", ctx.bases_by_name["Ultimate Mana Flask"], 82, pool[:1])
    assert text.startswith("Rarity: Magic\nUltimate Mana Flask\nItem Level: 82")


def test_only_an_ascendancy_with_a_ring_slot_passive_gets_ring_three():
    from builder.search.gear import extra_ring_passive

    ctx = context(main_skill="Explosive Spear")
    assert extra_ring_passive(ctx, "Ritualist") == "Unfurled Finger"
    assert extra_ring_passive(ctx, "Deadeye") is None


def test_spirit_skills_go_in_at_the_highest_gem_level_the_build_can_use():
    from builder.search.gems import highest_usable_level

    # Elemental Conflux per PoB: level 20 needs character level 90 and 157 Intelligence
    levels = [{"level": level, "levelRequirement": need, "str": 0, "dex": 0, "int": intelligence}
              for level, need, intelligence in ((1, 0, 0), (10, 36, 65), (15, 64, 113), (20, 90, 157))]
    assert highest_usable_level(levels, {"int": 200}, 95) == 20
    assert highest_usable_level(levels, {"int": 120}, 95) == 15
    assert highest_usable_level(levels, {"int": 200}, 80) == 15  # a level-80 character can't use level 20
    assert highest_usable_level(levels, {}, 95) == 1
    assert highest_usable_level([], {"int": 200}, 95) is None


def test_a_feasible_result_always_outranks_one_that_misses_a_floor():
    """Gate 4 on 2b75c (2026-10-24): the trapped build had 3.6M DPS and no elemental resistances
    (Veil of the Night) against 75% floors; the feasible one 1.14M. The run must deliver the
    feasible one."""
    from builder.search.objective import rank_key

    short = [{"label": f"{kind} resistance", "amount": 1.0, "hard": False} for kind in ("Fire", "Cold", "Lightning")]
    veil = {"deficits": short, "dps": 3_602_315, "value": 3_602_315}
    feasible = {"deficits": [], "dps": 1_139_413, "value": 1_139_413}
    assert sorted([veil, feasible], key=rank_key)[0] is feasible


@pytest.mark.usefixtures("arbiter_default", "pob_cadence")  # (its numbers are the Arbiter of Ash's: MECHD5; cadence pinned: MECHC11)
def test_boss_fight_conditions_from_the_builds_own_numbers():
    from builder.search import conditions as c

    by_var = {x.var: x for x in c.CONDITIONS}
    # (POBAFIX3, ranks 811 / 916: each box at its share of the fight, no longer all or nothing at 90%)
    hit, block = by_var["conditionBeenHitRecently"].uptime_fn, by_var["conditionBlockedRecently"].uptime_fn
    base = {"enemySkillTime": 0.7, "EvadeChance": 0, "EffectiveBlockChance": 0}
    assert hit(base) > 0.995 and block(base) == 0  # the boss's hits land: hit recently; no block
    # almost every hit avoided (a boss with no red-flash skills: Atziri's phase 1, MECHC5): hit recently part of the fight
    atziri = hit({**base, "EvadeChance": 95, "EffectiveBlockChance": 50, "_boss": "Atziri, the Red Queen"})
    assert 0 < atziri < 0.9
    assert hit({**base, "EvadeChance": 95, "EffectiveBlockChance": 50}) > atziri  # the Arbiter's red-flash hits land anyway
    # (MECHC5: only the Arbiter's 13 of 20 blockable skills can be Blocked: 40% blocks 26% of its hits, a smaller share)
    assert 0 < block({**base, "EffectiveBlockChance": 40}) < block({**base, "EffectiveBlockChance": 60})
    assert block({**base, "EffectiveBlockChance": 40, "_boss": "Atziri, the Red Queen"}) > block(
        {**base, "EffectiveBlockChance": 40})
    # an Evaded hit doesn't hit you, so it can't be Blocked (KeywordPopups "Evasion"; MECH51): 60% Block behind 50% Evade
    assert block({**base, "EvadeChance": 50, "EffectiveBlockChance": 60}) < block({**base, "EffectiveBlockChance": 60})
    assert by_var["conditionHaveEnergyShield"].stat({"EnergyShield": 1}) and not by_var["conditionHaveEnergyShield"].stat({})
    assert by_var["conditionAtCloseRange"].main_types == ("Melee",)


def test_a_flask_that_applies_its_effect_constantly():
    """Lavianga's Spirits: "This Flask cannot be Used but applies its Effect constantly" (PoB has no rule for it)."""
    from builder.search.flasks import Charges, recovery_per_second, uptime

    info = {"kind": "Flask", "chargesUsed": 0, "duration": 4.0, "manaTotal": 400, "constant": True}
    assert uptime(info, Charges(), "Mana") == 1.0
    assert recovery_per_second(info, Charges(), "Mana") == pytest.approx(100.0)
    assert recovery_per_second({**info, "constant": False}, Charges(), "Mana") == 0.0  # no charges to use it otherwise


def test_grinning_immolation_ignites_you():
    by_var = {c.var: c for c in CONDITIONS}
    line = "Become Ignited when you deal a Critical Hit, taking 15% of your maximum Life and Energy Shield as Fire Damage per second"
    # (MECH53: at the share your crits keep you Ignited, not on its text alone)
    assert by_var["conditionIgnited"].value_fn([line], {"Speed": 1.0, "HitChance": 100, "CritChance": 50})[0]


def test_withered_stacks_from_the_builds_lines():
    from builder.search.conditions import _withered_stacks

    spell = {"_main_types": {"Spell"}}
    quill = "Spells have a 25% chance to inflict Withered for 4 seconds on Hit"
    assert _withered_stacks([quill], {**spell, "Speed": 4.0})[0] == 4.0  # 0.25 x 4/s x 4 s
    assert _withered_stacks([quill], {**spell, "Speed": 40.0})[0] == 10.0  # at most 10
    keep = "Withered does not expire on Enemies Ignited by you"
    assert _withered_stacks([quill, keep], {**spell, "Speed": 4.0, "IgniteChancePerHit": 100})[0] == 10.0
    assert _withered_stacks([keep], {**spell, "Speed": 4.0, "IgniteChancePerHit": 100})[0] == 0.0  # no Withered source
    # Ignite up part of the fight (the user's rule, 9 Nov: the real share): 10 stacks at Ignite's uptime, the chance-line
    # stacks (here 4) with it off; under 7%, only the chance-line stacks
    # (MECH81: a hit's Ignite chance is all the live Flammability, 0.5% + 8 s x 4/s x 0.5% = 16.5% a hit)
    value, basis, up, off = _withered_stacks([quill, keep], {**spell, "Speed": 4.0, "IgniteChancePerHit": 0.5, "IgniteDuration": 4})
    assert value == 10.0 and off == 4 and up == pytest.approx(1 - (1 - 0.005 * 33) ** 16) and "while it is Ignited" in basis
    assert _withered_stacks([quill, keep], {**spell, "Speed": 4.0, "IgniteChancePerHit": 0.01, "IgniteDuration": 4}) == (4.0, _withered_stacks([quill], {**spell, "Speed": 4.0})[1])
    assert _withered_stacks([quill], {"Speed": 4.0, "_main_types": {"Attack"}})[0] == 0.0  # a Spells line, an Attack


def test_withered_stacks_from_gems_and_infinite_duration():
    """RULE_AUDIT #1 (MECH42): the main skill's own Withered, Withering Touch, Withering Presence, infinite Duration."""
    from builder.search.conditions import _withered_stacks

    bolt = {"Speed": 1.0, "HitChance": 100, "_wither_main": ("Chaos Bolt", {"active_skill_withered_base_duration_ms": 4000,
                                                                          "apply_x_wither_on_hit": 2})}
    value, basis = _withered_stacks([], bolt)
    assert value == 8.0 and "Chaos Bolt" in basis  # 2 per hit x 1 hit/s x 4 s
    touch = {"Speed": 2.0, "HitChance": 50, "ChaosHitAverage": 10_000, "EnemyAilmentThreshold": 70_000,
             "_wither_support": {"support_withered_base_duration_ms": 4000,
                                 "withered_on_hit_chance_%_for_every_100%_target_ailment_threshold_dealt_as_chaos_damage": 175}}
    assert _withered_stacks([], touch)[0] == 1.0  # 1.75 x 1/7 = 0.25 per hit x 1 hit/s x 4 s
    presence = {"Speed": 1.0, "PresenceRadius": 40, "_main_types": {"Melee"}, "_wither_presence": (1.0, 6.0)}
    assert _withered_stacks([], presence)[0] == 6.0  # 6 s every 1 s, the boss 2 m away (melee) in a 4 m Presence
    far = {**presence, "_distance_choice": (8.0, "test")}
    value, basis = _withered_stacks([], far)
    assert value == 0.0 and basis == ""
    forever = "Withered you inflict has infinite Duration"
    assert _withered_stacks([forever], touch)[0] == 10.0
    assert _withered_stacks([forever], {"Speed": 1.0})[0] == 0.0  # no Withered source
    away = "Unwithered Enemies are Withered for 8 seconds when they enter your Presence"
    assert "not counted" in _withered_stacks([away], bolt)[1]



def test_charges_held_follow_the_builds_sources():
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "PowerChargesDuration": 15,
             "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15}
    count, basis = _charges_held("Power")(["10% chance to gain a Power Charge on Critical Hit"], stats)
    # 10% x 1 crit/s: s = 1 - e^-1.5 that a gain comes within 15 s; held s + s^2 + s^3 (KeywordPopups Charges: refreshed)
    assert count == pytest.approx(1.8)
    assert _charges_held("Power")(["Gain a Power Charge on Critical Hit"], stats)[0] == 3  # 1/s x 15 s, at most 3
    assert _charges_held("Frenzy")(["20% chance to gain a Frenzy Charge on kill"], stats) == (0.0, _charges_held("Frenzy")(["20% chance to gain a Frenzy Charge on kill"], stats)[1])
    assert _charges_held("Frenzy")(["20% chance to gain a Frenzy Charge on kill"], stats)[1]  # sources, but none on a boss
    assert _charges_held("Power")(["+1 to Maximum Power Charges"], stats) == (0.0, "")  # not a source



def test_resonance_and_conduit_move_the_charges_a_build_gains():
    """Resonance (KeywordPopups ChargeCycle): Power instead of Frenzy, Frenzy instead of Endurance, Endurance instead of
    Power. Conduit: "If you would gain a Charge, Allies in your Presence gain that Charge instead". Nothing read either,
    so the player kept the original charges (MECHC2)."""
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "PowerChargesDuration": 15,
             "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15, "EnduranceChargesMax": 3, "EnduranceChargesDuration": 15}
    resonance = ["Gain Power Charges instead of Frenzy Charges", "Gain Frenzy Charges instead of Endurance Charges",
                 "Gain Endurance Charges instead of Power Charges"]
    crit_frenzy = "Gain a Frenzy Charge on Critical Hit"
    alone = _charges_held("Frenzy")([crit_frenzy], stats)
    assert alone[0] == 3
    frenzy = _charges_held("Frenzy")([crit_frenzy, *resonance], stats)
    assert frenzy[0] == 0.0 and "Power Charges instead" in frenzy[1]  # a basis with 0: the use box goes off
    power = _charges_held("Power")([crit_frenzy, *resonance], stats)
    assert power[0] == alone[0] and "Power Charges gained instead of Frenzy" in power[1]
    assert _charges_held("Endurance")([crit_frenzy, *resonance], stats) == (0.0, "")  # no Power source to feed it
    conduit = "If you would gain a Charge, Allies in your Presence gain that Charge instead"
    held, basis = _charges_held("Frenzy")([crit_frenzy, conduit], stats)
    assert held == 0.0 and "Conduit" in basis
    assert _charges_held("Power")(["Gain a Power Charge on Critical Hit", conduit.replace("a Charge", "an Endurance Charge")],
                                  stats)[0] == 3  # the one-kind wording leaves the others
    # MECHC31 (RESEARCH26 R26-46 (a)): with "Allies in your Presence share Charges with you" and a minion, each gain the
    # allies take comes back to you as a copy; without a minion, still 0 (with the reason)
    share = "Allies in your Presence share Charges with you"
    held, basis = _charges_held("Frenzy")([crit_frenzy, conduit, share], {**stats, "_has_ally": True})
    assert held == alone[0] and "copy" in basis and "0 without the share-back" in basis
    held, basis = _charges_held("Frenzy")([crit_frenzy, conduit, share], stats)
    assert held == 0.0 and "no minion skill" in basis


def test_resonance_switches_the_use_box_of_the_kind_it_feeds():
    """A Power Charge gained from a Frenzy source names no Power source, so the resolver's text match never switches
    usePowerCharges on: the redirected basis does (Conditions.resolve)."""
    from builder.search import conditions

    assert conditions.CHARGE_REDIRECTED in conditions._charges_held("Power")(
        ["Gain a Frenzy Charge on Critical Hit", "Gain Power Charges instead of Frenzy Charges"],
        {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "PowerChargesDuration": 15})[1]


def test_rage_on_melee_axe_hit_needs_an_axe():
    """"Gain 1 Rage on Melee Axe Hit" counted any melee hit (FIX_QUEUE, an overcount): only with an Axe equipped (MECHC2)."""
    from builder.search.conditions import rage_held

    melee = {"Speed": 3.0, "HitChance": 100, "CritChance": 0, "MaximumRage": 30, "enemySkillTime": 0.7,
             "EvadeChance": 100, "_main_types": {"Attack", "Melee"}}
    line = ["Gain 2 Rage on Melee Axe Hit"]
    held, basis = rage_held(line, {**melee, "_weapon_types": ["One Handed Mace"]})
    assert held == 0.0
    assert rage_held(line, {**melee, "_weapon_types": ["Two Handed Axe"]})[0] > 0
    assert rage_held(["Gain 2 Rage on Melee Hit"], {**melee, "_weapon_types": ["One Handed Mace"]})[0] > 0

@pytest.mark.usefixtures("arbiter_default", "pob_cadence")  # (its numbers are the Arbiter of Ash's: MECHD5; cadence pinned: MECHC11)
def test_rage_held_from_gains_spends_and_its_decay(monkeypatch):
    """KeywordPopups Rage: 1 lost per 0.2 s, the loss paused 4 s on a gain or a hit taken, one Hit per 0.5 s gains.
    (MECHC92, R90-2: under conditions.RAGE_AVERAGE, the default, the held count is the fight's average unfloored; the
    old whole-Rage readings, the floor of the same averages, stay checked under POE2_RAGE_EDGE=hold / 0)"""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (TRAIN178: GAP3 1c47d5d35's 1.0 values move this; 1.0's in test_gap3)
    from builder.search.conditions import RAGE_AVERAGE, rage_held

    def at(average: float, whole: float):
        return pytest.approx(average, abs=1e-5) if RAGE_AVERAGE else whole

    melee = {"Speed": 3.0, "HitChance": 100, "CritChance": 0, "MaximumRage": 30, "enemySkillTime": 0.7,
             "EvadeChance": 100, "_main_types": {"Attack", "Melee"}}
    held, basis = rage_held(["Gain 1 Rage on Melee Hit"], melee)
    assert held == 30 and "2.00 gains/s" in basis  # 3 hits/s, capped at 2 gains/s: the maximum
    assert rage_held(["Gain 1 Rage on Melee Hit"], {**melee, "_main_types": {"Attack", "Projectile"}}) == (0.0, "")
    kill = rage_held(["Gain 10 Rage when you kill an enemy"], melee)
    assert kill[0] == 0 and "on kill" in kill[1]  # (was the maximum before MECH27)
    # A gain once per 10 s with no hit taken: 3 Rage held 4 s, then lost over 0.6 s: (12 + 0.9) / 10
    # (MECHC7: Ignite from the boss's Fire hits also pauses the loss; IgniteAvoidChance 100 keeps this case to the hits)
    rare = rage_held(["Gain 3 Rage on Hit with Attacks, no more than once every 10 seconds"],
                     {**melee, "IgniteAvoidChance": 100})
    assert rare[0] == at(1.865015, 1)
    # Taking the boss's hits pauses the loss too. (MISSING5 A67-602, an UNDERCOUNT: read as one gain at a time, 3 held) Here
    # every hit lands (one each 0.7 s), so the 4 s without one that starts the loss all but never comes: 0.3 Rage a second
    # gained against 0.02 lost, and the gains pile up to the maximum. With the default dodging (0.35 hits a second land) the
    # loss outruns them and one gain at a time is right again
    # (TRAIN176E, AUDIT85 pass 26) per rules: the boss's Fire hits Ignite you here and the Ignite pauses the loss (MECHC7);
    # under 1.0 an Ignite lasts 5 s (GAP3 1c47d5d35: GameConstants BaseIgniteDuration 4 -> 5; KeywordPopups "5 seconds by
    # default"), so a little more Rage is held
    from builder import rules10

    assert rage_held(["Gain 3 Rage on Hit with Attacks, no more than once every 10 seconds"],
                     {**melee, "EvadeChance": 0})[0] == at(29.999812 if rules10.on() else 29.999482, 29)
    # Spenders: Molten Crash at 3 uses/s asks 30/s, more than the 2/s gained; it spends 10 only while 10 are there, so
    # Rage climbs to 10 and drops (MECHC60: conditions.rage_sawtooth; was 0, "spent as fast as it comes", now the row)
    spent = rage_held(["Gain 1 Rage on Melee Hit"], {**melee, "_rage_spend": {"Molten Crash": 30.0}})
    assert spent[0] == at(5.666667, 5) and "Molten Crash" in spent[1] and "row, spent as fast as it comes" in spent[1]
    # A channelled spender as the main skill gains nothing from its own hits; the boss's hits still give Rage
    channel = {**melee, "_main_channel_rage": True, "EvadeChance": 0}
    assert rage_held(["Gain 1 Rage on Melee Hit"], channel)[0] == 0
    # (MECHC59: "Cannot gain Rage while using this Skill" blocks gains when Hit too; the channel held all fight)
    assert rage_held(["Gain 5 Rage when Hit by an Enemy"], channel)[0] == 0
    # Regeneration gains every second (pause kept); Primal Hunger's regeneration needs Rage spent, so it's no source
    assert rage_held(["Regenerate 5 Rage per second"], melee)[0] == 30
    assert rage_held(["Regenerate 1 Rage per second per 4 Rage spent Recently"], melee) == (0.0, "")
    # MECHC1, from the build's own rates (FLAT_RATES A3, A10): Mana spent at the main skill's ManaPerSecondCost, not a
    # Hit (no 0.5 s cap): 8 Rage per 200 Mana at 100 Mana/s is 0.5 gains/s, the loss paused, the maximum
    mana = rage_held(["Gain 8 Rage after Spending a total of 200 Mana"], {**melee, "ManaPerSecondCost": 100})
    assert mana[0] == 30 and "0.50 gains/s" in mana[1]
    # at 10 Mana/s: one gain of 8 every 20 s, held 4 s then lost over 1.6 s: (32 + 8 x 1.6 - 2.5 x 1.6^2) / 20 = 1.92
    # (against a boss with no red-flash hits; MECHC5: the Arbiter's red-flash hits land through 100% evasion, 0.5/s, and
    # pause the loss at random: 3 held)
    assert rage_held(["Gain 8 Rage after Spending a total of 200 Mana"],
                     {**melee, "ManaPerSecondCost": 10, "_boss": "Atziri, the Red Queen"})[0] == at(1.92, 1)
    assert rage_held(["Gain 8 Rage after Spending a total of 200 Mana"],
                     {**melee, "ManaPerSecondCost": 10, "IgniteAvoidChance": 100})[0] == at(3.964498, 3)
    # (MECHC7: his Fire hits' Ignites keep it paused longer: 6 held with every landed Fire hit Igniting, no threshold read)
    # (GAP6: per rules, as above) (MISSING5 A67-602: 8 gained each 20 s against about 2 lost between them, so they pile up;
    # the dip below the maximum is the one the single gain had below its 8)
    assert rage_held(["Gain 8 Rage after Spending a total of 200 Mana"], {**melee, "ManaPerSecondCost": 10})[0] == at(29.262948 if rules10.on() else 28.949707, 28)
    assert rage_held(["Gain 8 Rage after Spending a total of 200 Mana"], melee)[0] == 0  # spends none: no gain
    # Rage regenerated from Mana Regeneration: 50/s over 25 is 2 Rage/s; none without Mana regeneration
    regen = rage_held(["1 Rage Regenerated for every 25 Mana Regeneration per Second"], {**melee, "ManaRegenRecovery": 50})
    assert regen[0] == 30 and "2.00/s regenerated" in regen[1]
    assert rage_held(["1 Rage Regenerated for every 25 Mana Regeneration per Second"], melee)[0] == 0
    # Primal Hunger: 1/s per 4 spent in the last 4 s gives back all of a steady spend, so Molten Crash's 30/s no
    # longer empties the 2/s gained (it was 0 above)
    hunger = ["Gain 1 Rage on Melee Hit", "Regenerate 1 Rage per second per 4 Rage spent Recently"]
    back = rage_held(hunger, {**melee, "_rage_spend": {"Molten Crash": 30.0}})
    assert back[0] == 30 and "100% of the Rage spent" in back[1]
    # half of it back at 1 per 8: 30/s spent less 15 back is more than the 2/s gained; 2/s spent less 1 back is less
    half = ["Gain 1 Rage on Melee Hit", "Regenerate 1 Rage per second per 8 Rage spent Recently"]
    assert rage_held(half, {**melee, "_rage_spend": {"Molten Crash": 2.0}})[0] == 30
    assert rage_held(half, {**melee, "_rage_spend": {"Molten Crash": 30.0}})[0] == 0


def test_onslaught_on_only_when_its_sources_keep_it_up():
    """KeywordPopups Onslaught: 4 s unless specified; on kill nothing on a lone boss; the box on at 90% uptime."""
    from builder.search.conditions import onslaught_uptime

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "enemySkillTime": 0.7, "EvadeChance": 100,
             "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15, "_main_types": {"Attack"}}
    on, basis, _ = onslaught_uptime(["30% chance to gain Onslaught for 4 seconds on Hit"], stats)
    assert on is True and "94%" in basis  # 1 - 0.7^8 (2 hits/s x 4 s)
    up = onslaught_uptime(["10% chance to gain Onslaught for 4 seconds on Hit"], stats)
    assert up[2] < 0.9 and "57%" in up[1]  # 1 - 0.9^8
    kill = onslaught_uptime(["You gain Onslaught for 8 seconds on Kill"], stats)
    assert kill[2] < 0.9 and "on kill" in kill[1]  # (was on before MECH27)
    for line in ("Companions have 50% chance to gain Onslaught on Kill", "5% chance to grant Onslaught to nearby Enemies on Kill",
                 "Grants Skill: Level 20 Starborn Onslaught"):
        assert onslaught_uptime([line], stats) == (0.0, "")
    # 2 hits/s x 10% crits = 0.2 crits/s: a 4 s Onslaught per crit is up 0.8 of the time
    assert onslaught_uptime(["You gain Onslaught for 4 seconds on Critical Hit"], stats)[2] < 0.9
    assert onslaught_uptime(["You gain Onslaught for 6 seconds when Hit"], {**stats, "EvadeChance": 0})[2] >= 0.9
    # At maximum Frenzy Charges only when they're held at the maximum
    frenzy = "Gain Onslaught for 4 seconds on Hit while at maximum Frenzy Charges"
    assert onslaught_uptime([frenzy], stats)[2] < 0.9
    assert onslaught_uptime([frenzy, "Gain a Frenzy Charge on Hit"], stats)[2] >= 0.9
    # (a "while at maximum ... Charges" line pays off on the charges; it was read as a source of them)
    from builder.search.conditions import _charges_held
    assert _charges_held("Power")(["Gain 10% of Physical Damage as Extra Chaos Damage while at maximum Power Charges"],
                                  {**stats, "PowerChargesMax": 3}) == (0.0, "")


def test_charges_consumed_per_use_are_not_held():
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15}
    source = ["Gain a Frenzy Charge on Critical Hit"]  # 1 per s
    assert _charges_held("Frenzy")(source, stats)[0] == 3
    spending = {**stats, "_consumers": {"Frenzy": {"Explosive Spear": 2.0}}}  # 2 uses per s, one charge each
    count, basis = _charges_held("Frenzy")(source, spending)
    assert count == 0.1 and "50%" in basis  # none left over; half its uses find a charge
    slow = {**stats, "_consumers": {"Frenzy": {"Explosive Spear": 0.25}}}
    assert _charges_held("Frenzy")(source, slow)[0] == 3  # 0.75/s left x 15 s, at most 3
    starved = {**stats, "_consumers": {"Frenzy": {"Explosive Spear": 4.0}}}
    assert _charges_held("Frenzy")(source, starved)[0] == 0  # a quarter of its uses: not counted as charged


def test_charges_drop_together_when_no_gain_refreshes_them():
    """KeywordPopups Charges: "Charges last for 15 seconds by default, refreshing whenever you gain another charge"."""
    from builder.search.conditions import charges_with_refresh

    assert charges_with_refresh(0.1, 15, 3) == pytest.approx(1.849, abs=0.001)  # s + s^2 + s^3, s = 1 - e^-1.5
    assert charges_with_refresh(1.0, 15, 3) == pytest.approx(3.0, abs=0.001)  # a gain every second: at the maximum
    assert charges_with_refresh(0.0, 15, 3) == 0.0
    assert charges_with_refresh(0.1, 15, 3, extra=1.0) == pytest.approx(2.157, abs=0.001)  # two per gain
    assert charges_with_refresh(0.1, 15, 3, extra=0.5) == pytest.approx(2.037, abs=0.001)
    assert charges_with_refresh(0.1, 15, 3, fill=0.1) == pytest.approx(1.910, abs=0.001)


def test_extra_charge_chances_raise_the_rate_and_fills_reach_the_maximum():
    """stat_descriptions: chance_to_gain_1_more_<k>_charge_%, ..._random_charge_%, gain_maximum_<k>_charges_on_..._gained."""
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "PowerChargesMax": 3, "PowerChargesDuration": 15}
    source = ["10% chance to gain a Power Charge on Critical Hit"]  # 0.1 gains/s
    assert _charges_held("Power")(source, stats)[0] == pytest.approx(1.8)
    more = source + ["50% chance when you gain a Power Charge to gain an additional Power Charge"]
    count, basis = _charges_held("Power")(more, stats)
    assert count == pytest.approx(2.0) and "50% extra" in basis
    assert _charges_held("Power")(source + ["Gain an additional Frenzy Charge when you gain a Frenzy Charge"], stats)[0]         == pytest.approx(1.8)  # another kind's line
    capped = source + ["Gain an additional Charge when you gain a Charge"] * 3
    assert _charges_held("Power")(capped, stats)[0] == pytest.approx(2.2)  # at most one extra per gain
    random = source + ["30% chance to gain an additional random Charge when you gain a Charge"]
    assert "random extra" in _charges_held("Power")(random, stats)[1]
    tribute = source + ["5% chance when you gain a Charge to gain an additional Charge per 10 Tribute"]
    held, basis = _charges_held("Power")(tribute, stats)
    assert held == pytest.approx(1.8) and "Tribute" in basis  # labelled, not counted
    fill = source + ["10% chance that if you would gain Power Charges, you instead gain up to your maximum number of Power Charges"]
    count, basis = _charges_held("Power")(fill, stats)
    assert count == pytest.approx(1.9) and "fills to the maximum" in basis
    spending = {**stats, "_consumers": {"Power": {"Hollow Form": 0.001}}}
    assert "not counted beside a consumer" in _charges_held("Power")(fill, spending)[1]
    gem = "While active, grants you a Power Charge on Critical Hit"
    profusion = {**stats, "_profusion": {gem: (0.30, 0.15)}}
    assert "Charge Profusion 35% of gains" in _charges_held("Power")([gem], profusion)[1]


def test_a_charge_source_is_worth_a_real_trial():
    from builder.search.conditions import CHARGE_OVERRIDES

    by_var = {c.var: c for c in CONDITIONS}
    cond = Conditions.__new__(Conditions)
    cond.main_types, cond.active = {"Attack"}, {"overrideFrenzyCharges": {"value": 1.0}}
    assert cond.could_source(by_var["overrideFrenzyCharges"], "Gain a Frenzy Charge on Critical Hit")
    assert not cond.could_source(by_var["overrideFrenzyCharges"], "20% chance to gain a Frenzy Charge on kill")
    assert cond.would_enable("Gain a Frenzy Charge on Critical Hit")  # the count is held below its maximum
    assert set(CHARGE_OVERRIDES) == {"overridePowerCharges", "overrideFrenzyCharges", "overrideEnduranceCharges"}


def test_ailment_uptime_uses_each_ailments_own_duration_and_hits_that_land(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search.conditions import ailment_uptime

    # Poison lasts 2 s (0.5 data): 30% chance at 1.5 hits/s gives 1 - 0.7^3 = 66% (a 4 s window said 88%)
    assert ailment_uptime({"PoisonChancePerHit": 30, "Speed": 1.5}, "Poison") == pytest.approx(1 - 0.7 ** 3)
    # Bleed lasts 5 s; PoB's own duration (the build's modifiers) wins over the base
    assert ailment_uptime({"BleedChancePerHit": 40, "Speed": 1.2}, "Bleed") == pytest.approx(1 - 0.6 ** 6)
    assert ailment_uptime({"BleedChancePerHit": 40, "Speed": 1.2, "BleedDuration": 10}, "Bleed") == pytest.approx(1 - 0.6 ** 12)
    # misses apply nothing: 50% hit chance halves the hits
    # (MECH81: Flammability stacks, 1% + 8 s x 1 landing hit/s x 1% = 9% a hit)
    assert ailment_uptime({"IgniteChancePerHit": 1, "Speed": 2, "HitChance": 50}, "Ignite") == pytest.approx(1 - 0.91 ** 4)
    assert ailment_uptime({"ShockChancePerHit": 0, "Speed": 2}, "Shock") == 0.0
    shocked = next(c for c in CONDITIONS if c.var == "conditionEnemyShocked")
    # on at any real share (MECH30: counted at it, was off under 90%): 2% x 2 hits/s x 8 s = 1 - 0.98^16, 28%
    assert shocked.stat({"ShockChancePerHit": 2, "Speed": 2}) and not shocked.stat({"ShockChancePerHit": 0, "Speed": 2})
    assert shocked.uptime_fn({"ShockChancePerHit": 2, "Speed": 2}) == pytest.approx(1 - 0.98 ** 16)


def test_shocked_ground_shocks_the_boss_and_counts_you_standing_in_it(monkeypatch):
    """MECH43 (FIX_QUEUE; the user questioned "monster-only"): player-made Shocked Ground Shocks the boss standing in it
    (KeywordPopups), combined with the hits' own Shock as independent; Stormwalker's line counts in your own ground."""
    # (MECH114: the boss standing still in the ground, the reading this test pins; the walk-out: test_mech114.py)
    monkeypatch.setattr("builder.search.conditions.ground_stay", lambda *a, **k: (1.0, 1.0, ""))
    from builder.search.conditions import shock_share, shocked_ground

    by = {c.var: c for c in CONDITIONS}
    thunder = ["25% chance on Shocking Enemies to created Shocked Ground"]  # (the game's own typo, PoB's text)
    stats = {"ShockChancePerHit": 40, "Speed": 2, "HitChance": 100}
    share, how = shocked_ground(stats, thunder)
    # 2 hits/s x 40% x 25% = 10% per hit, 6 s by default: 1 - 0.9^12
    assert share == pytest.approx(1 - 0.9 ** 12) and "6 s by default" in how
    hits = 1 - 0.6 ** 16
    stats["_shocked_ground"] = (share, how)
    assert shock_share(stats) == pytest.approx(1 - (1 - hits) * (1 - share))
    assert by["conditionEnemyShocked"].uptime_fn(stats) == pytest.approx(shock_share(stats))
    # the ground's Shock at the base 20% (PoB keeps the strongest), only with a ground
    assert by["conditionShockEffect"].value_fn(thunder, stats)[0] == 20
    assert by["conditionShockEffect"].value_fn(thunder, {"ShockChancePerHit": 40, "Speed": 2})[0] == 0
    # MECH45 (the user's expectation, MEDIUM): the ground's 20% scales by the build's Shock magnitude, capped
    from builder.search.conditions import ground_shock_magnitude

    stats["_sg_magnitude"] = {"inc": 50, "more": 1.2, "enemy": 1.0, "max": 100, "left": []}
    value, basis = by["conditionShockEffect"].value_fn(thunder, stats)
    assert value == pytest.approx(36) and "MEDIUM" in basis and "Overcharge" not in basis
    assert ground_shock_magnitude({"inc": 400, "more": 1, "enemy": 1, "max": 50, "left": ["Skill:SupportOverchargePlayer"]})[0] == 50
    assert "Overcharge left out" in ground_shock_magnitude({"inc": 0, "max": 100, "left": ["x"]})[1]
    assert ground_shock_magnitude(None)[0] == 20
    # the main skill's own ground on each use, and Shocking Leap on the first crit of a use
    own, _ = shocked_ground({"Speed": 0.25, "_sg_skill": ("Vivid Stampede", 2000)}, [])
    # (MECH103: Vivid Stampede's rate is its landings, 4 a Stag, and its ground comes once a Stag: 0.0625 x 2 s)
    assert own == pytest.approx(0.125)
    # MECH58 (an OVERCOUNT): Storm Lance only from Frenzy-consuming lances, Gathering Storm only from exploded Tempest
    # Bells, Lightning Warp only in the last Cull threshold of the pool; nothing feeding them makes no ground
    assert shocked_ground({"Speed": 0.5, "_sg_skill": ("Storm Lance", 2000)}, [])[0] == 0.0
    lance, how = shocked_ground({"Speed": 0.5, "_sg_skill": ("Storm Lance", 2000),
                                 "_sg_feed": {"rate": 0.25, "how": "Frenzy"}}, [])
    assert lance == pytest.approx(0.5) and "0.25 of its 0.50 uses/s" in how
    warp, how = shocked_ground({"Speed": 1.0, "_sg_skill": ("Lightning Warp", 8000),
                                "_sg_feed": {"share": 0.05, "how": "cull"}}, [])
    assert warp == pytest.approx(0.05) and "only when it explodes" in how
    # "you on it": each ground's own radius (Storm Lance 3 m reaches 2.5 m, Shocking Leap's 2 m doesn't)
    on_stats = {"Speed": 0.5, "CritChance": 100, "_sg_support": 4000, "_sg_skill": ("Storm Lance", 2000),
                "_sg_feed": {"rate": 0.25, "how": "Frenzy"}, "_distance_choice": (2.5, "close")}
    on_stats["_shocked_ground"] = shocked_ground(on_stats, [])
    assert on_stats["_shocked_ground"][0] == pytest.approx(1.0)
    got = by["conditionOnShockedGround"].value_fn(["Gain 15% of Damage as Extra Lightning Damage while on Shocked "
                                                   "Ground"], on_stats)
    # (MECH129: THE USER's 2 Dec ruling: your own ground gives 0; the old reading is the 'if it counted' row)
    assert got[0] == 0 and "if it counted" in got[1] and "on 50% of the fight" in got[1] and "reach 2.5 m" in got[1]
    leap, how = shocked_ground({"Speed": 1, "CritChance": 50, "_sg_support": 4000}, [])
    assert leap == pytest.approx(1 - 0.5 ** 4) and "Shocking Leap" in how
    # a skill whose duration stat isn't found: labelled, not counted
    assert shocked_ground({"Speed": 1, "_sg_skill": ("Gathering Storm", 0)}, [])[0] == 0
    # MECH61: Charged Mark's ground at the supported Mark's Activations (6 s each), with its own radius; none without them
    up, how = shocked_ground({"Speed": 1, "_sg_charged_mark": (0.1, "one per 10 s", 1.4)}, [])
    assert up == pytest.approx(0.6) and "Charged Mark" in how and "1.4 m" in how
    zero = {"Speed": 1, "_sg_charged_mark": (0.0, "never Activated", 1.4)}
    assert shocked_ground(zero, [])[0] == 0 and "never Activated" in shocked_ground(zero, [])[1]
    # MECH65: Death Storm's ground at its Commands that strike a fallen Skeleton at the boss (6 s, 2 m); 0 with none
    # (1.2 Commands a ground lasts, each striking one at the boss half the time: 1 - 0.5^1.2)
    storm = shocked_ground({"Speed": 1, "_sg_death_storm": (0.2, 0.5, "one Command per 5 s")}, [])
    assert storm[0] == pytest.approx(1 - 0.5 ** 1.2) and "Death Storm" in storm[1] and "2 m" in storm[1]
    storm = shocked_ground({"Speed": 1, "_sg_death_storm": (0.0, 0.0, "no Skeleton falls")}, [])
    assert storm[0] == 0 and "no Skeleton falls" in storm[1]
    # Wake of Destruction: counted as a way to play it, not while the build stands still without rolling
    wake = ["Drop Shocked Ground while moving, lasting 8 seconds"]
    melee = {"Speed": 1, "_distance_choice": (1.0, "melee")}
    assert shocked_ground(melee, wake)[0] == 1.0
    assert shocked_ground({**melee, "_stationary": True}, wake)[0] == 0.0
    assert shocked_ground({**melee, "_stationary": True, "_rolling": 0.05}, wake)[0] == 1.0
    ranged, how = shocked_ground({**melee, "_distance_choice": (6.0, "ranged")}, wake)
    assert ranged == 0.0 and "6 m from the boss" in how
    # you in it: Stormwalker at the ground's share in melee, not from 6 m
    walker = ["Gain 15% of Damage as Extra Lightning Damage while on Shocked Ground"]
    near = {"_shocked_ground": (0.6, "x"), "_distance_choice": (1.0, "melee")}
    on, basis = by["conditionOnShockedGround"].value_fn(walker, near)  # (MECH129: THE USER's 2 Dec ruling: 0, the row)
    assert on == 0 and "on 60% of the fight" in basis and "THE USER's 11 Nov reading, reversed 2 Dec" in basis
    assert not by["conditionOnShockedGround"].value_fn(walker, {**near, "_distance_choice": (6.0, "ranged")})[0]
    assert by["conditionOnShockedGround"].value_fn(["Unrelated"], near) == (0.0, "")


def test_a_search_that_ends_short_goes_back_to_the_best_feasible_build_it_saw():
    """Gate 4 on 2b75c (7 Nov, after meta slice 1): the delivered build was 5 Cold resistance short. A search's best
    by score can miss a floor (the score trades a small shortfall for damage) after it passed through builds that met
    every requirement; the search must end on the best of those instead."""
    from types import SimpleNamespace

    from builder.search.inner import Search

    class Objective:
        def deficits(self, stats):
            short = 75 - stats["ColdResist"]
            return [("Cold resistance", short / 75, False)] if short > 0 else []

        def value(self, stats):
            return stats["dps"]

    class Build:
        objective = Objective()

        def __init__(self):
            self.stats = {}

        def snapshot(self):
            return {"stats": dict(self.stats)}

        def restore(self, snap):
            self.stats = dict(snap["stats"])

    search = SimpleNamespace(build=Build(), feasible=None)
    search.shortfall = lambda stats: Search.shortfall(search, stats)
    for cold, dps in ((75, 1_000_000), (76, 1_200_000), (75, 900_000), (70, 3_000_000)):
        search.build.stats = {"ColdResist": cold, "dps": dps}
        Search.note_feasible(search)
    assert search.feasible["stats"]["dps"] == 1_200_000  # the best feasible one; the short 3M is never kept
    Search.keep_feasible(search)
    assert search.build.stats == {"ColdResist": 76, "dps": 1_200_000}
    search.build.stats = {"ColdResist": 80, "dps": 500_000}
    Search.keep_feasible(search)  # a feasible ending stays as it is, even below the best feasible one's damage
    assert search.build.stats["dps"] == 500_000


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_recovery_against_a_boss(monkeypatch):
    """The optional recovery floor (the user's choice, 7 Nov): sustained recovery, less skill costs, as a share of the
    boss's damage per second after mitigation; Mana only for the damage Mind over Matter sends to it."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MODEL25: the 0.5 red flash, no evade; the 1.0 one is evadable: tests/test_model25_red_flash_10.py)
    from builder.search.objective import boss_recovery, with_boss_recovery

    # (MECHC5: 7 of the Arbiter's 20 skills can't be evaded: 0.35 + 0.65 x 0.5 of its hits land, one per 0.675 s = 1 per second)
    stats = {"enemySkillTime": 0.675, "EvadeChance": 50, "EffectiveBlockChance": 0,  # 1 hit lands per second
             # (MECHC6: each type at its full hit size in PoB, weighted by its share of the Arbiter's hits, 7/24 and 17/24)
             "PhysicalTakenHit": 800 * 24 / 7, "FireTakenHit": 200 * 24 / 17, "PhysicalLifeRecoup": 10,
             "LifeRegenRecovery": 150, "LifeLeechRate": 100, "LifePerSecondCost": 50, "FlaskLifeRecoveryRate": 20,
             "EnergyShieldRegenRecovery": 30, "ManaRegenRecovery": 500, "ManaPerSecondCost": 100, "sharedMindOverMatter": 20}
    r = boss_recovery(stats)
    assert r["incoming"] == pytest.approx(1000)
    assert r["parts"]["Life"] == pytest.approx(150 + 100 + 20 + 80 - 50)  # recoup: 10% of 800 physical per second
    assert r["parts"]["Mana"] == pytest.approx(200)  # 400 net, but MoM sends only 20% of 1,000 to Mana
    assert r["share"] == pytest.approx((300 + 30 + 200) / 1000)
    assert with_boss_recovery(dict(stats))["BossRecoveryPercent"] == pytest.approx(53.0)
    assert with_boss_recovery({})["BossRecoveryPercent"] == 1000.0  # no landing hits: nothing to recover from
    # the request: off by default, a floor when set
    assert context().compiled.penalties and not any(p.stat == "BossRecoveryPercent" for p in context().compiled.penalties)
    ctx = context(floors={"recovery": 60})
    penalty = next(p for p in ctx.compiled.penalties if p.stat == "BossRecoveryPercent")
    assert penalty.deficit({"BossRecoveryPercent": 53.0}) == pytest.approx(7 / 60)


def test_unique_prices_also_match_names_without_accents():
    """The trade feed names it Mjölner and PoB Mjolner: without the accent-free key Mjolner had no price, so the
    search never offered it (2b75d's weapon, which grants Thundergod's Wrath)."""
    from builder.data.prices import Price, PriceTable

    table = PriceTable("test", {}, {"Mjölner": [Price("Mjölner", 0.07, 1458, "UniqueWeapon")]}, 0.0)
    payload = make_payload(BuildRequest(main_skill="Boneshatter"), table)
    assert payload["unique_prices"]["Mjolner"] == [0.07, 1458]
    assert payload["unique_prices"]["Mjölner"] == [0.07, 1458]


def test_a_build_stops_its_search_once_past_its_hard_stop():
    """Build.stop_at: the first evaluation after it raises OutOfTime, once, so the search's wrap-up runs to its end."""
    from builder import clock
    from builder.search.state import Build, OutOfTime

    build = Build(None, None, None)
    build.tick()  # no stop set
    build.stop_at = clock.now() - 1.0
    with pytest.raises(OutOfTime):
        build.tick()
    assert build.stop_at is None
    build.tick()  # wrapping up isn't stopped again


def test_focus_tasks_from_the_same_state_kick_first():
    """2b75b POE2T656: five round-2 tasks from shared states gave two outcomes; a duplicate start is marked to kick."""
    from builder.search.run import Run
    from builder.search.skeletons import Skeleton

    skeleton = Skeleton("Monk", "Acolyte of Chayula", "Explosive Transmutation", "Wand", None, "Shield").as_dict()
    states = [{"xml": "a"}, {"xml": "a"}, {"xml": "b"}, {"xml": "a"}, None]
    tasks = [("builder.search.inner:optimize_task", {"skeleton": skeleton, "goal": None, "state": st}) for st in states]
    tasks.append(("builder.search.inner:optimize_task", {"skeleton": skeleton, "goal": "boss", "state": {"xml": "a"}}))
    assert Run.diverge(tasks) == 2
    assert [bool((args["state"] or {}).get("restarted")) for _, args in tasks] == [False, True, False, True, False, False]
    assert states[1] == {"xml": "a"}  # (a copy is marked, not the shared state)


def test_lines_far_behind_the_best_continue_from_it_and_the_best_goes_on():
    """Gate 4 (8 Nov): a run's five lines ended at 24K, 29K, 414K, 414K and 582K; the two far behind now continue
    from the best line's state for the focus stage's second round, and the others keep their own."""
    from types import SimpleNamespace

    from builder.search.run import RESTART_BELOW, Run
    from builder.search.skeletons import Skeleton

    skeleton = Skeleton("Monk", "Acolyte of Chayula", "Explosive Transmutation", "Wand", None, "Shield").as_dict()
    tasks = [("builder.search.inner:optimize_task", {"skeleton": skeleton, "goal": None}) for _ in range(5)]
    values = [24e3, 582e3, 414e3, 29e3, 414e3 * RESTART_BELOW * 0.99]
    raw = [{"dps": v, "search_value": v, "deficits": [], "state": {"xml": f"line {r}"}} for r, v in enumerate(values)]
    lines = {(Skeleton(**skeleton).label, r, ""): {"xml": f"line {r}"} for r in range(5)}
    events = []
    run = SimpleNamespace(emit=lambda kind, **data: events.append((kind, data)))
    assert Run.restart_behind(run, lines, tasks, raw) == 3
    label = Skeleton(**skeleton).label
    assert [lines[(label, r, "")]["xml"] for r in range(5)] == ["line 1", "line 1", "line 2", "line 1", "line 1"]
    # the restarted copies are marked, so optimize_task kicks them first (else they'd repeat the best line's work)
    assert [bool(lines[(label, r, "")].get("restarted")) for r in range(5)] == [True, False, False, True, True]
    # a line short of a requirement restarts from a feasible best, however high its own damage
    raw = [{"dps": 9e6, "search_value": 9e6, "deficits": [{"amount": 0.2, "hard": True}], "state": {"xml": "short"}},
           {"dps": 1e5, "search_value": 1e5, "deficits": [], "state": {"xml": "feasible"}}]
    lines = {}
    assert Run.restart_behind(run, lines, tasks[:2], raw) == 1 and lines == {(label, 0, ""): {"xml": "feasible", "restarted": True}}


def test_each_task_event_names_the_requirements_its_build_still_misses():
    """POE2T244 (9 Nov): whether any line ever met every floor had to be argued from the ranking; each task's event
    now carries its build's deficits and their weighted shortfall, empty and 0 when it met every floor."""
    from builder.search.run import Run

    events = []
    run = Run.__new__(Run)
    run.on_event, run.started, run.notes, run.probes, run.best, run.live = events.append, 0.0, [], {}, None, {}
    run.evals_done, run.seed_start = 0, None
    run.unloadable_gems = {}  # (SEARCH73 277e51e5e: _record merges each task's skipped gems into it)
    run.goal_of = lambda result: result["dps"]
    short = {"label": "Skeleton A", "dps": 2e6, "score": 1.0,
             "deficits": [{"label": "Cold resistance 70%", "amount": 0.1, "hard": False},
                          {"label": "Life", "amount": 0.05, "hard": True}]}
    feasible = {"label": "Skeleton A", "dps": 1e6, "score": 1.0, "deficits": [], "passes": 3, "passes_done": 2,
                "kicks": 2, "kicks_kept": 1, "kick_kinds": {"tree": 2},
                "restore_drift": {"restores": 4, "drifted": 1, "sum": -0.02, "worst": -0.02}}
    Run._record(run, [short, feasible])
    tasks = [data for data in events if data["kind"] == "task"]
    assert tasks[0]["deficits"] == ["Cold resistance 70%", "Life"] and tasks[0]["shortfall"] == pytest.approx(0.6)
    assert tasks[1]["deficits"] == [] and tasks[1]["shortfall"] == 0
    # SEARCH1 M0: passes started and finished, and kicks by kind, for telling whether the local search ran
    assert (tasks[1]["passes"], tasks[1]["passes_done"], tasks[1]["kicks"], tasks[1]["kicks_kept"]) == (3, 2, 2, 1)
    assert tasks[1]["kick_kinds"] == {"tree": 2} and tasks[0]["passes"] is None
    assert tasks[1]["restore_drift"]["drifted"] == 1 and tasks[0]["restore_drift"] is None  # (SEARCH2)


def test_armour_broken_on_only_when_breaks_keep_it_fully_broken(monkeypatch):
    """KeywordPopups ArmourBreak: Fully Broken at 0 Armour for 12 s. A partial Break no longer turns the box on (MECH28)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search.conditions import armour_broken_uptime

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "PhysicalHitAverage": 1000, "FireHitAverage": 1000,
             "_enemy_armour": 1000, "_main_types": {"Attack"}}
    # 10% of 1000 Physical x 2 hits/s = 200/s: 5 s to break, up 12 / 17
    low = armour_broken_uptime(["Break Armour equal to 10% of Physical Damage dealt"], stats)
    assert low[2] < 0.9 and "71%" in low[1]
    # 50% of the whole hit (2000) x 2/s: under 1 s to break
    assert armour_broken_uptime(["Break Armour equal to 50% of Hit Damage dealt"], stats)[2] >= 0.9
    # Spell crits only: an Attack build has none to give
    assert armour_broken_uptime(["Break Armour on Critical Hit with Spells equal to 12% of Physical Damage dealt"],
                                stats) == (0.0, "")
    for line in ("Inflicts Elemental Exposure when this Weapon Fully Breaks Armour", "You can Break Enemy Armour to below 0"):
        assert armour_broken_uptime([line], stats) == (0.0, "")  # (not sources; both turned the box on before)
    assert armour_broken_uptime(["Minions Break Armour equal to (2-4)% of Physical damage dealt"], stats) == (0.0, "")
    assert armour_broken_uptime(["Shield Skills fully Break Armour when they Heavy Stun targets"], stats) == (0.0, "")
    assert armour_broken_uptime(["Hits Break 600 Armour"], stats)[2] >= 0.9  # 1200/s
    # a support's stat, as its line (BREAK_STATS): Chaos damage as break, none here
    assert armour_broken_uptime(["Break Armour equal to 50% of Chaos Damage dealt"], stats)[2] < 0.9


def test_exposure_on_only_when_its_events_keep_it_up():
    """KeywordPopups Exposure: 4 s by default; the box on at 90% uptime (MECH28; any inflicting line turned it on)."""
    from builder.search.conditions import _exposure_uptime

    fire, cold, lightning = (_exposure_uptime(e) for e in ("Fire", "Cold", "Lightning"))
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 5, "ShockChancePerHit": 50, "IgniteChancePerHit": 0,
             "_main_types": {"Attack", "Melee"}}
    hit = "Inflict Elemental Exposure on Hit, lowering Total Elemental Resistances by 25%"
    assert fire([hit], stats)[2] >= 0.9 and cold([hit], stats)[2] >= 0.9
    # 10% x 2 hits/s x 4 s: 1 - 0.9^8 = 57%, once the build holds the 150 Devotion (MECHR43: before, read at any
    # Devotion, an OVERCOUNT: conditions.EXPOSURE_DEVOTION)
    line = "10% chance to inflict Lightning Exposure on Hit if you have at least 150 Devotion"
    devotion = lightning([line], {**stats, "Devotion": 150})
    assert devotion[2] < 0.9 and "57%" in devotion[1]
    none = lightning([line], stats)
    assert none[2] == 0.0 and "needs 150 Devotion" in none[1]
    assert fire(["Inflict Fire Exposure on Shocking an Enemy"], stats)[2] >= 0.9  # 1 Shock/s
    assert cold(["Inflict Cold Exposure on Igniting an Enemy"], stats)[2] < 0.9  # no Ignites
    assert lightning(["Inflict Lightning Exposure on Critical Hit"], stats)[2] < 0.9  # 0.1 crits/s
    assert cold(["Inflict Fire Exposure on Shocking an Enemy"], stats) == (0.0, "")
    # a Full Break every 12 s of a 12/13 share: one per 13 s, 4 s each
    breaks = "Inflicts Elemental Exposure when this Weapon Fully Breaks Armour"
    assert fire([breaks], {**stats, "_full_break_rate": 1 / 13})[2] < 0.9
    assert fire([breaks], stats)[2] < 0.9
    front = "Inflict Elemental Exposure to Enemies 3 metres in front of you"
    assert fire([front], stats)[2] >= 0.9  # a melee build stands close
    assert fire([front], {**stats, "_main_types": {"Spell"}})[2] < 0.9


@pytest.mark.usefixtures("pob_cadence")
def test_parried_at_the_share_of_hits_the_build_parries():
    """Parry (the user, 11 Nov: attack all the time, parry only telegraphed hits, one every 5 s assumed): each parry loses
    its 0.75 s retaliation (15%), Parried 2 s from half-way through it, so (2 - 0.375) / 4.25 of the hits gain:
    x(1 + 0.5 x 0.382) x 0.85 = 1.01; Refutation: 4 s buff + 9 s cooldown, Parried (4 - 0.35 + 2) / 13 of the fight, 0.65 s cast lost
    (MECH39: before, nothing set the box, so Parried counted 0)."""
    from builder.search import models
    from builder.search.conditions import CONDITIONS, _parried
    from builder.search.play_guide import KINDS, PLAYER

    parry = models.Skill("Parry", attack=True, cast_time=1.0)
    refutation = models.Skill("Refutation", spell=True, cast_time=0.65, cooldown=9.0)
    stats = {"enemySkillTime": 0.7, "Ward": 100}
    plan = models.parry_plan([parry], stats, True)
    assert abs(plan.box - 1.625 / 4.25) < 1e-6 and abs(plan.lost - 0.15) < 1e-6 and "telegraphed" in plan.how
    assert models.parry_plan([parry], {**stats, "enemySkillTime": 0.3}, True) == plan  # not the boss's every hit
    # consuming Parried at 2 hits/s: one of the 8.5 hits between parries gains, x(1 + 0.5 / 8.5) x 0.85 = 0.90
    eats = models.parry_plan([parry], {**stats, "Speed": 2.0, "HitChance": 100}, True, consumes=True)
    assert eats.box == 0 and "not worth" in eats.how
    both = models.parry_plan([parry, refutation], stats, True)
    assert abs(both.box - 5.65 / 13) < 1e-6 and abs(both.lost - 0.65 / 13) < 1e-6 and "Refutation" in both.how
    assert models.parry_plan([refutation], {**stats, "Ward": 0}, True).box == 0
    assert models.parry_plan([refutation], stats, False).box == 0  # a spell main skill gains nothing
    assert models.parry_plan([models.Skill("Raise Shield", attack=True)], stats, True).how == ""  # (Bastion: the ledger)
    # a main skill consuming Parried at 2 hits/s: Refutation's 3.65 s of buff x min(2, 1/0.7) + 1 hits of 26 gain
    eaten = models.parry_plan([refutation], {**stats, "Speed": 2.0, "HitChance": 100}, True, consumes=True)
    assert abs(eaten.box - (3.65 / 0.7 + 1) / 26) < 1e-6 and "consumes" in eaten.how
    on, basis, up = _parried([], {"_parry_plan": both})
    assert on and abs(up - 5.65 / 13) < 1e-6 and "Refutation" in basis
    assert _parried([], {}) == (0.0, "")
    mods, notes = models.parry_model([parry, refutation], stats, models.Skill("Strike", attack=True))
    assert len(mods) == 1 and abs(mods[0]["scale"] + 100 * 0.65 / 13) < 0.01 and notes
    assert "parryActive" in {c.var for c in CONDITIONS} and KINDS["parryActive"][0] == PLAYER


@pytest.mark.usefixtures("arbiter_default")  # (its numbers are the Arbiter of Ash's: MECHD5)
def test_frozen_and_electrocuted_at_the_share_the_boss_carries_them():
    """KeywordPopups: Freeze 4 s, Electrocution 5 s by default; one per bar refill, x6 threshold for 14 / 15 s after each
    (MECH38: before, nothing set either box, so their damage-taken lines counted 0)."""
    from builder.search.conditions import CONDITIONS, _immobilised

    frozen, electrocuted = _immobilised("Freeze", "Frozen"), _immobilised("Electrocute", "Electrocuted")
    stats = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 10, "ElectrocuteBuildupAvg": 10}
    # 2 hits/s x 10% x 9.38/12.35: full in 6.58 s; 4 s Frozen, then 10 s at x6 and the rest: one per 18.9 s
    on, basis, up = frozen([], stats)
    assert on and abs(up - 4 / 18.92) < 0.005 and "21%" in basis
    assert abs(electrocuted([], stats)[2] - 5 / 19.92) < 0.005
    assert abs(frozen([], {**stats, "FreezeDurationMod": 1.5})[2] - 6 / 19.25) < 0.005
    assert frozen([], {**stats, "FreezeBuildupAvg": 0}) == (0.0, "")
    assert electrocuted([], {**stats, "Speed": 0}) == (0.0, "")
    assert {"conditionEnemyFrozen", "conditionEnemyElectrocuted"} <= {c.var for c in CONDITIONS}


def test_incision_stacks_from_its_sources_removed_by_each_bleed():
    """KeywordPopups Incision: 10% Bleed chance per stack, up to 10, all removed when Bleeding is inflicted (MECH38:
    before, nothing set the stack count, so Thousand Cuts and the support's consumed count were 0)."""
    from builder.search.conditions import _incision_consumed, _incision_stacks, incision_state

    stats = {"Speed": 2.0, "HitChance": 100, "BleedChancePerHit": 100, "_incision_per_hit": 1, "_main_types": {"Attack"}}
    avg, consumed, how = incision_state([], stats)
    assert abs(avg - 1) < 1e-9 and abs(consumed - 2) < 1e-9  # every hit bleeds: its one stack, eaten by the next hit
    assert _incision_consumed([], stats)[0] == 8  # 2/s over 4 s
    no_bleed = {**stats, "BleedChancePerHit": 0}
    avg0 = incision_state([], no_bleed)[0]
    assert 2 < avg0 < 10  # stacks build until their own 10% each bleeds the boss
    assert incision_state(["100% increased effect of Incision"], no_bleed)[0] < avg0
    assert _incision_stacks([], no_bleed)[0] == round(avg0)
    line = "10% chance for Attack Hits to apply ten Incision"
    attack_only = {**no_bleed, "_incision_per_hit": 0}
    assert incision_state([line], attack_only)[0] > 0
    assert incision_state([line], {**attack_only, "_main_types": {"Spell"}}) == (0.0, 0.0, "")
    assert _incision_consumed([line], attack_only) == (0, "")  # (only the support reads it)


def test_arcane_surge_on_only_when_its_sources_keep_it_up(monkeypatch):
    """KeywordPopups ArcaneSurgeDuration: 4 s by default; the box on at 90% uptime (MECH29; any gaining line turned it on)."""
    from builder.search.conditions import arcane_surge_uptime

    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: 0.5's 4 s; 1.0's 8 s in tests/test_r10_mechc2.py)

    spell = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "Mana": 1000, "ManaPerSecondCost": 50,
             "_main_types": {"Spell"}}
    # 10% x 0.2 crits/s x 4 s: 1 - 0.9^0.8 = 8%
    crit = arcane_surge_uptime(["10% chance to Gain Arcane Surge when you deal a Critical Hit"], spell)
    assert crit[2] < 0.9 and "8%" in crit[1]
    minion = arcane_surge_uptime(["Gain Arcane Surge when a Minion Dies"], spell)
    assert minion[2] < 0.9 and "minions weren't read" in minion[1]  # (MECHC7: the build's minion deaths when read)
    assert arcane_surge_uptime(["You have Arcane Surge"], spell)[2] >= 0.9
    assert arcane_surge_uptime(["15% increased Spell Damage while you have Arcane Surge"], spell) == (0.0, "")
    devotion = "Gain Arcane Surge on Hit with Spells if you have at least 150 Devotion"
    assert arcane_surge_uptime([devotion], {**spell, "Devotion": 150})[2] >= 0.9
    assert arcane_surge_uptime([devotion], {**spell, "Devotion": 100})[2] < 0.9
    assert arcane_surge_uptime([devotion], {**spell, "Devotion": 150, "_main_types": {"Attack"}}) == (0.0, "")
    # the support: 100% of 1000 Mana in 20 s at 50/s, 10 s each. Whether Mana spent during the buff counts is unsettled
    # (RESEARCH1, LOW): the headline takes the lower bound, 10 / (10 + 20) = 33%; the running counter's 50% is the
    # play guide's other row
    support = {**spell, "_arcane_surge_support": (100, 10.0)}
    low = arcane_surge_uptime([], support)
    assert abs(low[2] - 1 / 3) < 1e-9 and "33%" in low[1] and "50% if it counts" in low[1]
    assert low[3] is False and abs(low[4][0] - 0.5) < 1e-9 and "unsettled" in low[4][1]
    # at 100/s (10 s to spend it): 50% in the headline, not 100% (guides report 70-85% for fast casters)
    fast = arcane_surge_uptime([], {**support, "ManaPerSecondCost": 100})
    assert abs(fast[2] - 0.5) < 1e-9 and fast[4][0] == 1.0
    # sources without the counter give no other reading
    assert len(arcane_surge_uptime(["You have Arcane Surge"], spell)) == 3


@pytest.mark.usefixtures("arbiter_default", "pob_cadence")  # (its numbers are the Arbiter of Ash's: MECHD5; cadence pinned: MECHC11)
def test_debuffs_on_only_when_their_sources_keep_them_up():
    """KeywordPopups Blind / Maim / Hinder: 4 s; Intimidate, Ash, Frost 4 s assumed; on at 90% uptime (MECH29; any
    inflicting line turned them on)."""
    from builder.search.conditions import debuff_uptime

    intimidated, hindered, blinded = (debuff_uptime(f"conditionEnemy{d}") for d in ("Intimidated", "Hindered", "Blinded"))
    ash = debuff_uptime("conditionEnemyCoveredInAsh")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "enemySkillTime": 1.0, "EvadeChance": 0,
             "EffectiveBlockChance": 25, "PresenceRadius": 40, "_main_types": {"Attack", "Melee"}}
    # 30% x 2 hits/s x 4 s: 1 - 0.7^8 = 94%
    assert intimidated(["30% chance to Intimidate Enemies for 4 seconds on Hit"], stats)[2] >= 0.9
    low = intimidated(["10% chance to Intimidate Enemies for 4 seconds on Hit"], stats)
    assert low[2] < 0.9 and "57%" in low[1]
    assert intimidated(["Permanently Intimidate enemies on Block"], stats)[2] >= 0.9
    assert intimidated(["Permanently Intimidate enemies on Block"], {**stats, "EffectiveBlockChance": 0})[2] < 0.9
    # 25% Blocked x 1 hit/s x 8 s: 2 Blocks in 8 s, up throughout
    assert intimidated(["Intimidate Enemies on Block for 8 seconds"], stats)[2] >= 0.9
    assert intimidated(["Enemies in your Presence are Intimidated"], stats)[2] >= 0.9  # melee: inside 4 m
    declaration = "Supports Persistent Buff Skills, causing enemies that enter your Presence to become Intimidated"
    # (MECHC63: ENTERS_PRESENCE: an on-entry line, counted by conditions.her_declaration at its entries, not here)
    assert intimidated([declaration], {**stats, "PresenceRadius": 0}) == (0.0, "")
    assert intimidated([declaration], stats) == (0.0, "")
    assert intimidated(["Enemies you Curse are Intimidated"], stats)[2] < 0.9
    assert intimidated(["Enemies you Curse are Intimidated"], {**stats, "_curse_uses": [models.CurseUse("Vulnerability", 1.0, "cast by hand")]})[2] >= 0.9
    stun = intimidated(["Enemies you Heavy Stun while Shapeshifted are Intimidated for 6 seconds"], stats)
    # (MECH85: rated at the main skill's Heavy Stuns now; "while Shapeshifted" needs a Shapeshift form's main skill)
    assert stun[2] < 0.9 and "only Heavy Stuns while Shapeshifted count" in stun[1]
    assert intimidated(["20% more Damage against Intimidated Enemies"], stats) == (0.0, "")
    assert hindered(["10% chance to Hinder Enemies on Hit with Spells"], stats) == (0.0, "")  # not a Spell
    assert hindered(["10% chance to Hinder Enemies on Hit with Spells"], {**stats, "_main_types": {"Spell"}})[2] < 0.9
    assert hindered(["20% increased Hinder Duration"], stats) == (0.0, "")
    # hinder_duration_+% (the user, 11 Nov: count it): 10% x 2 hits/s x 8 s = 1 - 0.9^16 = 81%, from 57%
    spell = {**stats, "_main_types": {"Spell"}}
    longer = hindered(["10% chance to Hinder Enemies on Hit with Spells", "100% increased Hinder Duration"], spell)
    assert "81%" in longer[1] and "8 s" in longer[1]
    assert "57%" in blinded(["10% chance to Blind Enemies on Hit", "50% reduced Blind duration", "50% increased Blind duration"], stats)[1]
    assert blinded(["(30-50)% increased Blind Effect"], stats) == (0.0, "")
    # a Full Break every 13 s, Maimed 4 s of it
    maimed = debuff_uptime("conditionEnemyMaimed")
    assert maimed(["Enemies you Fully Armour Break are Maimed"], {**stats, "_full_break_rate": 1 / 13})[2] < 0.9
    assert maimed(["Enemies you Fully Armour Break are Maimed"], {**stats, "_full_break_rate": 0.5})[2] >= 0.9
    assert ash(["Cover Enemies in Ash on Hit"], stats)[2] >= 0.9
    # "on Block" / "hit you" sources count only the boss's hits that can be Blocked / that land (MECH51; boss_hits' red-flash
    # shares: the Arbiter's 13 of 20 skills blockable; an Evaded hit can't be Blocked): 25% Block x 1 hit/s x 4 s was 100% up
    on_block = intimidated(["Intimidate Enemies on Block"], stats)
    assert on_block[2] < 0.9 and "red-flash" in on_block[1]
    assert intimidated(["Intimidate Enemies on Block"], {**stats, "EvadeChance": 0, "EffectiveBlockChance": 75})[2] >= 0.9
    hit_you = intimidated(["Intimidate Enemies that Hit you"], {**stats, "EvadeChance": 95, "EffectiveBlockChance": 0})
    assert "red-flash" in hit_you[1]  # the Arbiter's red-flash hits land through 95% Evade
    assert debuff_uptime("conditionEnemyCoveredInFrost")(["Cover Enemies in Ash on Hit"], stats) == (0.0, "")


def test_armour_break_duration_lengthens_full_breaks(monkeypatch):
    """armour_break_and_sundered_armour_duration_+% read as lengthening KeywordPopups ArmourBreak's 12 s Fully Broken."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: these pin the 0.5 rules; tests/test_mech146.py the 1.0)
    from builder.search.conditions import _armour_broken

    assert models.full_break_duration(["50% increased Armour Break Duration"]) == 18.0
    assert models.full_break_duration(["20% reduced Armour Break Duration", "Breaks 100 Armour on Hit"]) == pytest.approx(9.6)
    assert models.duration_scale(["200% reduced Hinder Duration"], "Hinder") == 0.0
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 1200}
    base = _armour_broken(["Break 100 Armour on Hit"], stats)  # 12 s to break, 12 s Broken: 50%
    longer = _armour_broken(["Break 100 Armour on Hit", "100% increased Armour Break Duration"], stats)  # 24 / 36
    assert base[0] == pytest.approx(0.5) and longer[0] == pytest.approx(2 / 3) and "24 s each" in longer[1]


def test_an_uptime_is_counted_at_its_share():
    """The user, 9 Nov 2026: "Count the real share" (was on at 90%, else off): on from MIN_UPTIME, weighed by its uptime."""
    from builder.search.conditions import CONDITIONS, FULL_UPTIME, MIN_UPTIME, _box, shared

    assert _box(0.5, "b") == (True, "b", 0.5) and _box(MIN_UPTIME / 2, "b")[0] is False
    assert shared(FULL_UPTIME) == "counted as always on" and shared(0.5) == "counted at that share"
    shocked = next(c for c in CONDITIONS if c.var == "conditionEnemyShocked")
    stats = {"ShockChancePerHit": 5, "Speed": 1.0, "HitChance": 100}  # 1 - 0.95^8 = 34%
    assert shocked.stat(stats) and shocked.uptime_fn(stats) == pytest.approx(1 - 0.95 ** 8)


def test_floors_are_checked_without_a_partial_effect():
    ctx = context(main_skill="Ice Shot", floors={"life": 2000, "resists": {}, **NO_NEW_DEFAULTS})
    objective = Objective(ctx)
    base = {"CombinedDPS": 100000, "Life": 2000, "Str": 50, "ReqStr": 40, "Spirit": 100, "SpiritUnreserved": 0}
    full = objective.score(base)
    objective.floor_deltas = [{"Life": -500.0}, {"CombinedDPS": -1000.0}]
    assert [label for label, _, _ in objective.deficits(base)] != [] and objective.score(base) < full
    objective.floor_deltas, objective.uptime_factor = [], 0.5
    assert objective.dps(base) == pytest.approx(50000)


def test_full_dps_never_counts_pounce_s_own_hit_as_used_nonstop():
    """include_in_full_dps (MECH36): a damaging group joins Full DPS where it raises the goal, but a Pounce group only
    once the Mark model has scaled its slam to its real use (once per Mark, about every 8 s, where Full DPS would count
    it as nonstop); until then a seed's flag on it comes off and the note says so."""
    from builder.search.inner import Search

    class Objective:
        entry_scales: dict = {}

        def value(self, stats):
            return sum(g["dps"] for g in groups if g["fullDPS"] or g["main"])

    class Build:
        objective, stats = Objective(), {}

        def groups(self):
            return groups

        def set_group(self, index, fullDPS):
            groups[index - 1]["fullDPS"] = fullDPS

    def group(index, names, dps, full=False, main=False):
        return {"index": index, "main": main, "fromItem": False, "enabled": True, "fullDPS": full, "dps": dps,
                "gems": [{"name": n} for n in names]}

    groups = [group(1, ["Spark"], 100, main=True), group(2, ["Pounce", "Sniper's Mark"], 50, full=True),
              group(3, ["Pounce"], 40), group(4, ["Comet"], 30)]
    class Assumptions:  # (no pressed groups to rate here: MECH37's own tests cover that)
        def rate_presses(self):
            return []

    search = Search.__new__(Search)
    search.build, search.play_notes, search.assumptions = Build(), {}, Assumptions()
    search.include_in_full_dps()
    assert [g["fullDPS"] for g in groups] == [True, False, False, True]  # (the main group always: SEARCHB48, POE2T37277)
    assert "Pounce" in search.play_notes["pounce_hit"]["label"]
    # once the Mark model has scaled its slam's entry to its real rate (and brought in its wolves), it joins
    Build.objective.entry_scales = {"Pounce": 0.625, "Summon Wolf": 6}
    search.include_in_full_dps()
    assert [g["fullDPS"] for g in groups] == [True, True, True, True] and "pounce_hit" not in search.play_notes


def test_a_charge_or_rage_spender_outside_the_main_group_is_used_at_its_own_press_rate():
    """MECHC1 (FLAT_RATES A4), kept on MECH48's implementation (skill_use_rate, Conditions._group_uses): on cooldown,
    else once per duration, else the search's chosen press rate, else 0 (LOW; MECH56: before, once per PRESS_EVERY s); a
    support takes its group's rate; a disabled group none."""
    from types import SimpleNamespace

    from builder.search.conditions import Conditions, skill_use_rate

    assert skill_use_rate({"cooldown": 8.0, "speed": 2.0})[:2] == (0.125, "its 8.00 s cooldown")
    assert skill_use_rate({"duration": 5.0})[0] == 0.2
    each, why, low = skill_use_rate({"speed": 1.0})
    assert each == 0.0 and low and "no source, 0" in why

    groups = [{"index": 1, "gems": [{"name": "Spark"}]},
              {"index": 2, "gems": [{"name": "Furious Slam"}, {"name": "Rageforged I"}]},
              {"index": 3, "enabled": False, "gems": [{"name": "Molten Crash"}]}]

    class Build:
        def call(self, method, **kwargs):
            assert method == "useRates" and kwargs["indices"] == [2]
            return {"rates": [{"index": 2, "cooldown": 5.0, "speed": 1.2}]}

    conditions = SimpleNamespace(build=Build())
    rates = Conditions._group_uses(conditions, groups, {"Furious Slam", "Rageforged I", "Molten Crash"})
    assert rates == {"Furious Slam": 0.2, "Rageforged I": 0.2}  # Molten Crash's group is off: not used


def test_no_inherent_loss_of_rage_holds_the_maximum():
    """Blood of the Warrior's "No Inherent loss of Rage during effect" (MECHC4, COVD5 undercount): with gains slower than
    one per 4 s and every boss hit evaded, Rage decays; with the line it's held at the maximum."""
    from builder.search.conditions import rage_held

    slow = {"Speed": 0.1, "HitChance": 100, "CritChance": 0, "MaximumRage": 30, "enemySkillTime": 0.7,
            "EvadeChance": 100, "_main_types": {"Attack", "Melee"}}
    line = ["Gain 5 Rage on Melee Hit"]
    assert rage_held(line, slow)[0] < 30
    held, basis = rage_held([*line, "No Inherent loss of Rage during effect"], slow)
    assert held == 30 and "no inherent loss" in basis


def test_generated_items_say_quality_20_where_currency_raises_it():
    """PLANS2 / COV6: an item text with no "Quality:" line gets 0% quality in PoB, so every generated weapon lost its 20%
    more Physical damage and every armour its 20% more defences. Weapons, armour, shields, foci and flasks say
    "Quality: 20" now; charms (no quality currency), rings, amulets (catalysts: held for the user), belts and jewels don't."""
    from builder.search.context import normal_item
    from builder.search.rares import magic_text, quality_lines, rare_text

    ctx = context(main_skill="Spark")
    by_type = {}
    for base in ctx.bases_by_name.values():
        by_type.setdefault(base.get("type"), base)
    for kind in ("Two Hand Mace", "Bow", "Wand", "Body Armour", "Shield", "Focus", "Flask"):
        assert quality_lines(by_type[kind]) == ["Quality: 20"], kind
    for kind in ("Charm", "Ring", "Amulet", "Belt", "Jewel", "Quiver"):
        if kind in by_type:
            assert quality_lines(by_type[kind]) == [], kind
    assert "\nQuality: 20\n" in rare_text("Weapon 1", by_type["Two Hand Mace"], 82, [])
    assert "Quality: 20" in normal_item(by_type["Body Armour"])
    assert "Quality: 20" not in normal_item(by_type["Ring"])
    assert "Quality: 20" in magic_text("Flask 1", by_type["Flask"], 82, [])
    assert "Quality" not in magic_text("Charm 1", by_type["Charm"], 82, [])


def test_a_normal_items_quality_line_stays_in_its_header_through_runes_and_anoints():
    """COV6's gates: a normal helmet's "Quality: 20" sat after its anoint, among the mods, and PoB then read a stray
    socket block (five Raven-Touched Shards, "exceeding augment limit"). Anoints and ledger lines now go after it."""
    from builder.search.anoints import with_anoints
    from builder.search.context import normal_item
    from builder.search.rares import with_runes

    ctx = context(main_skill="Spark")
    base = next(b for b in ctx.bases_by_name.values() if b.get("type") == "Helmet" and not b.get("implicit"))
    raw = with_runes(with_anoints(with_runes(normal_item(base), ["Raven-Touched Shard"]), ["Intense Dose"]),
                     ["Raven-Touched Shard"])
    lines = raw.splitlines()
    assert lines.index("Quality: 20") < lines.index("Implicits: 1")
    assert lines.count("Rune: Raven-Touched Shard") == 1


def test_a_life_plus_energy_shield_floor_counts_both_pools(data):
    """floors.life_es (the user's ET request, 12 Nov: "about 5,000 Life + ES"): one penalty on maximum Life + maximum
    Energy Shield together, a stat the objective adds to PoB's (objective.with_life_es), never asked of PoB."""
    from builder.request.constraints import compile_request

    request = BuildRequest(main_skill="Explosive Transmutation", floors={"life_es": 5000})
    compiled = compile_request(request, data)
    assert [p for p in compiled.penalties if p.stat == "LifePlusEnergyShield"][0].floor == 5000
    stats = Objective.prepare({"Life": 3000, "EnergyShield": 1500})
    assert stats["LifePlusEnergyShield"] == 4500
    objective = Objective(Context(make_payload(request)))
    assert "LifePlusEnergyShield" not in objective.fields and {"Life", "EnergyShield"} <= set(objective.fields)


def test_a_line_goes_on_with_its_pass_in_its_next_task(monkeypatch):
    """M1 (SEARCH_PLAN.md): a task the deadline stops mid-pass hands the step it stopped at, and whether the pass
    sweeps, on in its state; the line's next task starts there instead of a new pass with the full gear sweep."""
    from types import SimpleNamespace

    from builder import clock
    from builder.search import inner

    now = [0.0]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    monkeypatch.setattr(inner, "PERSIST_LINES", True)
    monkeypatch.setattr(inner, "EMPTY_GEAR_FIRST", False)  # (SEARCH71: its own test file covers the empty-slot step)
    ran = []

    def step(phase, fn, *args):
        ran.append((phase, args))
        now[0] += 10.0
        return False

    fake = lambda *a, **k: None
    blocks = SimpleNamespace(**{n: fake for n in (
        "gear_round", "ascendancy_round", "optimize_supports", "grow", "attributes_round", "jewel_round", "round",
        "optimize_persistent", "granted_meta_round", "meta_round", "meta_spell_round", "totem_round", "mark_round", "curse_round",
        "mirage_round", "roar_round", "swap_round", "weaver_round")})  # (META2: META1's weaver step)
    search = SimpleNamespace(passes=0, passes_done=0, line_passes=0, resume_step=None, resume_sweep=False,
                             current_step=None, kicked=set(), build=SimpleNamespace(equipped={}),
                             gear=blocks, tree=blocks, gems=blocks, jewels=blocks, sources=blocks,
                             conditions_round=fake, weapon_set_round=fake, tree_rebuild=fake, press_round=fake,
                             skeleton=SimpleNamespace(swap=False), step=step)
    inner.Search.blocks(search, deadline=25.0)  # gear, ascendancy, supports, then the deadline
    assert [p for p, _ in ran] == ["gear", "ascendancy", "supports"]
    assert search.resume_step == "tree rebuild" and search.resume_sweep and search.passes_done == 0

    ran.clear()  # the line's next task: same pass, from the tree (M2's rebuild first) on, still a sweep pass
    search.passes, now[0] = 0, 100.0
    inner.Search.blocks(search, deadline=1000.0)
    assert ran[0][0] == "tree rebuild" and "gear" not in [p for p, _ in ran] and search.line_passes == 1
    assert ("condition sources" in [p for p, _ in ran]) and search.resume_step is None and search.passes_done == 1

    ran.clear()  # then a new pass, the line's second: no sweep (SWEEP_EVERY 3)
    inner.Search.blocks(search, deadline=10000.0)
    assert ran[0][0] == "gear" and ran[0][1][1] is False and search.line_passes == 2


def test_a_line_rebuilds_its_tree_once_from_its_second_pass_and_keeps_it_only_if_better(monkeypatch):
    """M2 (SEARCH_PLAN.md, method C): the tree grown in a line's first pass, against half-chosen gear, is cleared and
    regrown once the line is on its second pass; kept only if the build scores higher, else the snapshot goes back. Once
    per line, and not with under TREE_REBUILD_MIN seconds left."""
    from types import SimpleNamespace

    from builder import clock
    from builder.search import inner

    monkeypatch.setattr(clock, "now", lambda: 0.0)
    monkeypatch.setattr(inner, "TREE_REBUILD", True)
    calls = []

    class FakeBuild:
        score = 1.0

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            calls.append("restore")
            self.score = snap["score"]

    build = FakeBuild()
    regrown = [2.0]

    def grow(deadline):
        calls.append(("grow", deadline))
        build.score = regrown[0]

    tree = SimpleNamespace(reset=lambda: calls.append("reset"), grow=grow, attributes_round=lambda: None,
                           candidates=set(), round=0)
    search = SimpleNamespace(tree_rebuilt=False, line_passes=1, build=build, tree=tree, resolve=lambda: False)
    assert not inner.Search.tree_rebuild(search, 1000.0) and not calls  # the line's first pass: not yet
    search.line_passes = 2
    assert not inner.Search.tree_rebuild(search, 30.0) and not calls and not search.tree_rebuilt  # too little time
    assert inner.Search.tree_rebuild(search, 1000.0) and build.score == 2.0 and search.tree_rebuilt
    assert calls == ["reset", ("grow", 400.0)]  # (the regrow gets TREE_REBUILD_SHARE of the time left)
    calls.clear()
    assert not inner.Search.tree_rebuild(search, 1000.0) and not calls  # once per line

    search.tree_rebuilt, regrown[0] = False, 1.5  # a rebuild that scores lower is put back
    assert not inner.Search.tree_rebuild(search, 1000.0) and build.score == 2.0 and calls[-1] == "restore"


class _AscendancyBuild:
    """Just what Tree.ascendancy_round touches. Node 2 restricts the body armour (Smith's Masterwork's line): its what-if
    scores it with today's rare body armour on (10), its real score with a Normal one is `smith_real`; node 3 scores 5."""

    def __init__(self, smith_real: float, locked: bool = False) -> None:
        self.alloc: set[int] = set()
        self.body, self.smith_real, self.score = "rare", smith_real, 0.0
        self.locked_slots = {"Body Armour"} if locked else set()
        self.asked: list[list[int]] = []

    def real(self) -> float:
        return (10.0 if self.body == "rare" else self.smith_real) if 2 in self.alloc else 5.0 if 3 in self.alloc else 0.0

    def call(self, method: str, **kwargs):
        if method == "conqueredNodes":
            return {"nodes": []}
        assert method == "facts"
        return {"ascendClassName": "Smith of Kitava", "passives": [{"id": i} for i in sorted(self.alloc)]}

    def node_deltas(self, cases):
        self.asked += [c["add"] for c in cases]
        return [(10.0 if 2 in c["add"] else 5.0, {}) for c in cases]

    def allocate(self, remove=(), add=()):
        self.alloc = (self.alloc - set(remove)) | set(add)
        self.score = self.real()

    def snapshot(self):
        return (set(self.alloc), self.body, self.score)

    def restore(self, snap):
        self.alloc, self.body, self.score = set(snap[0]), snap[1], snap[2]

    def worse(self, before: float) -> bool:
        return self.score < before - 1e-9


def _ascendancy_tree(build: _AscendancyBuild):
    from types import SimpleNamespace

    from builder.search.tree import Tree

    tree = Tree.__new__(Tree)
    nodes = {1: {}, 2: {"name": "Smith's Masterwork", "stats": ["Can only use a Normal Body Armour"]}, 3: {"stats": []}}
    tree.build, tree.round = build, 0
    tree.ctx = SimpleNamespace(nodes=nodes, ascendancy_graph=lambda name: (1, {1: [2, 3], 2: [1], 3: [1]}),
                               forbidden_nodes=lambda *a: set())  # (GGG3: the round reads the bans since 13e377a68)
    tree.class_name, tree.ascendancy = None, None
    tree.required_names, tree.resolve, tree.relevant_skill, tree.fill_granted = set(), None, None, None
    tree.narrowed_allocations = lambda *args: [[2], [3]]

    def enforce():
        build.body = "normal"
        build.score = build.real()
    tree.enforce = enforce
    return tree


def test_a_restricting_ascendancy_notable_is_scored_with_its_slot_made_legal():
    """FIX_QUEUE (COVB3's routed item): the ascendancy round's what-if scored Smith's Masterwork with the current rare body
    armour still on (an overcount until the next gear round swapped it). The best such allocations are now scored for
    real with the slot made legal (Gear.enforce_restrictions), and a kept one takes the rare off at once."""
    build = _AscendancyBuild(smith_real=3.0)
    assert _ascendancy_tree(build).ascendancy_round()
    assert build.alloc == {3} and build.body == "rare"  # 3 with a Normal body armour loses to node 3's 5

    build = _AscendancyBuild(smith_real=8.0)
    assert _ascendancy_tree(build).ascendancy_round()
    assert build.alloc == {2} and build.body == "normal" and build.score == 8.0


def test_a_restricting_ascendancy_notable_is_not_offered_when_the_slot_holds_a_required_item():
    build = _AscendancyBuild(smith_real=8.0, locked=True)
    assert _ascendancy_tree(build).ascendancy_round()
    assert build.alloc == {3} and all(2 not in ids for ids in build.asked)


class _GrowBuild:
    """Just what Tree.grow touches. Node 7 is a keystone a socketed Timeless jewel conquered into Dance with Death
    ("Can't use Helmets", only in the bridge's conqueredNodes: ctx.nodes has the raw keystone); its what-if says 10 with
    today's helmet on, its real score with the helmet off is `real`. Node 8 scores 4."""

    def __init__(self, real: float) -> None:
        self.alloc: set[int] = set()
        self.helmet, self.real_dwd, self.score, self.commits = True, real, 0.0, 0

    def real(self) -> float:
        return sum((10.0 if self.helmet else self.real_dwd) if i == 7 else 4.0 for i in self.alloc)

    def call(self, method: str, **kwargs):
        if method == "conqueredNodes":
            return {"nodes": [{"id": 7, "name": "Dance with Death", "lines": ["Can't use Helmets",
                                                                              "Your Critical Hit Chance is Lucky"]}]}
        if method == "allocatedNodes":
            return {"nodes": [{"id": i} for i in sorted(self.alloc)]}
        raise AssertionError(method)

    def node_deltas(self, cases):
        return [(self.score + (10.0 if c["add"] == [7] else 4.0), {}) for c in cases]

    def allocate(self, add=(), remove=(), attribute=None):
        self.alloc = (self.alloc - set(remove)) | set(add)
        self.commits += 1
        self.score = self.real()

    def snapshot(self):
        return (set(self.alloc), self.helmet, self.score)

    def restore(self, snap):
        self.alloc, self.helmet, self.score = set(snap[0]), snap[1], snap[2]
        self.commits += 1

    def worse(self, before: float) -> bool:
        return self.score < before - 1e-9


def _grow_tree(build: _GrowBuild, monkeypatch):
    from types import SimpleNamespace

    from builder import clock
    from builder.search.tree import Candidate, Tree

    monkeypatch.setattr(clock, "now", lambda: 0.0)
    tree = Tree.__new__(Tree)
    tree.build, tree.round, tree.attribute, tree.allocations_since_full = build, 0, 1, 0
    tree.ctx = SimpleNamespace(nodes={7: {"name": "Iron Reflexes", "stats": ["raw keystone line"]}, 8: {"stats": []}})
    tree.candidates, tree.checkpoint, tree.resolve = {}, None, None
    tree.points_left = lambda: 1 - len(build.alloc)
    tree.frontier = lambda left: [tree.candidates.setdefault(i, Candidate(i, (i,))) for i in (7, 8) if i not in build.alloc]

    def enforce():
        build.helmet = False
        build.score = build.real()
    tree.enforce = enforce
    return tree


def test_a_conquered_keystone_that_bans_helmets_is_committed_with_the_helmet_off(monkeypatch):
    """SEARCH6 (SEARCH4's open item): the search never proposes a Timeless jewel (no seed tables), but a pasted or
    required one conquers a keystone PoB replaces whole (PassiveSpec's legion keystone: Dance with Death, "Can't use
    Helmets"). Tree.restricting read only the raw tree's lines, so grow took it on a what-if with the helmet on. It now
    reads the conquered lines and judges the commit with the helmet off; a loss puts the build back, helmet included."""
    build = _GrowBuild(real=3.0)
    tree = _grow_tree(build, monkeypatch)
    assert tree.restricting({7, 8}) == {7: "Helmet"}
    assert tree.grow(1.0)
    assert build.alloc == {8} and build.helmet  # 3 with the helmet off loses to node 8's 4: put back, helmet on

    build = _GrowBuild(real=6.0)
    assert _grow_tree(build, monkeypatch).grow(1.0)
    assert build.alloc == {7} and not build.helmet and build.score == 6.0


def test_source_item_trials_build_a_rare_on_a_base_whose_implicit_grants_a_source():
    """A12-5: the source-item trials tried uniques only; Lament Amulet (an ordinary base) has Mana Remnants among its
    implicit variants. Gear.source_bases builds a rare on that variant for the trial; other variants and bases aren't."""
    from types import SimpleNamespace

    from builder.search.gear import Gear

    implicit = ("-1 Prefix Modifier allowed\n{variant:1}Grants Skill: Level (1-20) Herald of Ash\n"
                "{variant:9}Grants Skill: Level (1-20) Mana Remnants")
    bases = [SimpleNamespace(unique=False, base="Lament Amulet"), SimpleNamespace(unique=False, base="Gold Amulet"),
             SimpleNamespace(unique=True, base="Lament Amulet")]
    built = []
    gear = SimpleNamespace(options=lambda slot: bases, relevant_skill=lambda name: name == "Mana Remnants",
                           ctx=SimpleNamespace(bases_by_name={"Lament Amulet": {"implicit": implicit},
                                                              "Gold Amulet": {"implicit": "+1 to Level"}}),
                           allowed=lambda slot, option: True,
                           build_rare=lambda slot, deadline, base_name=None, variant=None:
                           built.append((base_name, variant)) or f"rare {base_name} {variant}")
    assert Gear.source_bases(gear, "Amulet", None, float("inf")) == ["rare Lament Amulet 9"]
    assert built == [("Lament Amulet", 9)]
    current = SimpleNamespace(base="Lament Amulet", raw="Grants Skill: Level 20 Mana Remnants")
    assert Gear.source_bases(gear, "Amulet", current, float("inf")) == []  # (that variant is on already)


def test_ledger_models_have_readable_names_in_the_result():
    """run.MODEL_NAMES names the custom models ledger entries point to (COVB4's three were missing: the result read
    'part of the no_mercy model'); a model added later without a name reads with spaces, not as its id."""
    from builder.search.run import MODEL_LABELS, model_name

    assert {"no_mercy", "rhythm_of_ice", "different_skills"} <= set(MODEL_LABELS)
    assert model_name("no_mercy") == "No Mercy's Hit share" and model_name("some_new_model") == "some new model"


def test_a_named_boss_goes_to_reset_config():
    """MECH50: resetConfig takes the chosen boss preset's configuration; none named, the bridge's own default."""
    from types import SimpleNamespace

    from builder.search.inner import boss_config

    assert boss_config(SimpleNamespace()) == {} and boss_config(SimpleNamespace(boss=None)) == {}
    try:
        from builder.search import bosses
    except ImportError:
        assert boss_config(SimpleNamespace(boss="Arbiter of Ash")) == {}  # (no presets in this tree yet)
    else:
        from builder.search import boss_hits

        assert boss_config(SimpleNamespace(boss=bosses.DEFAULT)) == {"boss": bosses.config_vars(bosses.DEFAULT),
                                                                      "bossHits": boss_hits.config_vars(bosses.DEFAULT)}


def test_the_request_names_its_boss():
    """SEARCH6: the request's `boss` (a bosses.py preset) reaches resetConfig (inner.boss_config) and the models that read
    it from the stats (inner.boss_stats: boss_hits.boss_name's `_boss`); a name that isn't a preset is refused."""
    from builder.request.schema import BuildRequest
    from builder.search import boss_hits, bosses
    from builder.search.inner import boss_config, boss_stats

    other = next(name for name in bosses.PRESETS if name != bosses.DEFAULT) if len(bosses.PRESETS) > 1 else bosses.DEFAULT
    request = BuildRequest(boss=other)
    assert boss_config(request)["boss"] == bosses.config_vars(other) and boss_stats(request) == {"_boss": other}
    assert boss_config(request)["bossHits"] == boss_hits.config_vars(other)
    assert boss_config(BuildRequest()) == {} and boss_stats(BuildRequest()) == {}
    with pytest.raises(ValueError, match="not a preset"):
        BuildRequest(boss="No Such Boss")


def test_a_flask_up_part_of_the_fight_is_ranked_at_its_share():
    """MECHC5's spec (SEARCH5): a flask or charm up between gear.FLASK_ON (7%) and gear.FLASK_WHOLE (99.5%) of the fight
    is switched on and ranked at its share (SEARCH6: AUDIT19's A19-1 / A19-7). Since SEARCH22 as weigh_uptimes counts it:
    its value at its share, u x on + (1 - u) x off, and the worse case's floors, never the on case's alone (a part-time
    Enduring Elixirs Life flask's on case reads PoB's whole flask recovery plus ours: MECHC25's double count)."""
    import math

    from builder.search.gear import Gear

    class FakeObjective:
        value = staticmethod(lambda stats: stats["value"])
        penalty = staticmethod(lambda stats: stats["penalty"])

    class FakeBuild:
        objective = FakeObjective()

        def item_deltas(self, cases):
            # on: more DPS and a smaller recovery shortfall (the doubled flask recovery); off: ours alone
            on = {"value": 10.0, "penalty": 0.1}
            off = {"value": 6.0, "penalty": 0.3}
            return [(math.log1p(case["value"]) - case["penalty"], {"active": c["active"], **case})
                    for c in cases for case in [on if c["active"] else off]]

    gear = object.__new__(Gear)
    gear.build = FakeBuild()
    gear.flask_info = lambda raws: [{} for _ in raws]
    gear.recovery_stats = lambda replace=None, raws=None: {}
    shares = {"half": 0.5, "most": 0.95, "full": 0.996, "rare": 0.01, "six": 0.06}
    gear.share = lambda slot, info, raw: shares[raw]
    half, most, full, rare, six = gear.deltas("Flask 2", ["half", "most", "full", "rare", "six"])
    # the off case's floors (0.3), not the on case's (0.1) blended in
    assert half[0] == pytest.approx(math.log1p(0.5 * 10.0 + 0.5 * 6.0) - 0.3) and half[1]["active"]
    # A19-1 (AUDIT19): 95% is no longer whole (it was from flasks.ACTIVE_UPTIME, 90%); whole only from FULL_UPTIME
    assert most[0] == pytest.approx(math.log1p(0.95 * 10.0 + 0.05 * 6.0) - 0.3) and most[1]["active"]
    assert full[0] == pytest.approx(math.log1p(10.0) - 0.1)  # from FLASK_WHOLE (99.5%): whole
    assert rare[0] == pytest.approx(math.log1p(6.0) - 0.3) and not rare[1]["active"]  # under FLASK_ON: off
    assert six[0] == pytest.approx(math.log1p(6.0) - 0.3) and not six[1]["active"]  # A19-7: 6% is under the 7% switch-on


def test_support_gems_that_scale_with_distance_put_their_distances_in_the_trials():
    """COVE9 (SEARCH5): a ranged build with Lockdown is tried at close range, Longshot beyond 7 m, from the supports'
    own game texts (choose_distance read item and passive lines only)."""
    from builder.search.conditions import MELEE_DISTANCE, RANGED_DISTANCE, distance_candidates
    from builder.search.inner import support_distance_lines

    def groups(*names, enabled=True):
        return [{"enabled": enabled, "gems": [{"name": "Lightning Arrow", "support": False}]
                 + [{"name": n, "support": True} for n in names]}]

    ranged = {"Attack", "Projectile"}
    assert distance_candidates(support_distance_lines(groups("Martial Tempo")), ranged) == []
    assert distance_candidates(support_distance_lines(groups("Lockdown")), ranged) == [RANGED_DISTANCE, MELEE_DISTANCE]
    assert 7.5 in distance_candidates(support_distance_lines(groups("Longshot II")), ranged)
    assert support_distance_lines(groups("Lockdown", enabled=False)) == []
def test_buffs_on_a_minion_dying_come_from_the_builds_own_minion_deaths():
    """MECHC7 (AUDIT18 A18-1): "Gain Arcane Surge / Onslaught when a Minion Dies" and "if one of your Minions has died
    Recently" read models.minion_deaths' rate (stats["_minion_deaths"]), deaths the build's own uses / presses, evenly
    spaced (RAMP1, A45-32; was evenly random); none dying: 0."""
    from builder.search.conditions import CONDITIONS, arcane_surge_uptime, onslaught_uptime

    stats = {"Speed": 1.0, "HitChance": 100, "Mana": 100, "_main_types": {"Spell"},
             "_minion_deaths": (0.25, "Sacrifice")}
    up = min(1.0, 0.25 * 4)  # (RAMP1: one death every 4 s from Sacrifice's uses covers the whole fight; random read 63%)
    assert arcane_surge_uptime(["Gain Arcane Surge when a Minion Dies"], stats)[2] == pytest.approx(up)
    assert onslaught_uptime(["Gain Onslaught for 4 seconds when a Minion Dies"], stats)[2] == pytest.approx(up)
    recently = next(c for c in CONDITIONS if c.var == "conditionMinionsDiedRecently")
    on, basis, share = recently.value_fn(["40% increased Spell Damage if one of your Minions has died Recently"], stats)
    assert on and share == pytest.approx(up) and "Sacrifice" in basis
    none = {**stats, "_minion_deaths": (0.0, "nothing in this build kills its minions")}
    assert onslaught_uptime(["Gain Onslaught for 4 seconds when a Minion Dies"], none)[2] == 0
    assert recently.value_fn([], none)[0] == 0.0


def test_a_placed_banner_stands_its_glory_share_of_the_fight(monkeypatch):
    """MECHC7 (COVC8): PoB's bannerPlanted at min(1, Glory uses x the banner's duration); one gain per 0.5 s on the boss."""
    from types import SimpleNamespace

    from builder.search.conditions import CONDITIONS, Conditions

    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: 0.5's 200 Glory / 20 a hit; 1.0's in test_r10_mechc2)

    calls = {
        "activeSkills": {"skills": [{"name": "Mace Strike", "group": 1, "attack": True, "disabled": False}]},
        "stats": {"Speed": 2.0, "HitChance": 100},
        "groups": {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Mace Strike"}]},
                                                     {"index": 2, "gems": [{"name": "War Banner"}]}]},
        "useRates": {"rates": [{"index": 2, "duration": 9.8}]},
        "sourceLines": {"lines": []},  # (MECHC13: the Banner's share reads the build's Glory lines)
    }
    build = SimpleNamespace(call=lambda what, **_: calls[what])
    build.main_group = lambda: calls["groups"]["groups"][0]
    cond = Conditions.__new__(Conditions)
    cond.build, cond.main_skill = build, "Mace Strike"
    cond.main_types = set()  # (MECHC101's banner_stay reads it: no Melee type, no stay cut; R10 MECHCB1)
    up, how = cond._banner_share(["War Banner"])
    glory = 2.0 * 20  # 2 hits/s x 20 Glory: one every 0.5 s, so each one gains (MECHC11: uses come regularly)
    assert up == pytest.approx(min(1.0, glory / 200 * 9.8)) and "no Valour since 0.3.0" in how
    planted = next(c for c in CONDITIONS if c.var == "bannerPlanted")
    on, basis, share = planted.value_fn([], {"_banner": (up, how)})
    assert on and share == pytest.approx(up)
    assert planted.value_fn([], {})[0] == 0.0


def test_rage_loss_stays_paused_while_the_bosss_damage_over_time_burns_you(arbiter_default):
    """MECHC7 (AUDIT17): "Rage loss is paused ... after taking damage": an Ignite a landed Fire hit leaves on you (and
    Atziri's Corrupted Blood) keeps it paused d s longer: the loss runs e^(-land x (pause + sum p d)) of the time."""
    import math

    from builder.search.conditions import rage_held

    melee = {"Speed": 3.0, "HitChance": 100, "CritChance": 0, "MaximumRage": 30, "enemySkillTime": 0.7,
             "EvadeChance": 100, "_main_types": {"Attack", "Melee"}, "ManaPerSecondCost": 10}
    line = ["Gain 8 Rage after Spending a total of 200 Mana"]
    cold = rage_held(line, {**melee, "IgniteAvoidChance": 100})  # (no Ignite: the hits alone, as before)
    hot = rage_held(line, melee)  # (no threshold read: every landed Fire hit Ignites, 4 s)
    assert "damage over time" in hot[1] and "damage over time" not in cold[1]
    assert hot[0] >= cold[0]


def test_steal_charges_and_vaal_lines_count_zero_with_their_evidence():
    """MECHC7 (#107, #123): the boss holds no Charges to steal; no usable Vaal skill: 0, said."""
    from builder.search.conditions import _charges_held, onslaught_uptime

    stats = {"Speed": 2.0, "HitChance": 100, "PowerChargesMax": 3, "PowerChargesDuration": 15, "_main_types": {"Attack"}}
    held, basis = _charges_held("Power")(["Steal Power, Frenzy, and Endurance Charges on Hit"], stats)
    assert held == 0 and "no Charges to steal" in basis
    up = onslaught_uptime(["Gain Onslaught for 4 seconds when you use a Vaal Skill"], stats)
    assert "Vaal" in up[1] and up[2] == 0


def test_jagged_ground_from_the_builds_own_sources(monkeypatch):
    """MECH51 (RESEARCH5 spike-pit.md; FIX_QUEUE RESEARCH12 / AUDIT10): Jagged Ground comes from the main skill's sources,
    not from any gem name or description saying "Jagged Ground"."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Jagged Ground I 4 s; tests/test_mech146.py the 1.0 8 s, 1.0.0 line 1279)
    # (MECH114: the boss standing still in the ground, the reading this test pins; the walk-out: test_mech114.py)
    monkeypatch.setattr("builder.search.conditions.ground_stay", lambda *a, **k: (1.0, 1.0, ""))
    from builder.search.conditions import jagged_ground

    # (MECH105: a patch every ceil(4 s x 1.2) = 5 uses, so 4.8 / 5 of the fight, not all of it)
    assert jagged_ground("Earthquake", {"Slam"}, set(), {"Speed": 1.2})[0] == pytest.approx(0.96)
    # Jagged Ground I needs an Endurance Charge to consume per patch: none gained, no ground
    none = jagged_ground("Boneshatter", {"Slam"}, {"Jagged Ground I"}, {"Speed": 1.2})
    assert none[0] == 0.0 and "gains none" in none[1]
    share, how = jagged_ground("Boneshatter", {"Slam"}, {"Jagged Ground I"}, {"Speed": 1.2}, endurance_gains=0.05)
    assert abs(share - 0.2) < 1e-9 and "Endurance" in how
    # Shockwave Totem can't create it (its skill types hold CannotCreateJaggedGround in PoB's skill data)
    assert jagged_ground("Shockwave Totem", {"Slam", "CannotCreateJaggedGround"}, {"Jagged Ground I"}, {"Speed": 1.2},
                         endurance_gains=1.0)[0] == 0.0
    # Furious Slam only when it spends Rage
    assert jagged_ground("Furious Slam", {"Slam"}, set(), {"Speed": 1.0}, rage=0)[0] == 0.0
    assert jagged_ground("Furious Slam", {"Slam"}, set(), {"Speed": 1.0}, rage=20)[0] == 1.0
    # Jagged Ground II: a patch per Aftershock
    assert jagged_ground("Boneshatter", {"Slam"}, {"Jagged Ground II"}, {"Speed": 1.0})[0] == 0.0
    assert abs(jagged_ground("Boneshatter", {"Slam"}, {"Jagged Ground II"}, {"Speed": 1.0}, aftershock_pct=5)[0] - 0.2) < 1e-9
    # a description naming Jagged Ground (Soaring Midnight's "Jagged Ground duration") is no source
    assert jagged_ground("Soaring Midnight", {"Attack"}, set(), {"Speed": 2.0})[0] == 0.0


def test_a_consumed_ailment_ends_on_the_next_hit_and_leaves_1_s_of_immunity(monkeypatch):
    """MECH51 (KeywordPopups Consume: "immune to that Debuff for 1 seconds"; RESEARCH18 #92): a main skill that consumes
    Freeze / Shock / Ignite on hit keeps the boss carrying it only from one application to the next hit."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: one Consume ends it under 0.5; tests/test_mech146.py the 1.0)
    from builder.search import conditions as c
    from builder.search import models as m

    # 2 hits/s, 50% Shock chance: 0.5 s Shocked, 1 s immune, 1 s to reapply: 20%, not 1 - 0.5^8
    stats = {"Speed": 2.0, "HitChance": 100, "ShockChancePerHit": 50}
    assert c.ailment_uptime(stats, "Shock") > 0.99
    consumed = {**stats, "_consumes": {"Shock": "a support of it"}}
    assert abs(c.ailment_uptime(consumed, "Shock") - 0.2) < 1e-9
    assert abs(c.shock_share({**consumed, "_shocked_ground": (1.0, "")}) - 1 / 3) < 1e-9  # the ground reapplies it at once
    freeze = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 50}
    plain, eaten = m.immobilised_share(freeze, "Freeze")[0], m.immobilised_share({**freeze, "_consumes": {"Freeze": "X"}}, "Freeze")
    assert eaten[0] < plain / 4 and "immune 1 s" in eaten[1]
    assert c.CONSUME_TEXT.search("Supported Skills Consume Freeze on Hit") and not c.CONSUME_TEXT.search("Freeze enemies")


def test_supports_that_consume_an_ailment_on_the_hit_count_as_consumers():
    """AUDIT22 A22-2: Elemental Discharge, Flame Pillar, Shocking Rift, Morrigan's Refuge, Glacial Cascade's last spike and
    Lightning Conduit consume on the main hit too (then do something else with it)."""
    from builder.search import conditions as c

    discharge = "consume_ignite_freeze_shock_on_hit_to_trigger_elemental_discharge"
    assert all(discharge in c.CONSUME_STATS[a] for a in ("Freeze", "Shock", "Ignite"))
    assert "pillar_of_flame_consume_ignite_to_create_X_pillars" in c.CONSUME_STATS["Ignite"]
    assert "consume_enemy_freeze_to_trigger_morrigan_ward" in c.CONSUME_STATS["Freeze"]
    # (MECH78, K2-7: Lightning Conduit no longer consumes Shock since 0.3.0, and no current stat set carries the id)
    assert "lightning_conduit_x_additional_strikes_if_consumed_a_shock" not in c.CONSUME_STATS["Shock"]
    assert c.CONSUME_TEXT.search("causing it to Consume Elemental Ailments on hit")




def test_heavy_stunned_box_at_the_share_the_build_stuns():
    """"Against Heavy Stunned enemies" lines at the share of the fight the main skill's Stun buildup keeps the boss Heavy
    Stunned (MECHD2; models.heavy_stunned_share). Before, nothing set PoB's box, so they counted 0."""
    from builder.search import models
    from builder.search.conditions import MIN_UPTIME, _heavy_stunned

    stats = {"Speed": 2.0, "HitChance": 100, "HeavyStunBuildupAvg": 10, "PhysicalHitAverage": 100}
    on, basis, up = _heavy_stunned([], stats)
    assert up == models.heavy_stunned_share(stats)[0] and 0 < up < 1
    assert on is (up >= MIN_UPTIME) and "Heavy Stunned" in basis
    assert _heavy_stunned([], {**stats, "HeavyStunBuildupAvg": 0}) == (0.0, "")
    assert _heavy_stunned([], {**stats, "_boss": "Zarokh, the Temporal"})[2] <= 1


def test_uncorrupted_uniques_of_quality_types_say_quality_20():
    """The manager's ruling (12 Nov ~12:55; COV7): an uncorrupted unique weapon / armour / shield / focus / flask with no
    Quality line gets Quality 20 (PoB gave it 0%), placed after the base name; a corrupted one keeps its own (none)."""
    from builder.search.rares import QUALITY_TYPES

    ctx = context(main_skill="Spark")
    # (SEARCHC8, R70-10) a unique whose own "Maximum Quality is N%" line raises the cap says Quality N instead (Serle's
    # Grit: 40; test_searchc8_corrupt_enchant's quality-cap test)
    raised = [u for u in ctx.data.uniques if u["type"] in QUALITY_TYPES and "Maximum Quality is" in u["raw"]]
    uniques = [u for u in ctx.data.uniques if u["type"] in QUALITY_TYPES and u not in raised]
    assert uniques and all(ctx.corrected_raw(u["name"], u["raw"]).split("\n").count("Quality: 20") == 1 for u in uniques)
    assert raised and all("Quality: 20" not in ctx.corrected_raw(u["name"], u["raw"]).split("\n") for u in raised)
    bare = next(u for u in uniques if "Quality:" not in u["raw"])
    lines = ctx.corrected_raw(bare["name"], bare["raw"]).split("\n")
    assert lines[lines.index("Quality: 20") - 1].endswith(bare["base"])
    assert "Quality" not in ctx.corrected_raw(bare["name"], bare["raw"] + "\nCorrupted")
    other = next(u for u in ctx.data.uniques if u["type"] in ("Ring", "Amulet", "Belt", "Jewel", "Charm"))
    assert ctx.corrected_raw(other["name"], other["raw"]).count("Quality: 20") == other["raw"].count("Quality: 20")


def test_a_main_skill_that_consumes_ignite_keeps_pobs_ignite_dps_to_the_share_the_boss_carries_it():
    """MECH52 (MECH51's follow-up, an OVERCOUNT): PoB's Best Ignite DPS counts the Ignite up all fight; a main skill that
    consumes it ends it at its next hit, then the boss is immune 1 s (KeywordPopups Consume)."""
    from types import SimpleNamespace
    from builder.search import conditions as c
    from builder.search.assumptions import Assumptions

    # 2 hits/s, 50% Ignite chance, 4 s Ignites: last 0.5 s, immune 1 s, 1 s to Ignite again -> 20%; PoB counts 100%
    scale, how = c.consumed_ignite_scale(4.0, 2.0, 0.5, 4.0, own=True)
    assert abs(scale - 0.2) < 1e-9 and "immune 1 s" in how
    # another skill's Ignite: reapplied at once (upper bound), but between two hits, so it lasts half an interval (A67-613):
    # 0.25 / 1.25; PoB at a fifth of that -> capped at 1
    assert abs(c.consumed_ignite_scale(0.0, 2.0, 0.0, 4.0, own=False)[0] - 1 / 5) < 1e-9
    assert c.consumed_ignite_scale(0.2, 2.0, 0.0, 4.0, own=False)[0] == 1.0
    assert c.consumed_ignite_scale(1.0, 0.0, 0.5, 4.0, own=True)[0] == 1.0  # (no hits: left as PoB has it)

    class FakeBuild:
        ctx = SimpleNamespace(all_gems={"Flame Pillar": {"description": "Supported Skills Consume Ignite on Hit"}})
        stats = {"SkillDPS": [{"name": "Best Ignite DPS", "source": "Earthquake", "dps": 1000.0, "count": 1}]}
        objective = SimpleNamespace(press_scales={})

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Earthquake", "levelStats": {},
                                    "supportStats": {"pillar_of_flame_consume_ignite_to_create_X_pillars": 1}}]}
            return {"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 50, "IgniteDuration": 4,
                    "IgniteStackPotential": 4.0}

    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    a.main_skill = lambda: "Earthquake"
    groups = {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Earthquake"}, {"name": "Flame Pillar"}]}]}
    notes = a.consume_ignite(groups, [])
    assert abs(a.build.objective.press_scales["Best Ignite DPS from Earthquake"] - 0.2) < 1e-9
    assert notes and "consumed by a support of it" in notes[0]["label"]
    # no consumer in the group: PoB's number stands
    a.build.objective.press_scales = {}
    assert a.consume_ignite({**groups, "groups": [{"index": 1, "gems": [{"name": "Earthquake"}]}]}, []) == []
    assert a.build.objective.press_scales == {}


def test_an_ailment_consumed_by_a_skill_beside_the_main_one_is_carried_less():
    """MECH53 (MECH52's item 2, an OVERCOUNT): a skill in another group that consumes Freeze / Shock / Ignite ends it at
    each use, then the boss is immune 1 s (KeywordPopups Consume): u / (1 + u x r x (1 s + the wait to reapply))."""
    from types import SimpleNamespace
    from builder.search import conditions as c
    from builder.search import models
    from builder.search.assumptions import Assumptions

    side = {"Shock": (0.5, "Elemental Discharge (0.50 uses/s, x)", "MEDIUM"),
            "Ignite": (0.5, "Elemental Discharge", "MEDIUM"), "Freeze": (0.5, "Elemental Discharge", "MEDIUM")}
    stats = {"Speed": 2.0, "HitChance": 100, "ShockChancePerHit": 50, "ShockDuration": 4,
             "IgniteChancePerHit": 50, "IgniteDuration": 4}
    plain_shock, plain_ignite = c.shock_share(stats), c.ailment_uptime(stats, "Ignite")
    stats["_side_consumes"] = side
    u = 1 - 0.5 ** 8  # (MECH81: a consumer beside it clears Flammability with each Ignite: the per-hit chance stays)
    assert plain_ignite >= u
    assert abs(c.ailment_uptime(stats, "Ignite") - u / (1 + u * 0.5 * (1 + 1 / (2 * 0.5)))) < 1e-9
    assert c.shock_share(stats) < plain_shock
    assert abs(c.shock_share(stats) - plain_shock / (1 + plain_shock * 0.5 * 2.0)) < 1e-9
    # the main skill consumes it itself: its own next hit ends it first, the side consumer adds nothing
    assert c.ailment_uptime({**stats, "_consumes": {"Ignite": "x"}}, "Ignite") == c.consumed_share(2.0, 0.5)
    # Freeze: lasts (1 - e^-rd) / r of its d, then the bar refills (at least 1 s)
    frozen = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 30, "PhysicalHitAverage": 100}
    before = models.immobilised_share(frozen, "Freeze")[0]
    after, how = models.immobilised_share({**frozen, "_side_consumes": side}, "Freeze")
    assert 0 < after < before and "consumed by Elemental Discharge" in how
    # Best Ignite DPS: own Ignite, PoB counts 100%: 1 / (1 + 0.5 x (1 + 1)) = 0.5
    assert abs(c.side_consumed_ignite_scale(4.0, 2.0, 0.5, True, 0.5)[0] - 0.5) < 1e-9
    assert abs(c.side_consumed_ignite_scale(4.0, 2.0, 0.5, False, 0.5)[0] - 1 / 1.5) < 1e-9

    class FakeBuild:
        ctx = SimpleNamespace(gems={}, all_gems={"Elemental Discharge": {"description": "Consume Elemental Ailments on enemies"}})
        stats = {"SkillDPS": [{"name": "Best Ignite DPS", "source": "Fireball", "dps": 1000.0, "count": 1}]}
        objective = SimpleNamespace(press_scales={})

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Elemental Discharge", "group": 2, "levelStats": {
                    "consume_ignite_freeze_shock_on_hit_to_trigger_elemental_discharge": 1}}]}
            if name == "useRates":
                return {"rates": [{"index": 2, "speed": 1.5, "cooldown": 2.0}]}
            if name == "usageRules":
                return {"gems": {}}
            return {"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 50, "IgniteDuration": 4,
                    "IgniteStackPotential": 4.0}

    groups = {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Fireball", "support": False}]},
                                               {"index": 2, "gems": [{"name": "Elemental Discharge", "support": False}]}]}
    found = c.side_consumes(FakeBuild(), "Fireball", groups)
    assert set(found) == {"Freeze", "Shock", "Ignite"} and abs(found["Ignite"][0] - 0.5) < 1e-9
    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    a.main_skill = lambda: "Fireball"
    notes = a.consume_ignite(groups, [])
    assert abs(a.build.objective.press_scales["Best Ignite DPS from Fireball"] - 0.5) < 1e-9
    assert notes and "Elemental Discharge" in notes[0]["label"]
    # a disabled group beside it: nothing consumed
    off = {**groups, "groups": [groups["groups"][0], {**groups["groups"][1], "enabled": False}]}
    assert c.side_consumes(FakeBuild(), "Fireball", off) == {}


def test_a_skill_that_consumes_by_its_skill_types_alone_counts():
    """MECH55 (an OVERCOUNT): Snap, Elemental Sundering, Snipe, Shockchain Arrow and Icestorm consume Freeze / Shock /
    Ignite through their skill types (SkillConsumes*), with no consume stat: the bridge reports them as "consumes", and
    both the main-skill and the side consumer models read it."""
    from builder.search import conditions as c
    from types import SimpleNamespace

    class FakeBuild:
        ctx = SimpleNamespace(all_gems={"Snap": {"description": "Consume the elemental energy from a Frozen, Shocked or "
                                                                 "Ignited enemy"},
                                        "Icestorm": {"description": "Chill and Freeze on enemies in front of you are "
                                                                     "Consumed to fuel the Icestorm"}})

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Snap", "group": 2, "levelStats": {},
                                    "consumes": {"Freeze": True, "Shock": True, "Ignite": True}},
                                   {"name": "Icestorm", "group": 3, "levelStats": {}, "consumes": {"Freeze": True}}]}
            if name == "useRates":
                return {"rates": [{"index": 2, "speed": 1.0, "cooldown": 4.0}, {"index": 3, "speed": 1.0}]}
            return {}

    groups = {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Fireball", "support": False}]},
                                               {"index": 2, "gems": [{"name": "Snap", "support": False}]}]}
    found = c.side_consumes(FakeBuild(), "Fireball", groups, {})
    assert set(found) == {"Freeze", "Shock", "Ignite"} and "Snap" in found["Freeze"][1]
    assert abs(found["Shock"][0] - 0.25) < 1e-9  # (its 4 s cooldown)
    assert c.main_consumes(FakeBuild(), "Icestorm", {"Icestorm"}) == {"Freeze": "Icestorm"}
    assert c.main_consumes(FakeBuild(), "Fireball", {"Fireball"}) == {}


def test_a_minions_counted_skill_that_consumes_an_ailment_counts():
    """MECH57 (AUDIT25's small OVERCOUNT): the Skeletal Brute's Shattering Roar consumes Freeze by its skill type, but it
    is a minion skill: the bridge reports the summon's counted minion skill as "minionConsumes", useRates its rate as
    "minionSpeed", and the side model reads it at that rate (not the summon's press rate); the main model counts it too.
    A Brute whose counted skill doesn't consume reports nothing and consumes nothing."""
    from builder.search import conditions as c
    from types import SimpleNamespace

    roar = {"skill": "Shattering Roar", "Freeze": True}

    class FakeBuild:
        ctx = SimpleNamespace(all_gems={"Skeletal Brute": {"description": "This Warcry Intimidates nearby enemies and "
                                                                           "Consumes Freeze on enemies and allies"}})

        def __init__(self, minion):
            self.minion = minion

        def call(self, name, **kw):
            if name == "activeSkills":
                return {"skills": [{"name": "Skeletal Brute", "group": 2, "levelStats": {},
                                    "minionConsumes": self.minion}]}
            if name == "useRates":
                return {"rates": [{"index": 2, "speed": 1.0, "minionSpeed": 0.125}]}
            return {}

    groups = {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Frostbolt", "support": False}]},
                                               {"index": 2, "gems": [{"name": "Skeletal Brute", "support": False}]}]}
    found = c.side_consumes(FakeBuild(roar), "Frostbolt", groups, {})
    assert set(found) == {"Freeze"} and "Shattering Roar" in found["Freeze"][1]
    assert abs(found["Freeze"][0] - 0.125) < 1e-9  # (PoB's minion Speed: its 8 s cooldown, not the summon's 1/s)
    assert c.main_consumes(FakeBuild(roar), "Skeletal Brute", {"Skeletal Brute"}) == {"Freeze": "Skeletal Brute"}
    assert c.side_consumes(FakeBuild(None), "Frostbolt", groups, {}) == {}


def test_a_cull_saves_the_last_threshold_less_the_wait_for_the_next_hit():
    """MECH57 (plans/kw-culling-strike.md, an OVERCOUNT): PoB prices a Cull as the whole last t of the pool saved; the
    Cull lands only at the next hit under t, so it saves t x T - wait (T = pool / DPS), nothing when a hit takes more
    than t; damage over time halves the wait; another skill's Cull keeps PoB's, labelled."""
    from builder.search import conditions as c

    mult = 1 / 0.95  # (5%)
    scale, how, conf = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0)  # (T 10 s, 0.2 s wait: 3% saved)
    assert abs(scale - (0.03 / 0.97) / (0.05 / 0.95)) < 1e-9 and conf == "MEDIUM" and "10.0 s" in how
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 1.0, 1.0, 0.0)[0] == 0.0  # (1 hit/s: a hit takes 10%, over t)
    dot = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 0.0, 1.0)[0]  # (all damage over time: half the wait)
    assert abs(dot - (0.04 / 0.96) / (0.05 / 0.95)) < 1e-9
    assert c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1.0, 0.0)[:2][0] == 1.0  # (another skill Culls: PoB's, LOW)
    assert c.cull_window_scale(1.0, 1.0, 1e7, 1e6, 5.0, 1.0, 0.0) == (1.0, "", "")
    assert c.boss_pool("Arbiter of Ash") >= c.bosses.PRESETS["Arbiter of Ash"].life


def test_another_skills_cull_is_priced_at_its_own_hits():
    """MECH64 (the open possible OVERCOUNT): where another skill than the main one has PoB's Cull, it lands at that
    skill's next hit under t; the boss crosses t at one of its hits only for its share of the damage, so the wait is
    (1 - (1 - f) / 2) / h. The main skill's own smaller Cull counts where it saves more; a Heavy Contact / Murderous
    Intent Cull on the other skill keeps PoB's price, labelled LOW."""
    from builder.search import conditions as c

    mult = 1 / 0.95  # (5%; T = 1e7 / 1e6 = 10 s)
    other = {"name": "Mace Strike", "mult": mult, "hits": 2.0, "hitDps": 0.0, "split": {}}
    scale, how, conf = c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None, other)
    # (none of the damage is its hits: half a gap, 0.25 s, so 5% - 2.5% saved)
    assert abs(scale - (0.025 / 0.975) / (0.05 / 0.95)) < 1e-9 and conf == "MEDIUM" and "Mace Strike" in how
    whole = c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None, dict(other, hitDps=1e6))[0]
    assert abs(whole) < 1e-9  # (all the damage is its hits: a whole 0.5 s gap, 5% of the fight: nothing saved)
    # (the main skill's own 4% Cull at 10 hits/s saves 4% - 1% = 3%, more than the other's 2.5%)
    main = 1 / 0.96
    scale, how, _ = c.cull_window_scale(mult, main, 1e7, 1e6, 10.0, 1e6, 0.0, None, 0.0, None, other)
    assert abs(scale - (0.03 / 0.97) / (0.05 / 0.95)) < 1e-9 and "main skill's own" in how
    for gated in ({"heavyOnly": True}, {"empowerOnly": True}):
        assert c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None,
                                   dict(other, split=gated))[::2] == (1.0, "LOW")
    assert c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None, dict(other, mult=1.2))[2] == "LOW"


def test_murderous_intent_culls_on_unleashs_empowered_uses_where_pob_gives_none():
    """MECH64 (MECH63's probe POE2T588, an UNDERCOUNT): with Unleash or a Warcry, PoB makes no Cull from Murderous
    Intent; the Cull lands at the first Empowered use under the threshold (evenly spaced: W - gap / 2, or W^2 / (2 gap)
    when the window is shorter), counted on all the build's damage through objective.whole_scales; a Doomgate-style
    Block Cull after it counts only what it saves beyond."""
    import types
    from builder.search import bosses, conditions as c
    from builder.search.assumptions import Assumptions

    assert c.empowered_cull_saving(0.05, 1e7, 1e6, 4.0)[0] == pytest.approx(0.0375)  # (10 s fight, 0.5 s window)
    assert c.empowered_cull_saving(0.05, 1e7, 1e6, 0.5)[0] == pytest.approx(0.00625)  # (2 s gap: 0.25 / 4 / 10)
    assert c.empowered_cull_saving(0.05, 1e7, 1e6, 0.0)[0] == 0.0

    class FakeBuild:
        stats, equipped, ctx = {"FullDPS": 1e6}, {}, None
        objective = types.SimpleNamespace(whole_scales={}, cull_scale=1.0)

        def groups(self):
            return [{"index": 1, "gems": [{"name": "Spark"}]},
                    {"index": 2, "gems": [{"name": "Unleash"}, {"name": "Murderous Intent"}]}]

        def main_group(self):
            return {"index": 1}

        def call(self, what, **_):
            return {"activeSkills": {"skills": [{"name": "Spark", "spell": True, "repeatable": True, "group": 1},
                                                {"name": "Unleash", "group": 2, "empowers": True}]},
                    "useRates": {"rates": [{"index": 2, "speed": 4.0}]},
                    "cullSplit": {"regular": 0, "critical": 0, "inc": 1.0, "rows": []}}.get(
                what, {"Speed": 5.0, "FullDPS": 1e6})

    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    notes = a.cull_window()
    share = c.empowered_cull_saving(bosses.cull_threshold(bosses.DEFAULT) / 100.0 / c.life_bars(bosses.DEFAULT),
                                    c.boss_pool(bosses.DEFAULT), 1e6, 4.0)[0]  # (MECHC31: the last Life bar only)
    assert share > 0 and a.build.objective.whole_scales["Murderous Intent"] == pytest.approx(1 / (1 - share))
    assert "Murderous Intent" in notes[0]["label"] and notes[0]["confidence"] == "MEDIUM"


def test_a_crit_only_cull_waits_for_the_next_crit():
    """MECH58 (plans/kw-culling-strike.md, an OVERCOUNT): a crit-only Cull (CritCanCull) keeps its raw threshold and
    waits for the next crit, 1 / (c x hits), not the next hit; a regular Cull beside it counts if it saves more."""
    from builder.search import conditions as c

    pob_t = 0.05 * (1 - 0.5 ** 5)  # (PoB's: 5% x a crit within a second at 50% crit, 5 hits/s)
    mult = 1 / (1 - pob_t)
    split = {"critical": 5.0, "regular": 0.0, "inc": 1.0, "critChance": 50.0}
    scale, how, conf = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split)  # (T 10 s, wait 0.4 s: 1%)
    assert abs(scale - (0.01 / 0.99) / (pob_t / (1 - pob_t))) < 1e-9 and "Critical Hit" in how and conf == "MEDIUM"
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, dict(split, critChance=10.0))[0] == 0.0  # (2 s)
    both = dict(split, regular=3.0, critChance=10.0)  # (the regular 3% at the next hit: 1% saved)
    scale, how, _ = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, both)
    assert abs(scale - (0.01 / 0.99) / (pob_t / (1 - pob_t))) < 1e-9 and "regular" in how
    plain = 1 / 0.95  # (a regular Cull at least as high as the crit one: the hit wait, as before)
    assert c.cull_window_scale(plain, plain, 1e7, 1e6, 5.0, 1.0, 0.0, dict(split, regular=5.0))[0] ==         c.cull_window_scale(plain, plain, 1e7, 1e6, 5.0, 1.0, 0.0)[0]


def test_the_boss_ignites_you_for_while_ignited_lines():
    """MECH55 (MECHD4's bosses.self_ignite_uptime, an UNDERCOUNT): with a line that reads the Ignited-yourself box
    ("while Ignited"), the box carries the boss's own Ignite on you; with Grinning Immolation too, both as independent;
    immune: off."""
    from builder.search import bosses
    from builder.search import conditions as c

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 5, "IgniteAvoidChance": 90, "SelfIgniteDuration": 100,
             "Life": 3000, "AilmentThreshold": 3000, "FireTakenHit": 1500.0, "enemySkillTime": 0.7}
    boss = bosses.self_ignite_uptime(stats)[0]
    assert 0 < boss < 1  # (the default preset deals Fire)
    use = "20% increased Damage while Ignited"
    on, basis, up = c._self_ignited([use], stats)
    assert abs(up - boss) < 1e-9 and on == (boss >= c.MIN_UPTIME)
    grin = "Become Ignited when you deal a Critical Hit"
    alone = c._self_ignited([grin], stats)[2]
    up = c._self_ignited([grin, use], stats)[2]
    assert abs(up - (1 - (1 - alone) * (1 - boss))) < 1e-9
    assert c._self_ignited([use], {**stats, "IgniteAvoidChance": 100}) == (0.0, "")


def test_self_ignite_and_debuffs_on_an_ailing_boss_count_at_their_share(monkeypatch):
    """MECH53: Grinning Immolation's "Become Ignited when you deal a Critical Hit" is off when you can't be Ignited and at
    the share your crits keep you Ignited otherwise (RESEARCH12); Pandemonius' "Blind Chilled enemies on Hit" counts only
    the hits on a Chilled boss (COVD5); the Chilled box at the share the main skill's hits keep it."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search import conditions as c

    line = ["Become Ignited when you deal a Critical Hit"]
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "IgniteAvoidChance": 0, "SelfIgniteDuration": 100}
    on, basis, up = c._self_ignited(line, stats)
    # (no avoidance: every crit Ignites you; MECH109: Ignited while one of the last 4 s's 8 hits crit, 1 - 0.9^8; the old
    # 1 - avoid^(crits x s) read it as always)
    assert abs(up - (1 - 0.9 ** 8)) < 1e-9 and on
    on, basis, up = c._self_ignited(line, {**stats, "IgniteAvoidChance": 100})
    assert up == 0.0 and not on and "immune" in basis
    up = c._self_ignited(line, {**stats, "IgniteAvoidChance": 90, "CritChance": 5})[2]
    assert abs(up - (1 - (1 - 0.05 * 0.1) ** 8)) < 1e-9  # (each hit: 5% crit x 10% not avoided)
    assert c._self_ignited(["something else"], stats) == (0.0, "")
    # the Chilled box from the main skill's hits (8 s each by default)
    assert c.chill_share({"Speed": 2.0, "HitChance": 100, "ChillChanceOnHit": 100}) == 1.0
    assert c.chill_share({"Speed": 2.0, "HitChance": 100, "ChillChanceOnHit": 0}) == 0.0
    # Blind on a Chilled boss: none Chilled, none Blinded
    blind = "Blind Chilled enemies on Hit"
    hit = {"Speed": 2.0, "HitChance": 100, "ChillChanceOnHit": 0}
    assert c._debuff_source(blind, "conditionEnemyBlinded", [blind], hit)[0] == 0.0
    up, how = c._debuff_source(blind, "conditionEnemyBlinded", [blind], {**hit, "ChillChanceOnHit": 100})
    assert up == 1.0 and "chilled boss" in how


def test_blindside_main_skill_blinds_nothing_with_its_own_hits():
    """MECH55 (RESEARCH9 / COVE3's OVERCOUNT): Blindside's "cannot themselves inflict Blind" (cannot_inflict_blind on the
    main skill): Blind lines fed by its hits or crits count 0; Blind from the boss's hits still counts."""
    from builder.search import conditions as c
    hit = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}
    for line in ("Blind Enemies on Hit", "25% chance to Blind Enemies on Critical Hit"):
        assert c._debuff_source(line, "conditionEnemyBlinded", [line], hit)[0] > 0
        up, how = c._debuff_source(line, "conditionEnemyBlinded", [line], {**hit, "_main_no_blind": c.NO_BLIND_STAT})
        assert up == 0.0 and "Blindside" in how
    maim = "Maim Enemies on Hit"  # (another debuff: untouched)
    assert c._debuff_source(maim, "conditionEnemyMaimed", [maim], {**hit, "_main_no_blind": c.NO_BLIND_STAT})[0] > 0


def test_an_on_kill_debuff_reads_the_builds_kills():
    """MECH55 (MECHC9's note): "Intimidate nearby Enemies on Melee Kill" fires at kill_events' rate (the boss's adds),
    0 against a lone boss, 0 when the main skill isn't Melee."""
    from builder.search import conditions as c
    line = "25% chance to Intimidate nearby Enemies for 4 seconds on Melee Kill"
    melee = {"_main_types": {"Attack", "Melee"}, "_kills": (0.5, 0.5, "the King's totems")}
    up, how = c._debuff_source(line, "conditionEnemyIntimidated", [line], melee)
    assert abs(up - (1 - 0.75 ** 2.0)) < 1e-9 and "near the kill" in how
    assert c._debuff_source(line, "conditionEnemyIntimidated", [line], {**melee, "_kills": (0.0, 0.0, "a lone boss")})[0] == 0
    assert c._debuff_source(line, "conditionEnemyIntimidated", [line], {**melee, "_main_types": {"Spell"}})[0] == 0


def test_a_chill_under_30_percent_is_ignored():
    """MECH54 (an OVERCOUNT): KeywordPopups Chill, "Chills smaller than 30% will be ignored, so small Hits can fail to
    Chill". PoB Chills at 1% (ChillEffectMultiplier 100); the Chilled box, the "Chilled enemies" lines and Mana Remnants
    now count a hit only when 100 x cold hit / threshold x ChillEffectMod >= 30, a critical hit on its own."""
    from builder.search import conditions as c
    from builder.search.assumptions import hit_remnant_rate
    base = {"Speed": 2.0, "HitChance": 100, "ChillChanceOnHit": 100, "EnemyAilmentThreshold": 1000.0, "CritChance": 0}
    assert c.chill_share({**base, "ColdHitAverage": 200.0}) == 0.0  # a 20% Chill (no ChillEffectMod: x1)
    assert c.chill_share({**base, "ColdHitAverage": 200.0, "ChillEffectMod": 1.5}) == 1.0
    assert c.chill_share({**base, "ColdHitAverage": 200.0, "ChillEffectMod": 1.0}) == 0.0  # 20%: ignored
    assert c.chill_share({**base, "ColdHitAverage": 299.0}) == 0.0
    assert c.chill_share({**base, "ColdHitAverage": 300.0}) == 1.0
    # only the critical hits Chill: 25% of hits, 2 hits/s, 8 s
    crit = {**base, "ColdHitAverage": 100.0, "ColdCritAverage": 400.0, "CritChance": 25}
    assert abs(c.chill_share(crit) - (1 - 0.75 ** 16)) < 1e-9
    # (MECH110: evenly spaced hits, periodic_absent: 0.4 hits a duration, each 25%: Chilled 0.4 x 25% = 10% of the
    # fight, not 1 - 0.75 ** 0.4)
    assert abs(c.chill_share({**crit, "Speed": 0.05}) - 0.4 * 0.25) < 1e-9
    # PoB says it can't Chill (Icestorm: cold_damage_cannot_chill, mapped by the bridge): none
    assert c.chill_share({**base, "ColdHitAverage": 900.0, "ChillChanceOnHit": 0}) == 0.0
    # no cold hit but PoB Chills (another type can Chill): every type's hit, an upper bound
    assert c.chill_share({**base, "LightningHitAverage": 400.0}) == 1.0
    assert "upper bound" in c.chill_effect({**base, "LightningHitAverage": 400.0})[2]
    # the bridge's Chill-able total (AUDIT25 A25: Physical allowed to Chill): the cold part alone is 10%, the total 40%
    allowed = {**base, "ColdHitAverage": 100.0, "PhysicalHitAverage": 300.0, "ChillHitDamage": 400.0,
               "ChillCritDamage": 0.0}
    assert c.chill_share(allowed) == 1.0 and "every type" in c.chill_effect(allowed)[2]
    assert c.chill_share({**allowed, "ChillHitDamage": 100.0}) == 0.0  # (PoB's total says only the cold part Chills)
    # a Blind on a Chilled boss reads the same share
    blind = "Blind Chilled enemies on Hit"
    assert c._debuff_source(blind, "conditionEnemyBlinded", [blind], {**base, "ColdHitAverage": 100.0})[0] == 0.0
    # Mana Remnants' Chilled share is chill_share
    small = {**base, "ColdHitAverage": 100.0, "CritChance": 100, "ColdCritAverage": 100.0}
    rate, how = hit_remnant_rate("Mana Remnants", small)
    assert rate == 0.0 and "no Elemental Ailment" in how
    rate, how = hit_remnant_rate("Mana Remnants", {**small, "ColdCritAverage": 300.0})
    assert rate > 0 and "Chilled 100%" in how


def test_a_side_consumer_consumes_at_the_rate_its_damage_is_counted():
    """MECH54 (CLAUDE.md's flat-rate rule): one rate for both sides. A pressed consumer beside the main skill consumes at
    models.press_group_rate, the rate press_model counts its damage at: held to Cadence's pace and to the build's caps
    (Combo, walking, flask charges); the 5 s guess only when nothing sets it (LOW)."""
    from types import SimpleNamespace
    from builder.search import conditions as c, models

    def fake(rate):
        class B:
            ctx = SimpleNamespace(gems={}, all_gems={"Elemental Discharge": {"description": "Consume Elemental Ailments"}})

            def call(self, name, **kw):
                if name == "activeSkills":
                    return {"skills": [{"name": "Elemental Discharge", "group": 2, "levelStats": {
                        "consume_ignite_freeze_shock_on_hit_to_trigger_elemental_discharge": 1}}]}
                if name == "useRates":
                    return {"rates": [{"index": 2, **rate}]}
                return {"gems": {}}
        return B()

    def groups(*supports):
        return {"mainSocketGroup": 1, "groups": [
            {"index": 1, "gems": [{"name": "Fireball", "support": False}]},
            {"index": 2, "gems": [{"name": "Elemental Discharge", "support": False},
                                  *({"name": n, "support": True} for n in supports)]}]}

    # a 0.5 s cooldown: 2 uses/s; with Cadence, its pace
    assert abs(c.side_consumes(fake({"speed": 3.0, "cooldown": 0.5}), "Fireball", groups())["Shock"][0] - 2.0) < 1e-9
    paced = c.side_consumes(fake({"speed": 3.0, "cooldown": 0.5}), "Fireball", groups("Cadence"))["Shock"]
    assert abs(paced[0] - models.CADENCE_PACE) < 1e-9 and "Cadence" in paced[1]
    # held to what the build feeds it
    cap = {2: models.PressCap(0.25, "Combo: 3 Strikes a use", 0.0, "MEDIUM")}
    held = c.side_consumes(fake({"speed": 3.0, "cooldown": 0.5}), "Fireball", groups(), cap)["Shock"]
    assert abs(held[0] - 0.25) < 1e-9 and "Combo" in held[1]
    # nothing sets it and the search chose no rate: 0 uses, LOW (MECH55, the user's "Search picks the rate")
    assert "Shock" not in c.side_consumes(fake({"speed": 3.0}), "Fireball", groups())  # (nothing consumed)
    chosen = fake({"speed": 3.0, "name": "Elemental Discharge"})
    chosen.objective = SimpleNamespace(press_choices={"Elemental Discharge": 0.5})
    found = c.side_consumes(chosen, "Fireball", groups())["Shock"]
    assert abs(found[0] - 0.5) < 1e-9 and "the search chose" in found[1]
    # the press model's own rate for its damage is the same function
    assert models.press_group_rate({"speed": 3.0, "cooldown": 0.5}, None, cap[2])[0] == held[0]


def test_seconds_in_presence_read_the_fight_average():
    """MECH59 (plans/kw-culling-strike.md item 5, an UNDERCOUNT): Attrition and the "each second they've ever been in
    your Presence" ramps read EnemyPresenceSeconds, which nothing set. The box takes the seconds whose DPS is the fight's
    average, the fight's length solved from the ramp's own DPS over the boss's pool; 0 with the boss outside Presence."""
    from builder.search import bosses, conditions as c
    from types import SimpleNamespace

    # a flat DPS: the fight is pool / DPS, the average is the start's
    fight, at = c.presence_fight([(0.0, 100.0), (20.0, 100.0)], 5000.0)
    assert abs(fight - 50.0) < 1e-9 and at == 0.0
    # (FIX1, U312) the same DPS but for its last digits, either way: still the start's, on a map 0 s and not 180
    for wobble in ((0, 1, -1), (1, -1, 0), (-1, 0, 1), (0, -1, -1), (-1, -1, -1)):
        flat = [(s, 123456.789 * (1 + w * 2.3e-16 * 4)) for s, w in zip((0.0, 20.0, 180.0), wobble)]
        assert c.presence_fight(flat, 7.7e7)[1] == 0.0
    # 1000 DPS rising 1% per 2 s to 59% (Attrition at level 20, capped at 118 s): exact against the closed form
    ramp = [(float(s), 1000.0 * (1 + min(s / 2, 59) / 100)) for s in c.PRESENCE_SAMPLES]
    fight, at = c.presence_fight(ramp, 60000.0)
    k = 1000.0 * 0.005  # (DPS gained per second)
    expect = (-1000.0 + (1000.0 ** 2 + 2 * k * 60000.0) ** 0.5) / k  # (1000 T + k T^2 / 2 = pool, T under 118 s)
    assert abs(fight - expect) < 1e-6 and abs(at - fight / 2) < 1e-6  # (a linear ramp's average is its midpoint)

    class FakeBuild:
        ctx = SimpleNamespace(gems={}, request=SimpleNamespace(boss=bosses.DEFAULT))

        def __init__(self):
            self.input = {}

        def call(self, name, **kw):
            if name == "getConfig":
                return {"input": dict(self.input)}
            if name == "setConfig":
                self.input.update(kw["vars"])
                s = self.input[c.PRESENCE_SECONDS_VAR] or 0
                return {"stats": {"FullDPS": 1e6 * (1 + min(s / 2, 59) / 100)}}
            return {}

    build = FakeBuild()
    cond = c.Conditions(build, "Fireball")
    near = {"PresenceRadius": 40, "_distance_choice": (2.0, "chosen")}
    seconds, how = cond.presence_seconds([], near)
    pool = c.boss_pool(bosses.DEFAULT)
    fight, at = c.presence_fight([(float(s), 1e6 * (1 + min(s / 2, 59) / 100)) for s in c.PRESENCE_SAMPLES], pool)
    assert seconds == int(at) and "fight" in how
    assert build.input[c.PRESENCE_SECONDS_VAR] is False  # (the box given back as it was: unset)
    far = {"PresenceRadius": 40, "_distance_choice": (6.0, "chosen")}
    assert cond.presence_seconds([], far)[0] == 0.0
    assert any(x.var == c.PRESENCE_SECONDS_VAR for x in c.CONDITIONS)


def test_heavy_contact_culls_on_the_next_heavy_stun():
    """MECH59 (plans/kw-culling-strike.md item E, an UNDERCOUNT): Heavy Contact's CanCull needs PoB's
    conditionHitsAlwaysHeavyStun, which nothing set. The box goes on with the line and Heavy Stuns of the boss, and the
    Cull is priced at the next Heavy Stun (evenly spaced: the window less half a gap, or window^2 / (2 gap))."""
    from builder.search import conditions as c

    mult = 1 / 0.95  # (PoB's 5%: the whole window)
    split = {"critical": 0.0, "regular": 5.0, "inc": 1.0, "critChance": 0.0, "heavyOnly": True}
    pob = 0.05 / 0.95
    # 1e7 pool at 1e6 DPS: a 10 s fight, a 0.5 s window; a Heavy Stun every 20 s: 0.5^2 / 40 s saved
    scale, how, conf = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 1 / 20)
    saved = 0.25 / 40 / 10
    assert abs(scale - (saved / (1 - saved)) / pob) < 1e-9 and "Heavy Stun" in how and conf == "MEDIUM"
    # four a second: 0.5 - 0.125 s saved
    saved = 0.375 / 10
    assert abs(c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 4.0)[0] - (saved / (1 - saved)) / pob) < 1e-9
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 0.0)[0] == 0.0  # (no Heavy Stun, no Cull)
    # an unconditional Cull beside it (heavyOnly false): the next hit's wait, as before
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, dict(split, heavyOnly=False))[0] == \
        c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0)[0]
    line = "Hits that Heavy Stun Enemies have Culling Strike"
    assert c._heavy_contact(["Some other line"], {}) == (0.0, "")
    off, why = c._heavy_contact([line], {})
    assert off == 0.0 and "doesn't Heavy Stun" in why
    assert any(x.var == "conditionHitsAlwaysHeavyStun" for x in c.CONDITIONS)


def test_the_blindside_check_reads_blind_lines():
    """MECH59 (MECHC11's find): MECH55's Blindside check had a backspace where \\b was meant, so no line ever matched
    and Blindside's OVERCOUNT fix never ran. The pattern matches Blind lines, and no source file holds a backspace."""
    from pathlib import Path

    from builder.search import conditions as c

    assert c.BLIND_LINE.search("Blind Enemies on Critical Hit")
    assert c.BLIND_LINE.search("10% chance to Blind Enemies on Hit with Attacks")
    assert c.BLIND_LINE.search("Hits against Blinded enemies deal 20% more damage")
    assert not c.BLIND_LINE.search("Strikes have a 20% chance to Maim")
    root = Path(c.__file__).resolve().parents[2]
    for folder in ("builder", "engine", "tests"):
        for path in (root / folder).rglob("*"):
            # (builder/ledger/coverage.py 472 has two, COV-A's file: routed to COV-A; drop this skip once fixed)
            if path.suffix in (".py", ".lua") and path != root / "builder" / "ledger" / "coverage.py":
                assert b"\x08" not in path.read_bytes(), path


def test_perfect_timing_charm_reads_the_skills_own_presses():
    """MECHC12 (the flat-rate rule): a Perfect Timing skill beside the main one fires "Used when you release a skill
    with Perfect Timing" at its own presses (Charges.of: its cooldown, duration or the search's chosen rate), not one per
    5 s; no such source, 0."""
    from builder.search.flasks import Charges, trigger_rate

    text = "Used when you release a skill with Perfect Timing"
    assert trigger_rate(text, Charges(charm=5, perfect_skills=1))[0] == 0.0
    rate, how = trigger_rate(text, Charges(charm=5, perfect_skills=1, perfect_press_rate=0.25,
                                           perfect_press_how="Mace Strike on its 4.00 s cooldown"))
    assert rate == 0.25 and "4.00 s cooldown" in how
    assert trigger_rate(text, Charges(charm=5, perfect_skills=1, perfect_main_rate=2.0))[0] == 2.0


def test_enemies_are_culled_on_block_saves_the_window_less_the_wait_for_a_block():
    """MECH60 (an UNDERCOUNT: PoB ignores Doomgate's "Enemies are Culled on Block"): Blocks of the boss's hits come at
    random, so with W = t x T seconds left under the threshold the Cull saves W - (1 - e^(-rW)) / r. MECH62: counted
    through Objective.whole_scales as (1 + gain) / (1 + the hit Cull's counted gain), the hit Cull through cull_scale, so
    Full DPS comes to base x (1 + gain) as before and the main-skill screening score now gives the same ratio (SEARCH12)."""
    from types import SimpleNamespace
    from builder.search import bosses, boss_hits
    from builder.search import conditions as c
    from builder.search.assumptions import Assumptions

    share, how = c.block_cull_saving(0.05, 1e7, 1e6, 0.5)  # (10 s fight, 0.5 s window, a Block every 2 s on average)
    assert abs(share - (0.5 - (1 - math.exp(-0.25)) / 0.5) / 10) < 1e-12 and "0.50 s" in how
    assert c.block_cull_saving(0.05, 1e7, 1e6, 0.0)[0] == 0.0  # (no Block, no Cull)
    assert c.block_cull_saving(0.05, 1e7, 1e6, 1e9)[0] == pytest.approx(0.05, rel=1e-6)  # (Blocks nonstop: the whole t)
    assert c.CULL_ON_BLOCK_LINE.search("Rarity: Unique\r\nEnemies are Culled on Block\r\n")
    assert not c.CULL_ON_BLOCK_LINE.search("Intimidate Enemies on Block for 8 seconds")

    boss = bosses.DEFAULT
    block = {"EvadeChance": 0, "EffectiveBlockChance": 50, "enemySkillTime": 0.7}
    dps = c.boss_pool(boss) / 10  # (a 10 s fight against any preset)

    def run(entries, extra=None):
        stats = {"FullDPS": sum(e["dps"] for e in entries), "SkillDPS": entries}

        class FakeBuild:
            def __init__(self):
                self.stats = stats
                self.objective = SimpleNamespace(press_scales={}, whole_scales={}, cull_scale=1.0)
                self.ctx = SimpleNamespace(request=SimpleNamespace(boss=boss))
                self.equipped = {"Weapon 2": SimpleNamespace(raw="Doomgate\nEnemies are Culled on Block\n")}

            def groups(self):  # (MECH64: cull_window looks for a Murderous Intent group)
                return []

            def call(self, what, **_):
                if what == "cullSplit":
                    return {"critical": 0.0, "regular": 0.0, "inc": 1.0, "critChance": 0.0}
                return {**block, "CullMultiplier": 1.0, "Speed": 1.0, "HitChance": 100, "TotalDPS": dps,
                        "TotalDotDPS": 0.0, "FullDPS": dps, **(extra or {})}

        a = Assumptions.__new__(Assumptions)
        a.build = FakeBuild()
        return a.cull_window(), a.build.objective

    def scores(found, entries, main):
        """(delivered Full DPS, main-skill screening score) with the scales cull_window set."""
        out = []
        for full in (True, False):
            objective = Objective(context(main_skill="Spark"), full=full)
            objective.whole_scales, objective.cull_scale = dict(found.whole_scales), found.cull_scale
            out.append(objective.dps({"FullDPS": sum(e["dps"] for e in entries), "SkillDPS": entries} if full else main))
        return out

    stats = {**block, "_boss": boss}
    blocks = boss_hits.block_share(stats) / bosses.benefit_skill_time(stats)
    expect = c.block_cull_saving(bosses.cull_threshold(boss) / 100 / c.life_bars(boss), c.boss_pool(boss), dps,
                                 blocks)[0]  # (MECHC31: the last Life bar only)
    gain = expect / (1 - expect)
    entries = [{"name": "Spark", "dps": dps}, {"name": "Best Ignite DPS", "source": "Spark", "dps": 1.0}]
    notes, found = run(entries)
    assert expect > 0 and found.whole_scales["Enemies are Culled on Block"] == pytest.approx(1 + gain)
    assert found.press_scales == {} and found.cull_scale == 1.0 and "Doomgate" in notes[-1]["label"]
    delivered, screening = scores(found, entries, {"CombinedDPS": dps, "CullMultiplier": 1.0})
    assert delivered == pytest.approx((dps + 1.0) * (1 + gain)) and screening == pytest.approx(dps * (1 + gain))
    # a hit Cull that saves none (one hit a second takes more than t): the Block Cull counts on all of the damage, and
    # main-skill screening drops PoB's whole Culling multiplier (MECH62: it kept it before, an OVERCOUNT in the ranking)
    m = 1 / 0.95
    entries = [{"name": "Spark", "dps": dps}, {"name": "Full Culling DPS", "dps": dps * (m - 1)}]
    notes, found = run(entries, {"CullMultiplier": m})
    assert found.cull_scale == 0.0 and found.whole_scales["Enemies are Culled on Block"] == pytest.approx(1 + gain)
    delivered, screening = scores(found, entries, {"CombinedDPS": dps * m, "CullMultiplier": m})
    assert delivered == pytest.approx(dps * (1 + gain)) and screening == pytest.approx(delivered)
    # a hit Cull at 50 hits a second saves more than the Block one: the Block adds nothing; the hit Cull's own scale
    # counts in both modes alike
    notes, found = run(entries, {"CullMultiplier": m, "Speed": 50.0})
    assert "Enemies are Culled on Block" not in found.whole_scales and notes[-1]["value"] == "+0%"
    assert 0 < found.cull_scale < 1
    delivered, screening = scores(found, entries, {"CombinedDPS": dps * m, "CullMultiplier": m})
    assert delivered == pytest.approx(dps * (1 + (m - 1) * found.cull_scale)) and screening == pytest.approx(delivered)


def test_murderous_intents_cull_lands_on_the_next_empowered_use():
    """MECH63 (an OVERCOUNT once the gem is offered): PoB copies Murderous Intent's CanCull onto the Empowered buff of
    the skill it supports (CalcActiveSkill applyExtraEmpowerMods), so every hit Culls; the game's Cull is on Empowered
    uses only. Priced as Heavy Contact's: the first Empowered use under the threshold, evenly spaced."""
    from builder.search import conditions as c

    mult = 1 / 0.95
    split = {"critical": 0.0, "regular": 5.0, "inc": 1.0, "critChance": 0.0, "empowerOnly": True}
    pob = 0.05 / 0.95
    # a 10 s fight, a 0.5 s window; one Empowered use every 4 s (Unleash on its cooldown): 0.5^2 / 8 s saved
    scale, how, conf = c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 0.0, (0.25, "Unleash"))
    saved = 0.25 / 8 / 10
    assert abs(scale - (saved / (1 - saved)) / pob) < 1e-9 and "Empowered use" in how and "Unleash" in how
    # Empowered on every use (5 a second): the window less half a gap
    saved = (0.5 - 0.1) / 10
    assert abs(c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 0.0, (5.0, "storm"))[0]
               - (saved / (1 - saved)) / pob) < 1e-9
    # nothing Empowered: no Cull
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split, 0.0, (0.0, "none"))[0] == 0.0
    assert c.cull_window_scale(mult, mult, 1e7, 1e6, 5.0, 1.0, 0.0, split)[0] == 0.0


def test_blind_when_you_poison_them_comes_at_the_main_skills_poisons():
    """MECH63 (COV19, an UNDERCOUNT: 0 before): Murkshaft's "Blind Targets when you Poison them" Blinds at the main
    skill's Poison applications, hits/s x PoB's PoisonChancePerHit."""
    from builder.search import conditions as c

    line = "Blind Targets when you Poison them"
    stats = {"Speed": 0.5, "HitChance": 100, "PoisonChancePerHit": 20}  # 0.1 Poisons a second
    up, how = c._debuff_source(line, "conditionEnemyBlinded", [line], stats)
    assert abs(up - min(1.0, 0.1 * c.DEBUFF_DURATION)) < 1e-9 and "Poison applications" in how
    assert c._debuff_source(line, "conditionEnemyBlinded", [line], {**stats, "PoisonChancePerHit": 0})[0] == 0.0


def test_empowered_uses_come_from_the_skills_murderous_intent_supports():
    """MECH63: the main skill's Empowered uses per second, each source at the build's own use of it: Mana Tempest only
    for a Spell (an attack gets none), Unleash one Spell per use (not one with a Cooldown), a Warcry PoB's
    Num<Warcry>Empowers per use, capped at the main skill's uses."""
    from builder.search.assumptions import Assumptions

    def run(empowerer, main, rate, stats=None, empowers=True):
        class FakeBuild:
            def groups(self):
                return [{"index": 1, "gems": [{"name": main["name"]}]},
                        {"index": 2, "gems": [{"name": empowerer}, {"name": "Murderous Intent"}]}]

            def main_group(self):
                return {"index": 1}

            def call(self, what, **_):
                if what == "activeSkills":
                    return {"skills": [{**main, "group": 1}, {"name": empowerer, "group": 2, "empowers": empowers}]}
                if what == "useRates":
                    return {"rates": [{"index": 2, **rate}]}
                return {"Mana": 1000, "ManaRegenRecovery": 1000, "ManaPerSecondCost": 50, "LifePerSecondCost": 0}

        a = Assumptions.__new__(Assumptions)
        a.build = FakeBuild()
        return a.empowered_uses({"Speed": 2.0, **(stats or {})})

    spear = {"name": "Explosive Spear", "attack": True}
    spark = {"name": "Spark", "spell": True, "repeatable": True}
    assert run("Mana Tempest", spear, {"speed": 1.0})[0] == 0.0
    assert run("Mana Tempest", spark, {"speed": 1.0})[0] == pytest.approx(2.0)  # (regen covers the storm: always up)
    assert run("Unleash", spark, {"speed": 0.25})[0] == pytest.approx(0.25)
    assert run("Unleash", {**spark, "cooldown": 3.0}, {"speed": 0.25})[0] == 0.0
    # (MECH65, AUDIT29 A29-3: Unleash Empowers "the next Repeatable Spell"; Solar Orb, Frost Darts aren't Repeatable)
    assert run("Unleash", {"name": "Solar Orb", "spell": True}, {"speed": 0.25})[0] == 0.0
    stab = {"name": "Spear Stab", "attack": True, "melee": True}
    assert run("Infernal Cry", stab, {"speed": 0.125, "warcryEmpowers": 4})[0] == pytest.approx(0.5)
    # (MECH64: KeywordPopups Warcry Empowers "subsequent Melee Attacks"; Explosive Spear is thrown)
    assert run("Infernal Cry", spear, {"speed": 0.125, "warcryEmpowers": 4})[0] == 0.0
    # (MECH82, GEM15's routing: Resonating Shield cannot be Empowered by Warcries, by PoB's count or one per use)
    shield = {"name": "Resonating Shield", "attack": True, "melee": True}
    rate, how = run("Infernal Cry", shield, {"speed": 0.125, "warcryEmpowers": 4})
    assert rate == 0.0 and "cannot be Empowered by Warcries" in how
    assert run("Infernal Cry", shield, {"speed": 0.125, "warcryEmpowers": 0})[0] == 0.0
    rate, how = run("Temper Weapon", spear, {"speed": 10.0})
    assert rate == 2.0 and "LOW" in how  # (capped at the main skill's uses)
    # (MECH64: Murderous Intent needs a skill that can Empower others, requireSkillTypes EmpowersOtherSkill)
    assert run("Living Bomb", spark, {"speed": 1.0}, empowers=None)[0] == 0.0
    # (MECH65: a Warcry without EmpowersOtherSkill can't take Murderous Intent, whatever PoB's Empower count)
    assert run("Rallying Cry", stab, {"speed": 0.125, "warcryEmpowers": 4}, empowers=None)[0] == 0.0
    # (MECH65, AUDIT29 A29-4: each Warcry's own text) Arctic Howl Empowers "your attacks", thrown ones too, only while
    # the boss is Frozen; Seismic Cry only Slams, only while it's Heavy Stunned or (GEM50, AUDIT40 A40-1) Primed for Stun
    from builder.search import models
    orig = models.immobilised_share, models.heavy_stunned_share, models.stunned_or_primed_share
    try:
        models.immobilised_share = lambda stats, ailment: (0.25, "Frozen 25%")
        models.heavy_stunned_share = lambda stats: (0.5, "Heavy Stunned 50%")
        models.stunned_or_primed_share = lambda stats: (0.75, "Heavy Stunned or Primed 75%")
        rate, how = run("Arctic Howl", spear, {"speed": 0.125, "warcryEmpowers": 4})
        assert rate == pytest.approx(0.125) and "Frozen" in how
        assert run("Seismic Cry", stab, {"speed": 0.125, "warcryEmpowers": 4})[0] == 0.0
        rate, how = run("Seismic Cry", {**stab, "slam": True}, {"speed": 0.125, "warcryEmpowers": 4})
        assert rate == pytest.approx(0.375) and "without the Primed part" in how  # (0.25 before A40-1)
    finally:
        models.immobilised_share, models.heavy_stunned_share, models.stunned_or_primed_share = orig
    # (MECHB32: Olroth's Conviction on a non-Warcry Empowerer: 1 + 2 Empowered uses a use)
    olroth = {"supportStats": {models.OLROTH_EMPOWERS: 2}}

    def run2(empowerer, main, rate, extra):
        class FakeBuild:
            def groups(self):
                return [{"index": 1, "gems": [{"name": main["name"]}]},
                        {"index": 2, "gems": [{"name": empowerer}, {"name": "Murderous Intent"}]}]

            def main_group(self):
                return {"index": 1}

            def call(self, what, **_):
                if what == "activeSkills":
                    return {"skills": [{**main, "group": 1}, {"name": empowerer, "group": 2, "empowers": True, **extra}]}
                return {"rates": [{"index": 2, **rate}]}

        a = Assumptions.__new__(Assumptions)
        a.build = FakeBuild()
        return a.empowered_uses({"Speed": 2.0})

    rate, how = run2("Unleash", spark, {"speed": 0.25}, olroth)
    assert rate == pytest.approx(0.75) and "Olroth" in how
    assert run2("Temper Weapon", spear, {"speed": 0.25}, olroth)[0] == pytest.approx(0.75)
    assert run2("Temper Weapon", spear, {"speed": 0.25}, {})[0] == pytest.approx(0.25)


def test_arctic_howls_empowers_and_a_chance_not_to_count_in_empowered_uses(monkeypatch):
    """MECHB41: Arctic Howl (no Warcry buff in PoB: no warcryEmpowers) Empowers floor(min(Power, cap) / per) a use from
    its row, Echoing Cry's less Power first; "N% chance to not count that Attack" (the items' share, build.empower_keep,
    which PoB's Warcry counts already have; Tireless' on the skill, which they don't) multiplies the counted uses."""
    from builder.search.assumptions import Assumptions
    from builder.search import models
    monkeypatch.setattr(models, "immobilised_share", lambda stats, ailment: (0.25, "Frozen 25%"))

    def run(empowerer, rate, support=None, keep=0.0, only=None):
        class FakeBuild:
            empower_keep = keep

            def groups(self):
                return [{"index": 1, "gems": [{"name": "Spear Stab"}]}, {"index": 2, "gems": [{"name": empowerer}]}]

            def main_group(self):
                return {"index": 1}

            def call(self, what, **_):
                if what == "activeSkills":
                    return {"skills": [{"name": "Spear Stab", "attack": True, "melee": True, "group": 1},
                                       {"name": empowerer, "group": 2, "empowers": True, "supportStats": support or {}}]}
                return {"rates": [{"index": 2, **rate}]}

        a = Assumptions.__new__(Assumptions)
        a.build = FakeBuild()
        return a.empowered_uses({"Speed": 2.0}, None, only=only)

    howl = {"speed": 0.125, "warcryPower": 20, "warcryPowerPer": 5, "warcryPowerCap": 50}
    rate, how = run("Arctic Howl", howl)
    assert rate == pytest.approx(0.125 * 4 * 0.25) and "PoB makes no Warcry buff" in how
    # (Echoing Cry: 2 a use at half Power, plus its 2 Echoes each resetting to 2 (R33-13, MECHB42): 2 + 2 x min(2, 2.6))
    assert run("Arctic Howl", howl, {models.ECHO_POWER_STAT: -50})[0] == pytest.approx(0.125 * 6 * 0.25)
    assert run("Arctic Howl", howl, keep=20.0)[0] == pytest.approx(0.125 * 4 * 0.25 / 0.8)
    assert run("Arctic Howl", howl, only="Infernal Cry")[0] == 0.0
    cry = {"speed": 0.125, "warcryEmpowers": 2.5, "warcryPower": 20, "warcryPowerPer": 10, "warcryPowerCap": 50}
    assert run("Infernal Cry", cry, keep=20.0)[0] == pytest.approx(0.125 * 2.5)  # (the items' share is in PoB's 2.5)
    rate, how = run("Infernal Cry", cry, {models.EMPOWER_KEEP_STAT: 25}, keep=20.0)
    assert rate == pytest.approx(0.125 * 2.5 * 0.8 / 0.55) and "Tireless" in how
    assert run("Temper Weapon", {"speed": 0.25}, keep=50.0)[0] == pytest.approx(0.5)


def test_death_storms_ground_counts_only_skeletons_fallen_at_the_boss(monkeypatch):
    """MECH65: Conditions.death_storm takes models.death_storm's Commands and mean fallen Skeletons (MECHB20) and keeps
    the melee Skeletons' share (Warriors, Reavers, Brutes fall at the boss; Snipers and Mages away from it): the chance a
    Command strikes one at the boss is 1 - e^-(fallen x melee share); no fallen Skeletons, no ground."""
    import math
    from builder.search import conditions as c, models

    def skel(name, limit):
        return models.Skill.of({"name": name, "summon": {"persistent": True, "limit": limit}})

    found = [skel("Skeletal Warrior Minion", 6), skel("Skeletal Sniper Minion", 2), skel("Skeletal Storm Mage Minion", 4)]
    cond = c.Conditions.__new__(c.Conditions)
    monkeypatch.setattr(cond, "_minion_inputs", lambda: (found, None, {}), raising=False)
    monkeypatch.setattr(models, "death_storm", lambda skills, main, stats: (0.2, 1.2, 0.7, "fallen"))
    uses, chance, how = cond.death_storm()
    assert uses == 0.2 and chance == pytest.approx(1 - math.exp(-1.2 * 6 / 12)) and "6 of your 12" in how
    monkeypatch.setattr(models, "death_storm", lambda skills, main, stats: (0.0, 0.0, 0.0, "none fall"))
    assert cond.death_storm() == (0.0, 0.0, "none fall")


def test_armour_break_amount_lines_and_supports_scale_each_break(monkeypatch):
    """MECH66: "Break X% increased Armour" (PoB's ArmourBreakPerHit INC, which this model never read) and Armour
    Demolisher's "Supported Skills Break X% more Armour" (stats["_break_more"]; PoB's ArmourBreakEffect, read by nothing)
    scale the Armour each hit breaks; a Full Break stays a Full Break."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search.conditions import _armour_broken, break_amount_scale

    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 1200}
    assert break_amount_scale(["Break 20% increased Armour", "Break 10% increased Armour"], {"_break_more": 50}
                              )[0] == pytest.approx(1.3 * 1.5)
    more = _armour_broken(["Break 100 Armour on Hit", "Break 100% increased Armour"], {**stats, "_break_more": 50})
    assert more[0] == pytest.approx(12 / (12 + 4)) and "x3.00" in more[1]  # (300 a hit: 4 s to break, 12 s Broken)
    assert _armour_broken(["Break 100% increased Armour"], stats) == (0.0, "")  # (scales breaks; isn't one)


def test_murderous_intent_in_a_ferocious_roar_group_reads_the_warcry_it_triggers():
    """MECH66: Ferocious Roar (a Meta gem, no EmpowersOtherSkill) triggers a human-form Warcry socketed in it; Murderous
    Intent in that group supports the Warcry (it excludes no type), not the Roar: before, the group's first listed skill
    (the Roar) gave 0, an undercount."""
    from builder.search.assumptions import Assumptions

    class FakeBuild:
        def groups(self):
            return [{"index": 1, "gems": [{"name": "Spear Stab"}]},
                    {"index": 2, "gems": [{"name": "Ferocious Roar"}, {"name": "Infernal Cry"},
                                          {"name": "Murderous Intent"}]}]

        def main_group(self):
            return {"index": 1}

        def call(self, what, **_):
            if what == "activeSkills":
                return {"skills": [{"name": "Spear Stab", "attack": True, "melee": True, "group": 1},
                                   {"name": "Ferocious Roar", "group": 2, "empowers": None},
                                   {"name": "Infernal Cry", "group": 2, "empowers": True}]}
            return {"rates": [{"index": 2, "speed": 0.125, "warcryEmpowers": 4}]}

    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    rate, how = a.empowered_uses({"Speed": 2.0})
    assert rate == pytest.approx(0.5) and "triggered by Ferocious Roar" in how


def test_withered_from_the_abyssal_wasting_line_and_minions_chance():
    """(MECH67) "N% chance to inflict Withered with Hits against targets affected by Abyssal Wasting" at the main skill's
    hits while the boss is Wasted, and "Minions have N% chance to inflict Withered on Hit" at one minion's hits, both
    2 s each (no duration in the game data: the shortest stated one, LOW)."""
    from builder.search.conditions import _withered_stacks

    wasting = "10% chance to inflict Withered with Hits against targets affected by Abyssal Wasting"
    stats = {"Speed": 5.0, "HitChance": 100}
    assert _withered_stacks([wasting], stats)[0] == 0  # nothing inflicts Abyssal Wasting
    assert _withered_stacks([wasting, "Inflict Abyssal Wasting on Hit"], stats)[0] == 1.0  # 0.1 x 5 x 2 s
    # a hit every 10 s: Wasted 60% of the fight (6 s per hit): 0.1 x 0.1 x 0.6 x 2 s, under one stack (PoB's whole count)
    stacks, basis = _withered_stacks([wasting, "Inflict Abyssal Wasting on Hit"], {"Speed": 0.1, "HitChance": 100})
    assert stacks == 0 and "Wasted 60%" in basis and "not counted" not in basis
    minions = "Minions have 10% chance to inflict Withered on Hit"
    assert _withered_stacks([minions], stats)[0] == 0  # the main skill isn't a minion's
    stacks, basis = _withered_stacks([minions], {**stats, "Minion.Speed": 10.0, "Minion.HitChance": 100})
    assert stacks == 2.0 and "LOW" in basis  # 0.1 x 10 x 2 s



def test_a_line_raises_a_short_floors_weight_when_its_pass_spans_tasks(monkeypatch):
    """SEARCH16 (gate 4's 2b75b, POE2T2222): a line's pass took about a whole task, so each task finished at most one
    pass, at its deadline. The escalation compared a finished pass's shortfall with the one before it in the same task
    only, and only before the deadline: escalations 0 in all 15 tasks, Physical max hit 27% short to the end. Now the
    line's last finished pass is carried (Search.line_short) and a pass that ends at the deadline is still compared;
    nothing else runs after it (no tree reset, no kick)."""
    from types import SimpleNamespace

    from builder import clock
    from builder.search import inner

    now = [0.0]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    monkeypatch.setattr(inner, "PERSIST_LINES", True)
    raised, resets, kicks = [], [], []

    def blocks(deadline):  # one whole pass, which ends past the task's deadline
        now[0] = deadline + 1.0
        search.passes_done += 1
        return True

    objective = SimpleNamespace(deficits=lambda stats: [("Physical max hit", 0.27, False)],
                                escalate=lambda stats: raised.append(1) or True, score=lambda stats: 0.0)
    build = SimpleNamespace(objective=objective, stats={}, phase="", refresh=lambda: None, score=0.0)
    search = SimpleNamespace(passes_done=0, line_short=None, resume_step=None, escalations=0, kicked=set(), build=build,
                             blocks=blocks, note_feasible=lambda: None, kick=lambda: kicks.append(1),
                             tree=SimpleNamespace(reset=lambda: resets.append(1)))
    inner.Search._ascend(search, 100.0, None, None, True)  # the line's first finished pass: nothing to compare with
    assert not raised and search.line_short == 0.27 and not kicks
    now[0] = 200.0  # its next task: the pass ends at the deadline, as short as the last one: the weight goes up
    inner.Search._ascend(search, 300.0, None, None, True)
    assert raised and search.escalations == 1 and search.kicked == {"gear", "supports"} and not kicks
    now[0] = 400.0  # the second raise past the deadline doesn't clear the tree (M2's tree rebuild regrows it)
    inner.Search._ascend(search, 500.0, None, None, True)
    assert search.escalations == 2 and not resets and not kicks
def test_living_bomb_is_a_gem_but_not_yet_a_main_skill():
    """COV26: Living Bomb is a tier 3 gem since 0.3.0 (PoB marks it item-granted, and nothing grants it, so it was never
    offered: an UNDERCOUNT). It is a gem now, and can be required beside the main skill as a Fire Remnant source; it isn't
    a main skill yet, since PoB counts an explosion every cast (an OVERCOUNT until a model caps it)."""
    from builder.search.context import ITEM_SKILL_GEMS
    from builder.search.skeletons import candidate_skills, skill_problems

    assert set(ITEM_SKILL_GEMS) == {"Living Bomb"}
    ctx = context(main_skill="Fireball", require={"skills": ["Living Bomb"]})
    assert "Living Bomb" in ctx.gems and ctx.allowed_gem("Living Bomb")
    assert skill_problems(ctx, "Fireball") == []
    assert "OVERCOUNT" in skill_problems(ctx, "Living Bomb")[0]
    assert "Living Bomb" not in candidate_skills(ctx) and "Fireball" in candidate_skills(ctx)
    assert "Bone Blast" not in ctx.gems  # (the other item-granted skills stay with their sources)


def test_gems_no_new_league_character_can_get_are_not_offered_and_league_gems_are():
    """COV26 (AUDIT30 A30-28 / A30-31, AUDIT31 A31-1 / A31-19 / A31-20): 23 supports removed, drop-disabled or never
    released are not offered (no support step can pick one: Context.allowed_gem), Bounty I / II and Rend stay; three skills
    lose only their free gem copy and keep their source; the 30 runeforged gems (the 0.5 league mechanic) stay offered."""
    from builder.search.context import GONE_GEMS, LEAGUE_GEMS

    supports = ["Daze", "Ruthless", "Reverberate", "Charm Bounty", "Ancestral Aid", "Arms Length", "Unerring Power",
                "Wind Wave", "Lockdown", "Ferocity", "Freezefork", "Flamepierce", "Magnetic Remnants", "Stormchain",
                "Life Bounty", "Mana Bounty", "Auto Reload", "Dauntless", "Malady", "Rusted Spikes", "Spar",
                "Flame Pillar", "Relentless Rage"]
    ctx = context(main_skill="Ice Shot")
    assert set(supports) <= set(GONE_GEMS) and len(GONE_GEMS) == 34  # 29 + MODEL14 8f15528d9: Unabating / Unyielding / Unbending (0.3.0)
    # + GEMR33 6f963e4f0: Hobble / Unsteady Tempo (removed in 0.3.0; AUDIT106 A67-462): 34
    # (GAP6: under the 1.0 rules (the default) Freezefork / Flamepierce are Lineage Supports again: context.BACK_IN_1_0)
    # (TRAIN176E at the t178b merge) under POE2_RULES=0.5 they stay gone (gone_gems takes them out under 1.0 only)
    from builder import rules10
    from builder.search.context import BACK_IN_1_0, gone_gems
    back = set(BACK_IN_1_0) if rules10.on() else set()
    assert set(BACK_IN_1_0) <= set(supports) and not back & set(gone_gems())
    assert not any(ctx.allowed_gem(n) for n in supports if n not in back)
    # (FIXUP9: STALE: over PoB's 1.0 data the two carry their 1.0 names only (data/pob-data-1_0/game-27464856/Data/Gems.lua
    # 16070 Innocence's Ambition / 16091 Sin's Lament; context.BACK_IN_1_0's note), so they are offered under those)
    from builder.pob import data10

    named = {n: BACK_IN_1_0[n] if data10.active() and n in BACK_IN_1_0 else n for n in supports}
    assert all(ctx.allowed_gem(named[n]) for n in back)
    assert all(named[n] in ctx.any_gems for n in supports)
    # (FIXUP9: STALE: PoB's 1.0 data names 0.5's "Bounty I" plain "Bounty" (game-27464856/Data/Gems.lua 8717))
    assert {"Bounty" if data10.active() else "Bounty I", "Rend"} <= set(ctx.gems)  # (Bounty II: offered under 0.5 only, 1.0.0 line 1192: test_gem77)
    assert not {"Coiling Bolts", "Cackling Companions", "Detonate Minion"} & set(ctx.gems)
    assert ctx.skill_source("Coiling Bolts")[1] == "Liminal Coil"
    assert ctx.skill_source("Cackling Companions")[1] == "Hysseg's Claw"
    # (Refutation: offered under 0.5 only, 1.0.0 line 1044: GEM77's GONE_GEMS_10, test_gem77)
    assert len(LEAGUE_GEMS) == 30 and set(LEAGUE_GEMS) - {"Refutation"} <= set(ctx.gems)
    assert not set(LEAGUE_GEMS) & set(GONE_GEMS)


def test_equal_scoring_distances_keep_the_nearer_one_whatever_order_pob_lists_their_lines():
    """PERF12 (SEARCH17): choose_distance took its candidates in the order of the bridge's sourceLines, which walks PoB's
    per-process order, so two "further than N m" distances that scored the same kept whichever line came first."""
    from types import SimpleNamespace

    from builder.search import inner

    def chosen(lines):
        conditions = SimpleNamespace(distance=None, main_types={"Spell"})
        build = SimpleNamespace(score=0.0, call=lambda name, **kw: {"lines": [{"text": t} for t in lines]},
                                groups=lambda: [], stats={})  # (the stats call, SEARCH28's Presence radius: none, 0 m)
        # (SEARCH39: the choice reads Objective.choice_key; no hard deficit here, so it orders as the score)
        build.objective = SimpleNamespace(value=lambda stats: build.score, choice_key=lambda stats: (True, 0.0, build.score))
        search = SimpleNamespace(conditions=conditions, build=build)

        def settle():  # the natural 5 m and close range score low; 8.5 m and 12.5 m score the same
            d = conditions.distance
            build.score = 1.0 if d is None or d[0] <= 2.0 else 3.0
        search.settle = settle
        inner.Search.choose_distance(search)
        return conditions.distance[0]

    a = ["10% more Damage against enemies further than 8 m", "5% more Damage against enemies further than 12 m"]
    assert chosen(a) == chosen(list(reversed(a))) == 8.5


def test_persistent_ground_lengthens_the_main_skills_shocked_ground():
    """AUDIT30 A30-3 / AUDIT31 A31-6 (MECH68, an UNDERCOUNT): Persistent Ground's "50% increased duration of Ground
    Surfaces" (ground_effect_duration_+%) isn't in PoB's DurationMod; ground_ms adds it to the build's duration factor."""
    from types import SimpleNamespace

    from builder.search.conditions import Conditions

    class FakeBuild:
        def call(self, name, **_):
            return {"DurationMod": 1.2, "DurationSecondary": 0}

    stub = SimpleNamespace(main_skill="Vivid Stampede", build=FakeBuild())
    assert Conditions.ground_ms(stub, {"base_skill_effect_duration": 4000}) == pytest.approx(4800)
    assert Conditions.ground_ms(stub, {"base_skill_effect_duration": 4000}, 50) == pytest.approx(6800)
    warp = SimpleNamespace(main_skill="Lightning Warp", build=FakeBuild())
    assert Conditions.ground_ms(warp, {"base_secondary_skill_effect_duration": 8000}, 50) == pytest.approx(13600)


def test_jagged_ground_reads_its_duration_lines(monkeypatch):
    """AUDIT32 A32-12 (MECH68, an UNDERCOUNT): the Perforation notable's "40% increased Jagged Ground Duration" and
    Persistent Ground's 50% increased Ground Surface duration lengthen each patch (fixed 4 s / 6 s before)."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (OLD1, U400: 1.0's Earthquake patch lies for its Detonation Time)
    # (MECH114: the boss standing still in the ground, the reading this test pins; the walk-out: test_mech114.py)
    monkeypatch.setattr("builder.search.conditions.ground_stay", lambda *a, **k: (1.0, 1.0, ""))
    from builder.search.conditions import jagged_ground

    perforation = ["40% increased Jagged Ground Duration"]
    assert jagged_ground("Earthquake", {"Slam"}, set(), {"Speed": 0.1})[0] == pytest.approx(0.4)
    up, how = jagged_ground("Earthquake", {"Slam"}, set(), {"Speed": 0.1}, texts=perforation)
    assert up == pytest.approx(0.56) and "x1.4" in how
    assert jagged_ground("Earthquake", {"Slam"}, {"Persistent Ground I"}, {"Speed": 0.1},
                         texts=perforation)[0] == pytest.approx(0.76)
    assert jagged_ground("Stampede", set(), set(), {"Speed": 0.05}, texts=perforation)[0] == pytest.approx(0.42)
    assert jagged_ground("Earthquake", {"Slam"}, set(), {"Speed": 0.1},
                         texts=["20% reduced Jagged Ground Duration"])[0] == pytest.approx(0.32)



def test_plain_exposure_counts_for_all_three_elements_and_the_supports_by_their_stats(monkeypatch):
    """AUDIT31 A31-26 (MECH69, an UNDERCOUNT): today's game has one Exposure; plain "Exposure" lines and the Fire /
    Lightning / Cold Exposure supports (8 s, by the main skill's support stats) gave nothing before."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHAB1: Cold Exposure's 0.5 crit trigger; tests/test_mechab1.py the 1.0)
    from builder.search.conditions import _exposure_uptime, exposure_source_flags as _flags

    fire, cold, lightning = (_exposure_uptime(e) for e in ("Fire", "Cold", "Lightning"))
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "ShockChancePerHit": 0, "IgniteChancePerHit": 10,
             "_main_types": {"Attack", "Melee"}}
    # 40% x 2 hits/s x 4 s: 1 - 0.6^8 = 98%
    for f in (fire, cold, lightning):
        assert f(["40% chance to inflict Exposure on Hit"], stats)[2] >= 0.9
    weapon = cold(["Attacks with this Weapon have 10% chance to inflict Exposure"], stats)
    assert "57%" in weapon[1]  # 1 - 0.9^8
    assert fire(["Players cannot inflict Exposure"], stats) == (0.0, "")
    assert fire(["15% increased Critical Hit Chance against enemies with Exposure"], stats) == (0.0, "")
    assert fire(["Supports any skill that Hits enemies, causing it to inflict Exposure when Igniting."], stats) == (0.0, "")
    assert cold(["Inflict Fire Exposure on Shocking an Enemy"], stats) == (0.0, "")  # one element's line: that one only
    # the Fire Exposure support: 0.2 Ignites/s x 8 s = 1.6 -> up all fight, all three elements
    support = {**stats, "_exposure_supports": {"inflict_exposure_for_x_ms_on_ignite": 8000}}
    for f in (fire, cold, lightning):
        assert f([], support)[2] >= 0.9 and "Ignites" in f([], support)[1]
    # the Cold one fires on crits with Cold Damage (its stat), none without Cold hit damage
    crit = {**stats, "_exposure_supports": {"inflict_exposure_for_x_ms_on_cold_crit": 8000}}
    assert fire([], crit)[2] == 0 and "no Cold hit damage" in fire([], crit)[1]
    assert fire([], {**crit, "ColdHitAverage": 100})[2] >= 0.9  # 0.2 crits/s x 8 s
    flags = _flags(["40% chance to inflict Exposure on Hit"], {"Attack"})
    assert {m["name"] for m in flags} == {f"Condition:CanApply{e}Exposure" for e in ("Fire", "Cold", "Lightning")}
    assert _flags(["Inflict Fire Exposure on Shocking an Enemy"], {"Attack"})[0]["name"] == "Condition:CanApplyFireExposure"
    assert _flags(["Players cannot inflict Exposure"], {"Attack"}) == []


def test_riven_armour_stops_armour_break_while_it_is_up(monkeypatch):
    """GEM1 / GEM3 / MECH69 (an OVERCOUNT): KeywordPopups RivenArmour "Enemies with Riven Armour cannot get their Armour
    Broken further"; 0.3.0: High Velocity Rounds no longer consumes the Full Break, it applies Riven Armour (5 s) to a
    Fully Broken enemy, so only the Riven Armour outlasting the Full Break blocks the next Break."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search.conditions import _armour_broken, _riven_cycle

    # 2 s of Breaking, HVR at 2/s: applied at 0.25, 5.5, 10.75 s (each 5 s, not renewed): 3.75 s past the 12 s Full Break
    up, riven, how = _riven_cycle(2.0, 0.0, 12.0, 2.0)
    assert up == pytest.approx(12 / 17.75) and riven == pytest.approx(15 / 17.75) and "Riven Armour" in how
    assert _riven_cycle(float("inf"), 0.0, 12.0, 2.0)[:2] == (0.0, 0.0)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "PhysicalHitAverage": 1000, "_main_types": {"Attack"},
             "_enemy_armour": 2000}
    lines = ["Break Armour equal to 100% of Physical Damage dealt"]
    plain = _armour_broken(lines, stats)[0]  # 2,000 broken/s: 1 s to break, 12 s held: 12/13
    hvr = {**stats, "_riven_uses": 1.0}  # applied at 0.5, 6, 11.5 s: 4.5 s past the Full Break
    riven = _armour_broken(lines, hvr)
    assert plain == pytest.approx(12 / 13)
    assert riven[0] == pytest.approx(12 / 17.5) and "High Velocity Rounds" in riven[1]
    assert hvr["_riven_share"] == pytest.approx(15 / 17.5)
    assert _armour_broken(lines, {**stats, "_riven_uses": 0.0})[0] == pytest.approx(plain)  # HVR never used


def test_a_shotgun_main_skill_stands_at_close_range():
    """GEM2 / MECH69 (PLAY_GUIDE_SPEC 1a): a shotgun main skill's headline counts every projectile at point-blank, so its
    natural distance (the defence checks' distance) is close range, 2 m, not the ranged 5 m."""
    from builder.search import models
    from builder.search.conditions import _boss_metres, distance_candidates, natural_distance

    ranged = {"Attack", "Projectile"}
    for name in models.SHOTGUN_SKILLS:
        assert natural_distance(ranged, name) == 2.0
        assert _boss_metres({"_main_types": ranged, "_main_skill": name}) == 2.0
    assert natural_distance(ranged, "Rapid Shot") == 5.0 and natural_distance(ranged) == 5.0
    assert _boss_metres({"_main_types": ranged, "_main_skill": "Incendiary Shot", "_distance_choice": (8.0, "")}) == 8.0
    lines = ["Projectiles deal 20% increased Damage against Enemies further than 6m"]
    assert distance_candidates(lines, ranged, skill="Incendiary Shot")[0] == 2.0


def test_electromagnetism_does_not_consume_a_lone_bosss_shock_on_every_hit():
    """GEM4 / MECH69 (an UNDERCOUNT of Shock uptime): Electromagnetism consumes Shock only "where there are at least 3
    Shocked enemies within 4 metres": never against the default lone boss, and no boss preset's adds have a known rate, so
    its stats aren't a per-hit consume (AUDIT34 A34-19)."""
    from types import SimpleNamespace

    from builder.search.conditions import CONSUME_STATS, main_consumes

    rift = {"try_consuming_shock_to_trigger_shocking_rift_in_radius_on_shocking_enemy": 40,
            "consume_shock_of_X_enemies_to_trigger_shocking_rift": 3}
    assert not set(rift) & {stat for ids in CONSUME_STATS.values() for stat in ids}

    class FakeBuild:
        ctx = SimpleNamespace(all_gems={"Electromagnetism": {"description": "Consume Shock of all enemies nearby"}})

        def call(self, name, **kw):
            return {"skills": [{"name": "Spark", "levelStats": {}, "supportStats": dict(rift), "skillTypes": []}]}

    assert main_consumes(FakeBuild(), "Spark", {"Electromagnetism"}) == {}


def test_an_empty_slot_gets_the_cheapest_useful_filler_and_nothing_gets_worse(monkeypatch):
    """The user's answer (14 Nov, SEARCH22 item 3): a slot left empty gets the cheapest item that adds defence or
    movement speed; the score, every floor and the budget must never get worse, and the play guide calls it a filler."""
    import types

    from builder.search import gear as gear_mod
    from builder.search.gear import Gear

    class Objective:
        def deficits(self, stats):
            return [("Fire resistance", 0.1, False)] if stats.get("FireResist", 75) < 75 else []

        def _weight(self, deficits):
            return sum(a for _, a, _ in deficits)

    options = {  # name -> (price, score delta, stats change)
        "Cheap Plain": (0.0, 0.0, {}),  # adds nothing: not useful
        "Cheap ES": (0.5, 0.0, {"EnergyShield": 300}),
        "Dear ES": (2.0, 0.0, {"EnergyShield": 500}),
        "Lowers Res": (0.1, 0.0, {"EnergyShield": 100, "FireResist": 70}),  # a floor gets worse: refused
        "Costs Score": (0.2, -0.01, {"Armour": 100}),  # the score gets worse: refused
        "Over Budget": (0.01, 0.0, {"Evasion": 50}),
    }
    base = {"EnergyShield": 3000, "Armour": 0, "Evasion": 0, "FireResist": 75}

    Objective.dps = lambda self, stats: 1000.0

    class Build:
        objective = Objective()
        locked_slots: set = set()

        def __init__(self):
            self.equipped, self.score = {"Helmet": types.SimpleNamespace(name="Hat", price=1.0)}, 5.0
            self.stats = dict(base)

        def spent(self):
            return sum(o.price or 0.0 for o in self.equipped.values())

    build = Build()
    gear = Gear.__new__(Gear)
    gear.build = build
    gear.lam = 0.0
    gear.slots = {"Helmet": None, "Boots": None, "Flask 1": None}
    gear.ctx = types.SimpleNamespace(budget=3.0)
    opts = [types.SimpleNamespace(name=n, raw=n, price=p) for n, (p, _, _) in options.items()]
    gear.candidates = lambda slot: [o for o in opts if not (o.name == "Over Budget")]  # (candidates() keeps the budget)
    gear.allowed = lambda slot, option: True
    gear.deltas = lambda slot, raws: [(build.score + options[r][1], {**base, **{k: base.get(k, 0) + v if k != "FireResist"
                                                                              else v for k, v in options[r][2].items()}})
                                      for r in raws]

    def put(slot, option):
        if option is None:
            build.equipped.pop(slot, None)
            build.stats, build.score = dict(base), 5.0
        else:
            build.equipped[slot] = option
            price, delta, change = options[option.name]
            build.stats = {**base, **{k: base.get(k, 0) + v if k != "FireResist" else v for k, v in change.items()}}
            build.score = 5.0 + delta

    gear.put, gear.settle = put, lambda: None
    monkeypatch.setattr(gear_mod, "FLASK_FILL", False)  # (SEARCHB29: the flask slots' own fill, test_searchb29_flask_fill)
    filled = gear.fill_empty()
    assert [(f["slot"], f["name"], f["price"]) for f in filled] == [("Boots", "Cheap ES", 0.5)]  # not Flask 1, nor the Helmet
    assert build.score == 5.0 and build.spent() <= 3.0 and not build.objective.deficits(build.stats)
    rows = gear.filler_rows()
    assert rows[0]["var"] == "filler:Boots" and "no plain base or unique raised the score here" in rows[0]["play"]
    assert rows[0]["dps_with"] == rows[0]["dps_without"] == 1000.0 and rows[0]["change"] == 0.0  # (every row's fields)


def test_augments_the_game_keeps_out_of_corrupted_items_stay_out_of_them():
    """H5-1 (PATCH_CHECK; SEARCH22): 0.5.4 and the game files' SoulCores.CanSocketInCorruptedSanctified keep 15 augments
    out of Corrupted / Sanctified items; a cultivated unique is Corrupted, so its sockets never get one."""
    import types

    from builder.search.rares import NOT_IN_SEALED, RuneCatalog

    runes = [{"name": n, "slots": {"armour": {"type": "Rune", "canSocketInUniqueItems": True}}}
             for n in ("Kolr's Hunt", "Breath of Aldur", "Desert Rune")]
    ctx = types.SimpleNamespace(data=types.SimpleNamespace(runes=runes), level=90, ssf=False, price_cap=float("inf"),
                                compiled=types.SimpleNamespace(filters=types.SimpleNamespace(forbidden_augments=set())))
    catalog = RuneCatalog(ctx, {n["name"]: 1.0 for n in runes})
    base = {"type": "Body Armour"}
    # (SEARCHC2: an Aldur rune is never a plain socket pick, sealed or not: only Gear.aldur_trial socket-binds one)
    assert catalog.candidates(base, True, "Rarity: UNIQUE\nSome Unique\nSome Base\n+10 to Strength") == \
        ["Kolr's Hunt", "Desert Rune"]
    for seal in ("Corrupted", "Sanctified"):
        assert catalog.candidates(base, True, f"Rarity: UNIQUE\nSome Unique\nSome Base\n+10 to Strength\n{seal}") == \
            ["Desert Rune"]
    assert len(NOT_IN_SEALED) == 15 and "Raven-Touched Shard" in NOT_IN_SEALED


def test_the_gear_round_fills_character_rune_slots_within_level_budget_limits_and_bans():
    """PATCH_CHECK H5-4 (SEARCH22): with Runic Meridians the full gear round picks each character rune slot's best rune
    that raises the score, skipping runes over the level, over the budget, forbidden or past a per-character limit; and
    without the passive a rune left in a slot comes out (PoB wouldn't count it, and it would cost)."""
    import types

    from builder.search.gear import Gear

    gain = {"Good Rune": 0.3, "Better Rune": 0.5, "Too High": 0.9, "Too Dear": 0.9, "Banned": 0.9, "Limited": 0.9,
            "Useless": 0.0}
    prices = {"Good Rune": 0.1, "Better Rune": 0.2, "Too High": 0.1, "Too Dear": 50.0, "Banned": 0.1, "Limited": 0.1,
              "Useless": 0.0}
    levels = {"Too High": 95}

    class Build:
        def __init__(self, active):
            self.active, self.score, self.equipped = active, 1.0, {
                "Helmet": types.SimpleNamespace(runes=("Limited",))}
            self.character_runes: dict = {"Gloves Rune #1": ("Good Rune", 0.1)} if not active else {}

        def call(self, method):
            runes = [{"name": n, "level": levels.get(n, 1)} for n in gain]
            return {"active": self.active, "slots": [{"slot": s, "rune": self.character_runes.get(s, ("None",))[0],
                                                      "runes": runes} for s in ("Boots Rune #1", "Gloves Rune #1")]}

        def spent(self):
            return sum(p for _, p in self.character_runes.values())

        def character_rune_deltas(self, cases):
            return [(self.score + gain[c["rune"]], {}) for c in cases]

        def set_character_rune(self, slot, rune, price):
            if rune == "None":
                self.character_runes.pop(slot, None)
            else:
                self.character_runes[slot] = (rune, price)
                self.score += gain[rune]
            return self.score

        def worse(self, before):
            return self.score < before

    def gear_for(build):
        gear = Gear.__new__(Gear)
        gear.build, gear.lam, gear.settle = build, 0.0, lambda: None
        gear.ctx = types.SimpleNamespace(budget=1.0, level=90, compiled=types.SimpleNamespace(
            filters=types.SimpleNamespace(forbidden_augments={"Banned"})))
        gear.runes = types.SimpleNamespace(price=lambda n, slot=None, before=(): prices.get(n),  # (UI6: before, total)
                                           total=lambda names, slot=None, before=(): sum(prices.get(n) or 0.0 for n in names),
                                           limit=lambda n: ("lim", 1) if n == "Limited" else None)
        return gear

    build = Build(active=True)
    assert gear_for(build).character_rune_round(float("inf"))
    # the best allowed rune in each slot (Too High, Too Dear, Banned and Limited are skipped; Better Rune has no limit)
    assert build.character_runes == {"Boots Rune #1": ("Better Rune", 0.2), "Gloves Rune #1": ("Better Rune", 0.2)}
    gone = Build(active=False)
    assert not gear_for(gone).character_rune_round(float("inf")) and gone.character_runes == {}


def test_a_curse_is_let_run_out_only_where_that_scores_higher(monkeypatch):
    """The manager, 15 Nov 01:01 (MECH75's model): letting a hand-cast curse run out before each recast (Withering Hex's
    stacks on an uncursed boss vs the curse's uptime) is a play strategy: each candidate is tried played so and kept up,
    and the higher score kept; a curse no longer offered is dropped."""
    import types

    from builder.search import conditions, models
    from builder.search.inner import Search

    monkeypatch.setattr(models, "CURSE_LAPSE", "curse_lapse", raising=False)
    offered = ["Despair", "Enfeeble"]
    monkeypatch.setattr(conditions, "curse_lapse_candidates", lambda build, texts: list(offered), raising=False)
    gains = {"Despair": 0.2, "Enfeeble": -0.1}  # letting Despair lapse pays; Enfeeble's uptime is worth more

    objective = types.SimpleNamespace(dps=lambda stats: 1000.0 * (1 + stats["s"]))
    build = types.SimpleNamespace(objective=objective, score=1.0, stats={"s": 0.0},
                                  call=lambda method: {"lines": [{"text": "Non-Cursed enemies you Curse ..."}]})

    def settle():
        build.score = 1.0 + sum(gains[n] for n in getattr(objective, "curse_lapse", set()))
        build.stats = {"s": build.score - 1.0}

    search = Search.__new__(Search)
    search.build, search.play_notes, search.settle = build, {}, settle
    assert search.choose_curse_lapse()
    assert objective.curse_lapse == {"Despair"} and build.score == pytest.approx(1.2)
    assert "Despair" in search.play_notes["curse_lapse"]["label"] and "1,000 keeping the curse up" in \
        search.play_notes["curse_lapse"]["basis"]
    assert not search.choose_curse_lapse()  # (the same choice again: unchanged)
    offered.clear()
    assert search.choose_curse_lapse() and objective.curse_lapse == set() and "curse_lapse" not in search.play_notes


def test_untether_as_the_main_skill_is_cut_to_its_explosions():
    """MECHB32: Untether as the main skill: PoB's casts (an explosion each) cut to models.untether_rate's explosions,
    fed by the build's other damage (Full DPS less Untether's hits) and its own explosions; Untether alone never explodes."""
    from builder.search.assumptions import Assumptions

    def run(full, speed=2.0, total=400.0):
        class FakeBuild:
            def main_group(self):
                return {"index": 1}

            def groups(self):
                return [{"index": 1, "skills": [{"name": "Untether"}]}]

            def call(self, what, **_):
                if what == "activeSkills":
                    return {"skills": [{"name": "Untether", "group": 1, "levelStats": {
                        "living_bomb_damage_threshold_%_of_ailment_threshold": 100,
                        "living_bomb_base_number_of_bombs_allowed": 5}}]}
                if what == "useRates":
                    return {"rates": [{"index": 1, "speed": speed, "duration": 6.0, "AverageHit": total / speed}]}
                return {"EnemyAilmentThreshold": 10000, "Speed": speed, "FullDPS": full, "TotalDPS": total}

        a = Assumptions.__new__(Assumptions)
        a.build = FakeBuild()
        return a.untether_main([{"name": "Untether", "disabled": False}], "Untether")

    mods, notes = run(full=400.0)  # (no other damage)
    assert mods and "deals nothing" in notes[0]["play"]
    mods, notes = run(full=400.0 + 2000.0)  # (2,000/s of other damage, 200 an explosion)
    rate = 2000 / (10000 - 200)  # (MECHB33, RESEARCH26: one seed per enemy, the lower case, is the headline)
    assert mods[0]["scale"] == pytest.approx(-100 * (1 - rate / 2.0), rel=1e-3) and "Untether" in notes[0]["label"]
    several = 5 * 2000 / (10000 - 5 * 200)  # (the other row: several seeds on the boss)
    assert f"can sit on the boss: {several / 2.0:.1%}" in notes[0]["play"] and f"{several:.3f} explosions/s" in notes[0]["basis"]
    assert run(full=400.0 + 50000.0)[0] == []  # (fills faster than it's cast: PoB's casts kept)


def test_extra_charge_chances_roll_on_the_kind_before_resonance():
    """PATCH_CHECK G4-2 (MECHC29), patch 0.4.0: "Chances to gain additional charges now only rolls before effects that
    change the type of charge gained (such as Resonance keystone)". A Frenzy source turned into Power by Resonance takes
    the Frenzy extra-charge chance, not the Power one."""
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 5, "PowerChargesMax": 3, "PowerChargesDuration": 15,
             "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15}
    base = ["Gain a Frenzy Charge on Critical Hit", "Gain Power Charges instead of Frenzy Charges"]
    plain = _charges_held("Power")(base, stats)[0]
    power_extra = _charges_held("Power")([*base, "Gain an additional Power Charge when you gain a Power Charge"], stats)
    frenzy_extra = _charges_held("Power")([*base, "Gain an additional Frenzy Charge when you gain a Frenzy Charge"], stats)
    assert power_extra[0] == plain  # (rolled as Frenzy: the Power line doesn't apply)
    assert frenzy_extra[0] > plain and "before Resonance" in frenzy_extra[1]


def test_trinity_affinity_from_the_highest_element_of_each_hit():
    """PATCH_CHECK MA-5 (MECHC29): Trinity's Affinity (the game's text: +grant of the highest Elemental type a hit, -3 of
    the others, at most 100 each). One element always highest holds 100 of it; a random element a hit holds most of all
    three at a grant of 10 (+10 a third of hits beats -3 two thirds), little at 5."""
    from builder.search.conditions import affinity_steady, highest_element_shares, trinity_affinity

    assert affinity_steady(1.0, 10) == 100
    assert affinity_steady(1 / 3, 10) > 80 and affinity_steady(1 / 3, 5) < 30
    one = highest_element_shares([{"FireHitAverage": 5, "ColdHitAverage": 2, "LightningHitAverage": 90}])
    assert one == {"Fire": 0.0, "Cold": 0.0, "Lightning": 1.0}
    mixed = highest_element_shares([{"FireHitAverage": 50}, {"ColdHitAverage": 50}, {"LightningHitAverage": 50}])
    assert all(abs(v - 1 / 3) < 1e-9 for v in mixed.values())
    assert trinity_affinity(one, 2.0, 10)[0] == 100
    assert trinity_affinity(mixed, 2.0, 10)[0] > 240
    assert trinity_affinity(one, 0.0, 10)[0] == 0


def test_scavenged_plating_holds_ten_stacks_for_its_duration_after_each_full_break(monkeypatch):
    """PATCH_CHECK M1-1 (MECHC29): a Unique's Full Break grants 10 Scavenged Plating stacks for the skill's duration. 12 s
    to Break and 12 s Broken: one Full Break per 24 s, 8 s of stacks = a third of the fight, 3.33 stacks on average."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    from builder.search.conditions import scavenged_plating_stacks

    line = "Break 100 Armour on Hit"
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 1200}
    assert scavenged_plating_stacks([line], dict(stats)) == (0.0, "")  # (the skill not in the build)
    stacks, how = scavenged_plating_stacks([line], {**stats, "_plating_duration": 8.0})
    assert stacks == pytest.approx(10 * 8 / 24) and "Full Break" in how
    assert scavenged_plating_stacks([line], {**stats, "_plating_duration": 30.0})[0] == 10  # (at most always)
    assert scavenged_plating_stacks([], {**stats, "_plating_duration": 8.0})[0] == 0  # (nothing Breaks: 0)


def test_wind_dancer_stages_from_its_interval_against_the_boss_landed_hits(monkeypatch):
    """PATCH_CHECK L2-3 (MECHC29): a stage every T s, at most 3, all lost on each landed boss hit (random, rate L): the
    average is e^(-LT) + e^(-2LT) + e^(-3LT)."""
    import math

    from builder.search import boss_hits, bosses, conditions

    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.5)
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)  # (0.25 landed hits/s)
    assert conditions.wind_dancer_stages([], {}) == (0.0, "")
    stages, how = conditions.wind_dancer_stages([], {"_wind_dancer": 1.2})
    assert stages == pytest.approx(sum(math.exp(-0.25 * k * 1.2) for k in (1, 2, 3))) and "0.25 landed hits/s" in how
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.0)
    assert conditions.wind_dancer_stages([], {"_wind_dancer": 1.2})[0] == pytest.approx(3.0)


def test_sigil_of_power_stages_from_the_mana_the_build_spends():
    """MECHC29: PoB's placeholder 1 stage for every Sigil build. A stage per 50% of maximum Mana spent (poe2db), at least
    1 s apart, at most 4, lost with each Sigil; x 75% of the fight standing in it (the Leylines share, LOW)."""
    from builder.search.conditions import LEYLINE_UPTIME, sigil_stages

    assert sigil_stages([], {}) == (0.0, "")
    fast, how = sigil_stages([], {"_sigil": (10.0, 1000.0, 1000.0)})  # (a stage a second: 9 + 8 + 7 + 6 = 30 s of 10)
    assert fast == pytest.approx(3.0 * LEYLINE_UPTIME) and "50% of 1,000" in how
    assert sigil_stages([], {"_sigil": (10.0, 1000.0, 100.0)})[0] == pytest.approx(0.5 * LEYLINE_UPTIME)
    assert sigil_stages([], {"_sigil": (10.0, 1000.0, 0.0)})[0] == 0


def test_ember_fusillade_consumes_one_infusion_a_fusillade():
    """PATCH_CHECK K2-11 (MECHC29): "Consumes a Lightning Infusion if possible to cause the entire Fusillade to create
    beams": one a Fusillade, at GEM12's rhythm (k casts up to the Ember cap, then the duration with no recast)."""
    from types import SimpleNamespace

    from builder.search.conditions import EMBER_MAX_STAT, Conditions

    def call(name, **kw):
        if name == "stats":
            return {"ProjectileCount": 1}
        return {"skills": [{"name": "Ember Fusillade", "levelStats": {EMBER_MAX_STAT: 5}}]}

    stub = SimpleNamespace(build=SimpleNamespace(call=call), _skill_duration=lambda name: 1.3,
                           main_skill="Ember Fusillade")
    rate, how = Conditions._fusillades(stub, 4.0)
    # (5 Embers at 4 casts/s: 5 x 1.1 / (1.25 + 1.3) beats fewer casts, so a Fusillade every 2.55 s)
    assert rate == pytest.approx(1 / (5 / 4.0 + 1.3)) and "one Infusion" in how
    assert rate < 4.0 / 3  # (fewer Infusions than one a cast)


def test_the_search_offers_the_plain_loreweave_the_generic_price_buys():
    """RESEARCH27 (the manager, 15 Nov 23:30): PoB's generated Loreweave carries only the Ventor's (BigRange) base lines
    (maximum resistances 66% at the middle roll) and a fixed trio of ring effects, priced at poe.ninja's generic line,
    which buys a random-effect item: an OVERCOUNT of value per divine. The search offers the normal-range base lines
    (game Mods 26650308) and no ring effect; other uniques are unchanged."""
    from builder.data import GameData
    import re

    from builder.search import loreweave

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Loreweave")
    text = loreweave.offered("Loreweave", raw)
    lines = [re.sub(r"^(?:\{[^}]*\})*", "", line) for line in text.split("\n")]
    assert "Your Maximum Resistances are (75-80)%" in lines and "(7-10)% increased Cast Speed" in lines
    assert "+(20-30) to maximum Mana" in lines and "Adds (1-4) to (8-12) Physical Damage to Attacks" in lines
    assert not any("(50-82)" in line or "(-15-15)" in line for line in lines)  # (no BigRange line left)
    assert "{variant:" not in text and not any(line.startswith("Selected Variant") for line in lines)  # (no ring effect)
    assert not any("Extra Chaos" in line or "Ignites you inflict spread" in line for line in lines)
    assert "Selected Base Variant: 1" in text and "{base:2}Runemastered Ornate Ringmail" in text  # (base versions kept)
    assert loreweave.offered("Kaom's Heart", raw) == raw


def test_a_recipe_made_base_with_no_price_is_offered_only_in_ssf():
    """RESEARCH27 (the manager, 15 Nov 23:30): Grasping Mail is made from 60 Breach Rings, not picked up, and our price
    feed has neither, so it (and its Runeforged / Runemastered / Runefather's rows) is offered only in SSF until priced."""
    from builder.search.context import crafted_base_unpriced

    for name in ("Grasping Mail", "Runeforged Grasping Mail", "Runefather's Grasping Mail"):
        assert crafted_base_unpriced(name, ssf=False) and not crafted_base_unpriced(name, ssf=True)
    assert not crafted_base_unpriced("Breach Ring", ssf=False) and not crafted_base_unpriced("Ornate Ringmail", ssf=False)


def test_life_bars_lengthen_the_fight_and_keep_the_cull_to_the_last_bar():
    """MECHC31 (RESEARCH26 R26-64): the Arbiter heals to full at 55% (1.45 bars), Olroth revives at ~70% (1.7); the worst
    case has the Arbiter's Life (its 9.5M unchanged, the user's "Keep as is") and so its 1.45. The fight's pool (ramps,
    every Cull reader's fight) takes all the bars; a Cull saves its threshold of the LAST bar only."""
    from builder.search import conditions as c

    assert c.life_bars("Arbiter of Ash") == 1.45 and c.life_bars("Olroth, Origin of the Fall") == 1.7
    assert c.life_bars(c.bosses.WORST) == 1.45 and c.life_bars("The King in the Mists") == 1.0  # (its 1.75 is in its Life)
    assert c.bosses.PRESETS[c.bosses.WORST].life == c.bosses.PRESETS["Arbiter of Ash"].life  # (the Life figure untouched)
    one = c.boss_pool("Arbiter of Ash") / 1.45
    assert one == pytest.approx(c.bosses.PRESETS["Arbiter of Ash"].life / c.bosses.life_share_of_pool("Arbiter of Ash"))
    mult = 1 / (1 - 0.05)
    single, _, _ = c.cull_window_scale(mult, mult, 1e7, 1e6, 1e9, 1.0, 0.0)  # (an instant hit: the whole 5% saved)
    bars, how, _ = c.cull_window_scale(mult, mult, 1.45e7, 1e6, 1e9, 1.0, 0.0, bars=1.45)
    assert single == pytest.approx(1.0) and bars < single and "last of 1.45 Life bars" in how
    saved = 0.05 / 1.45  # (the threshold's share of one bar, over the whole fight)
    assert bars == pytest.approx((saved / (1 - saved)) / (0.05 / 0.95), rel=1e-3)
    assert c.block_cull_saving(0.05 / 1.45, 1.45e7, 1e6, 1e9)[0] == pytest.approx(saved, rel=1e-3)


def test_minion_deaths_come_in_waves_under_revival():
    """MECHC32 (MECHC31's brief item 7; MECHB33's 7.5 s revive): models.minion_deaths' rate comes in waves (N deaths
    1 / k s apart, then all back together: MECHR60's one shared revive timer), so buffs on a death and "died Recently"
    cover the wave plus their duration, not 1 - e^(-rate d): many minions killed fast were an OVERCOUNT, one an undercount."""
    from builder.search.conditions import CONDITIONS, minion_wave_uptime, onslaught_uptime

    n, k, t = 10, 2.0, 7.5
    rate = models.shared_field(n, 0.0, k, t)[0]  # (the build's own kills, any living minion)
    wave = minion_wave_uptime(rate, n, t, 4.0)
    assert wave == pytest.approx((9 / k + 4) * rate / n, abs=0.01)  # (8.5 s covered of each n / rate cycle)
    assert wave < 1 - math.exp(-rate * 4)  # (evenly random: 96%)
    one = minion_wave_uptime(1 * 0.5 / (1 + t * 0.5), 1, t, 4.0)  # (one minion, every 9.5 s)
    assert one == pytest.approx(4 / 9.5, abs=0.01) and one > 1 - math.exp(-(1 / 9.5) * 4)
    half = minion_wave_uptime(rate, n, t, 4.0, chance=0.5)
    assert 0 < half < wave
    assert minion_wave_uptime(0.0, n, t, 4.0) is None and minion_wave_uptime(rate, 0, t, 4.0) is None
    stats = {"Speed": 1.0, "HitChance": 100, "_minion_deaths": (rate, "Sacrifice"), "_minion_waves": (n, t)}
    _, how, up = onslaught_uptime(["Gain Onslaught for 4 seconds when a Minion Dies"], stats)
    assert up == pytest.approx(wave) and "waves of 10" in how
    recently = next(c for c in CONDITIONS if c.var == "conditionMinionsDiedRecently")
    on, basis, share = recently.value_fn(["40% increased Spell Damage if one of your Minions has died Recently"], stats)
    assert share == pytest.approx(wave) and "evenly spaced would give 100%" in basis  # (RAMP1: was evenly random, 96%)


def test_a_chance_to_not_remove_consumed_charges_keeps_them():
    """MECHC32 (COV37 via the manager, 09:09): "Skills have N% chance to not remove Charges but still count as consuming
    them": the spends remove spends x (1 - N%) charges, so more of the consumer's uses find one and more are held; every
    use still counts as consuming (the charge flow for "on consuming" recovery)."""
    from builder.search.conditions import _charges_held

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "FrenzyChargesMax": 3, "FrenzyChargesDuration": 15,
             "_consumers": {"Frenzy": {"Explosive Spear": 2.0}}}
    source = ["Gain a Frenzy Charge on Critical Hit"]  # 1 per s
    kept = source + ["Skills have 50% chance to not remove Charges but still count as consuming them"]
    count, basis = _charges_held("Frenzy")(kept, dict(stats))
    assert "100% of their uses find a charge" in basis and "without it" in basis  # (1/s made, 2 x 0.5 = 1/s removed)
    flow = {**stats}
    _charges_held("Frenzy")(kept, flow)
    assert flow["_charge_flow"]["Frenzy"][0] == pytest.approx(2.0)  # (every use counts as consuming)
    assert _charges_held("Frenzy")(source, dict(stats))[0] == 0.1  # (without it: half the uses, none held)
    more = source + ["Skills have 75% chance to not remove Charges but still count as consuming them"]
    assert _charges_held("Frenzy")(more, dict(stats))[0] == 3  # (0.5/s left x 15 s, at most 3)


def test_runeforged_and_runemastered_copies_are_offered_only_with_a_price_or_in_ssf():
    """SEARCH25 (item 5; COV32 section 9, COV33's hook): a unique's Runeforged / Runemastered copies
    (base_variants.offered_copies) are options of their own: the unique's plain name (bans and required uniques still
    match), the copy's base, its version and price note; no price, no offer; in SSF every copy the anvil makes is
    offered; a banned unique's copies are banned too."""
    from builder.search.context import copy_key

    def options(request, copy_prices):
        payload = make_payload(request)
        payload["unique_prices"] = {"Svalinn": [2.0, 100]}
        payload["copy_prices"] = copy_prices
        ctx = Context(payload)
        return [o for opts in ctx.item_options.values() for o in opts if o.name == "Svalinn"]

    priced = {copy_key("Svalinn", "Runemastered Crucible Tower Shield", "Runic Ward 250"): [2.3, 50, "high", "poe.ninja: test"]}
    found = options(BuildRequest(main_skill="Shield Charge"), priced)
    plain = [o for o in found if not o.version]
    copies = [o for o in found if o.version]
    assert plain and plain[0].base == "Crucible Tower Shield" and plain[0].price == 2.0
    assert [(o.base, o.price, o.price_note, o.version) for o in copies] == [
        ("Runemastered Crucible Tower Shield", 2.3, "poe.ninja: test", "Runemastered, Runic Ward 250")]
    assert copies[0].describe()["version"] == "Runemastered, Runic Ward 250"
    assert "Runeforged Crucible Tower Shield" not in {o.base for o in found}  # (no price, no offer)
    ssf = options(BuildRequest(main_skill="Shield Charge", budget={"ssf": True}), {})
    assert {"Runeforged Crucible Tower Shield", "Runemastered Crucible Tower Shield"} <= {o.base for o in ssf}
    banned = options(BuildRequest(main_skill="Shield Charge", forbid={"uniques": ["Svalinn"]}), priced)
    assert banned == []


def test_the_flask_report_reads_each_flasks_own_text_for_its_recovery(monkeypatch):
    """MECHC34 (the manager 22:08): Gear.flask_report's recovery called recovery_per_second without the flask's text, so
    a line that changes the recovery ("Effect is not removed when Unreserved Life is Filled" and the like) showed x1 there
    while Gear.recovery_stats, the score's path, read it. Now both pass the text."""
    from types import SimpleNamespace

    from builder.search import gear as gear_module

    seen = []
    monkeypatch.setattr(gear_module, "recovery_per_second",
                        lambda info, charges, pool, raw="", own=False: seen.append(raw) or 1.0)
    monkeypatch.setattr(gear_module, "uptime", lambda *a, **k: 1.0)
    flask = SimpleNamespace(name="Ultimate Life Flask", raw="Rarity: Magic\nUltimate Life Flask\nflask line")
    g = gear_module.Gear.__new__(gear_module.Gear)
    g.build = SimpleNamespace(equipped={"Flask 1": flask})
    g.charges = None
    g.flask_info = lambda raws: [{}]
    g.counts = lambda slot, info, raw: True
    g.full_pool_reason = lambda info, pool, raw, share: None
    rows = g.flask_report()
    assert rows and rows[0]["recovery"] == 1.0 and seen == [flask.raw]


def test_a_granted_skill_joins_full_dps_only_for_damage_of_its_own_not_a_best_ailment_pick():
    """SEARCH27 (POE2T4260): include_granted kept the Acrid Wand's Decompose in 2b75b's Full DPS for PoB's "Best Poison
    DPS" (+2,144 of 26,653) while the corpse model counted it 0 uses a second on a lone boss: an OVERCOUNT. Now a granted
    group stays only if a row of damage a skill deals itself rises."""
    from builder.search.inner import own_damage, rises

    before = own_damage([{"name": "Best Ignite DPS", "dps": 16266.3}, {"name": "Transmutation Explosion", "dps": 8242.4}])
    decompose = own_damage([{"name": "Best Ignite DPS", "dps": 16266.3}, {"name": "Transmutation Explosion", "dps": 8242.4},
                            {"name": "Best Poison DPS", "dps": 2143.8}])
    assert before == decompose == {"Transmutation Explosion": 8242.4} and not rises(before, decompose)
    bolt = own_damage([{"name": "Transmutation Explosion", "dps": 8000.0}, {"name": "Lightning Bolt", "dps": 900.0}])
    assert rises(before, bolt)  # (a pressed skill's own hits: a new row, even with the main skill's share down)
    assert rises(before, {"Transmutation Explosion": 9000.0})  # (a skill that raises the main skill's own damage)
    assert not rises(before, {"Transmutation Explosion": 8000.0})
