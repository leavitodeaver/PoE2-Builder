"""(MISSING13, U270; AUDIT113's A67-683, an OVERCOUNT) A skill no gem gives is never offered as a gem, stays choosable through
what gives it, and a build that holds one with no source isn't delivered."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.pob import data10
from builder.search import bloodforged, granted_sources
from builder.search import skeletons as sk
from tests.test_search import context

pytestmark = pytest.mark.skipif(not (rules10.on() and data10.active()), reason="the 1.0 rules on the 1.0 game data only")


@pytest.fixture(scope="module")
def ctx():
    return context(level=90)


@pytest.fixture(scope="module")
def live():
    return data10._live_table()[1]


def no_gem_names(live) -> list[str]:
    return sorted(n for n, e in live.items() if e["status"].startswith("live") and not data10.is_cut_gem(e))


def test_no_offered_gem_lacks_a_gem_source(ctx, live):
    offered = {n for n in ctx.gems if data10.no_gem(n)}
    assert offered == set(granted_sources.TALISMAN_BASICS)  # (any Talisman gives them; PoB has no group of its own for them)
    assert not [n for n in ctx.gems if n.startswith("[") or live.get(n, {}).get("status") == "deprecated"]
    assert not {"Galvanising Blades", "Rending Blade"} & set(ctx.gems) and "Galvanising Blades I" in ctx.gems


def test_every_skill_no_gem_gives_still_has_its_source(ctx, live):
    """Every one Path of Building has data for: in Context.granted_by, bar those listed here with why. (On the 0.5 tree,
    POE2_TREE=0.5, the passives of 1.0's new ascendancies aren't there to grant theirs, nor the option that gives
    Maligaro's Perfection.)"""
    from builder.data import tree_switch

    old = tree_switch() is None
    left = {n for n in no_gem_names(live) if n in ctx.all_gems and n not in ctx.gems and not ctx.granted_by.get(n)
            and not (old and (n in granted_sources.ITEM_OPTIONS.values()
                              or any(str(s).startswith("passive") for s in live[n]["sources"])))}
    assert left <= {
        "Buried Blade",  # (its suffix names no base: granted_sources.NO_KNOWN_BASE)
        "Ice Fragments",  # (Shred's own shards, beside its suffix)
    }, sorted(left)
    for name in ("Crushing Earth", "Transience", "Dark Pact", "Abyssal Pact", "Burning Effigy", "Conduit", "Release Toxins",
                 "Shard of Winter", "His Dark Horizon", "His Grave Command", "Shrapnel Trap", "Sword Slash", "Bow Shot"):
        assert name not in ctx.gems and ctx.granted_by[name], name


@pytest.mark.parametrize("skill, hands", [
    ("Crushing Earth", {("Staff", "")}), ("Sword Slash", {("One Hand Sword", None), ("Two Hand Sword", None)}),
    ("Bow Shot", {("Bow", None)}), ("Quarterstaff Strike", {("Staff", "Warstaff")}), ("Rend", {("Talisman", None)}),
    ("Maul", {("Talisman", None)}),
])
def test_the_setup_holds_what_gives_the_skill(skill, hands):
    ctx = context(level=90, main_skill=skill)
    found, problems = sk.enumerate_skeletons(ctx, [skill])
    assert found, problems
    from_unique = [s for s in found if (s.granted_by or "").startswith("unique:")]
    assert {(s.weapon, s.weapon_sub) for s in found if s not in from_unique} == hands
    if skill == "Crushing Earth":
        first = next(s for s in found if s not in from_unique)
        assert sk.slot_bases(ctx, first)[0] == ("Druidic Staff",)


def test_maligaros_extraction_comes_from_the_infiltrators_option(monkeypatch):
    monkeypatch.setenv("POE2_TREE", "1.0")
    ctx = context(level=90, main_skill="Maligaro's Extraction")
    assert ctx.granted_by["Maligaro's Extraction"] == [("passive", "Maligaro's Perfection", "Infiltrator")]
    found, problems = sk.enumerate_skeletons(ctx, ["Maligaro's Extraction"])
    assert found and {s.ascendancy for s in found} == {"Infiltrator"}, problems


@pytest.mark.parametrize("skill, slot", [
    ("Blood Nova", "Belt"), ("Toxic Pustules", "Weapon 1"), ("Moonbeams", "Weapon 1"), ("Skittering Stone", "Weapon 1"),
    ("Blood Pool", "Weapon 1"), ("Impaling Blade", "Weapon 1"), ("Flesh Chunks", "Weapon 1"), ("Engulf in Darkness", "Weapon 1"),
])
def test_a_required_suffix_skill_gets_the_item_that_can_carry_it(skill, slot):
    ctx = context(level=90, require={"skills": [skill]})
    assert ctx.granted_by[skill][0][0] == granted_sources.MOD and skill not in ctx.gems
    assert "Triggered" in ctx.all_gems[skill]["skillTypes"] and skill not in sk.granted_candidates(ctx)  # (never searched round)
    kinds = granted_sources.suffix_types(ctx, granted_sources.suffix_grant(ctx, skill))
    main = {"Belt": "Spark"}.get(slot) or next(
        n for n, g in ctx.gems.items() if set(g.get("weaponTypes") or ()) & kinds and "Attack" in g["skillTypes"] and not g["support"])
    found, problems = sk.enumerate_skeletons(ctx, [main])
    assert found, problems
    for s in found:
        held = granted_sources.suffix_slots(ctx, s)
        assert [bloodforged.lines(r)[-1] for r in held.values()] == [f"Grants Skill: Level 20 {skill}"]
        assert set(held) == {"Belt"} if slot == "Belt" else {s.weapon, s.offhand} & kinds


def test_a_suffix_no_item_can_roll_is_said_and_two_need_two_items():
    ctx = context(level=90, require={"skills": ["Buried Blade"]})
    assert "names no item that can roll it" in sk.skill_problems(ctx, "Buried Blade")[0]
    two = context(level=90, require={"skills": ["Toxic Pustules", "Impaling Blade"]})
    one = SimpleNamespace(main_skill="Rake", granted_by=None, weapon="Dagger", offhand=None)
    assert granted_sources.suffix_slots(two, one) is None  # (an item takes one Bloodmark)
    one.offhand = "Dagger"
    assert set(granted_sources.suffix_slots(two, one)) == {"Weapon 1", "Weapon 2"}


def group(*names, index=1, **more):
    return {"index": index, "enabled": True, "fromItem": False, "gems": [{"name": n, "support": False, "enabled": True} for n in names], **more}


def test_the_last_check_knows_a_skill_nothing_gives():
    bow = [{"type": "Bow"}, {"type": "Quiver"}]
    rows = granted_sources.sourceless([group("Crushing Earth"), group("Ice Shot", index=2), group("Bow Shot", index=3, fromItem=True)], bow)
    assert [(r["skill"], r["index"], r["worn"]) for r in rows] == [("Crushing Earth", 1, False)]
    ctx = context(level=90)
    assert "Druidic Staff" in granted_sources.refusal(ctx, rows) and "Ervig's Cane" in granted_sources.refusal(ctx, rows)
    # held once, from the staff: fine, also as a group of its own with supports beside the staff's bare one (GEM59: how codes
    # write it); both in Full DPS: counted twice; two such groups for one staff: one has no source
    staff, bare = [{"type": "Staff"}], group("Crushing Earth", fromItem=True)
    own = group("Crushing Earth", "Magnified Area II", index=2, fullDPS=True)
    assert not granted_sources.sourceless([bare], staff)
    assert not granted_sources.sourceless([{**bare, "enabled": False, "fullDPS": True}, own], staff)
    assert [(r["index"], r["worn"]) for r in granted_sources.sourceless([{**bare, "fullDPS": True}, own], staff)] == [(2, True)]
    assert [(r["index"], r["worn"]) for r in granted_sources.sourceless([bare, own, {**own, "index": 3}], staff)] == [(3, False)]
    # inside another gem's sockets: no, even with the passive that gives it (Dominion of Blood); a granted meta gem holding a
    # gem is itself the granted one (Bijouborne's Cast on Charm Use)
    given = [group("Dominate", fromItem=True), group("Cast on Charm Use", fromItem=True, index=2)]
    assert not granted_sources.sourceless([*given, group("Dominate", index=3)], [])
    assert [r["skill"] for r in granted_sources.sourceless([*given, group("Blasphemy", "Dominate", index=3)], [])] == ["Dominate"]
    assert not granted_sources.sourceless([*given, group("Cast on Charm Use", "Enfeeble", index=3)], [])
    # switched off: not used; a Talisman's basic attack needs a Talisman
    assert not granted_sources.sourceless([group("Crushing Earth", enabled=False)], bow)
    assert not granted_sources.sourceless([group("Rend")], [{"type": "Talisman"}])
    assert granted_sources.sourceless([group("Rend")], bow)


def test_a_weapon_in_the_other_set_gives_its_skill_but_no_lasting_one():
    """(THE USER, 26 Dec 18:25) A bow in one weapon set and a Druidic Staff in the other: Crushing Earth is really there, whichever set
    the main skill is used from. An aura of the set not in use is off (0.5.5)."""
    ctx, items = context(level=90), [{"type": "Bow"}, {"type": "Staff"}]
    ice, own = group("Ice Shot", index=1, main=True), group("Crushing Earth", "Magnified Area II", index=3)
    for bow, staff in ({"set1": True, "set2": False}, "Weapon 1 Swap"), ({"set1": False, "set2": True}, "Weapon 1"):
        bare = group("Crushing Earth", index=2, fromItem=True, slot=staff)
        assert not granted_sources.sourceless([{**ice, **bow}, bare], items, ctx.all_gems)
        assert not granted_sources.sourceless([{**ice, **bow}, bare, own], items, ctx.all_gems)
        aura, copy = group("Transience", index=2, fromItem=True, slot=staff), group("Transience", index=3)
        rows = granted_sources.sourceless([{**ice, **bow}, aura, copy], items, ctx.all_gems)
        assert [(r["skill"], r["idle"], r["worn"]) for r in rows] == [("Transience", True, False)]
        said = granted_sources.refusal(ctx, rows)
        assert "in the other weapon set" in said and "no player can have this build" in said
        held = {**aura, "slot": "Weapon 2" if staff == "Weapon 1 Swap" else "Weapon 2 Swap"}  # (the sceptre in the set in use)
        assert not granted_sources.sourceless([{**ice, **bow}, held, copy], items, ctx.all_gems)
    nothing = granted_sources.sourceless([ice, own], items, ctx.all_gems)
    assert [r["idle"] for r in nothing] == [False] and "in either weapon set" in granted_sources.refusal(ctx, nothing)


def test_a_result_with_one_is_refused():
    from builder.search.run import Run

    run = Run.__new__(Run)
    run.ctx, run._base = context(level=90), lambda status: {"status": status}
    final = {"facts": {"skillGroups": [group("Crushing Earth")], "items": [{"type": "Bow"}]}}
    result = Run.result(run, final, [])
    assert result["feasible"] is False and result["status"] == "infeasible" and "code" not in result
    assert "no player can have this build" in result["reasons"][0]


def test_the_form_offers_them_all():
    from builder.web import app

    names = app.granted_skill_names(app.form_data())
    assert {"Sword Slash", "Bow Shot", "Maul", "Blood Nova", "Toxic Pustules", "Crushing Earth"} <= names
    gone = app.unobtainable_names()["skills"]
    assert "Buried Blade" in gone and not {"Sword Slash", "Blood Nova", "Rend", "Crushing Earth"} & set(gone)


def test_the_default_attacks_are_the_games(ctx):
    """CharacterMeleeSkills of the game data this overlay is for: each weapon's own attack, as DEFAULT_ATTACKS says."""
    folder = data10.live_json_path(data10._live_table()[0]).parent / "tables"
    if not (folder / "CharacterMeleeSkills.json").is_file():
        pytest.skip("no game tables here")
    read = lambda n: json.loads((folder / f"{n}.json").read_text(encoding="utf-8"))
    rows, gems, base = (read(n) for n in ("CharacterMeleeSkills", "SkillGems", "BaseItemTypes"))
    said = {base[gems[g]["BaseItemType"]]["Name"] for r in rows for g in (r["SkillGems"] if isinstance(r["SkillGems"], list) else [r["SkillGems"]])}
    assert set(granted_sources.DEFAULT_ATTACKS) == said - {"Punch", "Parry", "Raise Shield"}  # (bare hands; Shields give the others)


def test_the_written_copy_of_a_granted_skill_takes_the_items_level():
    from builder.search import assumptions

    calls = []
    groups = [{"index": 1, "enabled": True, "fromItem": True, "fullDPS": False, "gems": [
                  {"name": "Rend", "skillId": "WyvernRendPlayer", "level": 11, "quality": 0, "support": False}]},
              {"index": 2, "enabled": True, "fromItem": False, "fullDPS": True, "gems": [
                  {"name": "Rend", "skillId": "WyvernRendPlayer", "level": 20, "quality": 20, "support": False},
                  {"name": "Rage III", "skillId": "SupportRage", "level": 1, "quality": 0, "support": True}]}]
    build = SimpleNamespace(ctx=SimpleNamespace(gems={}), call=lambda method: {"groups": groups, "mainSocketGroup": 2},
                            set_group=lambda **k: calls.append(k))
    notes = assumptions.fold_granted_twins(build)
    assert calls[0]["index"] == 2 and calls[0]["gems"] == [{"name": "Rend", "level": 11, "quality": 0},
                                                           {"name": "Rage III", "level": 1, "quality": 0}]
    assert calls[1] == {"index": 1, "enabled": False, "fullDPS": False} and "gives, 11" in notes[0]
    calls.clear()
    groups[1]["gems"][0].update(level=11, quality=0)  # (the two read the same: nothing moves)
    notes = assumptions.fold_granted_twins(build)
    assert "gems" not in calls[0] and "gives, 11" not in notes[0]


# Gear: the slot keeps the suffix ------------------------------------------------------------------


def test_a_held_suffix_is_kept_whatever_it_scores(monkeypatch):
    from tests.test_items22_bloodforged import _gear, _row

    g = _gear(monkeypatch, ssf=False)
    base = {"name": "Heavy Belt", "type": "Belt", "tags": ["belt", "default"]}
    row = _row("ConquerorsBeltGrantsTriggerBloodNovaOnUsingLifeFlask1")
    g.deltas = lambda slot, raws: [(-1.0, {})] * len(raws)  # (worse than going without it)
    option = SimpleNamespace(level=1)
    limits = {"Prefix": 3, "Suffix": 3}
    assert g.bloodforged_trial("Belt", base, option, 82, limits, [], 0.0, float("inf")) is None
    got = g.bloodforged_trial("Belt", base, option, 82, limits, [], 0.0, 0.0, row)
    assert got is not None and granted_sources.carries(got.raw, row) and "price unknown" in got.confidence
