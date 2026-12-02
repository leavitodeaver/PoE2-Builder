"""MECHB93: a hand-written group of an item-granted skill is judged as pressed like the item's own group (pure)."""
from builder.search.assumptions import pressed_group


def _group(*names, item=False, full=True):
    return {"enabled": True, "fullDPS": full, "fromItem": item,
            "gems": [{"name": n, "enabled": True, "support": False} for n in names]}


def test_a_hand_written_copy_of_a_granted_skill_is_rated_as_pressed():
    """(GEM60's cause of AUDIT52 A52-2) Context.gems leaves granted skills out: a written Coiling Bolts group found no
    entry and kept PoB's nonstop rate. With `granted` (Context.all_gems) every group reads it."""
    gems = {"Frost Bomb": {"skillTypes": ["Spell", "Cooldown"], "support": False}}
    granted = {"Coiling Bolts": {"skillTypes": ["Spell", "Projectile", "Lightning"], "support": False}}
    assert pressed_group(_group("Coiling Bolts"), gems, granted)
    assert pressed_group(_group("Coiling Bolts", item=True), gems, granted)  # (as before)
    assert not pressed_group(_group("Coiling Bolts"), gems)  # (no granted list: nothing to judge it by, as before)
    assert not pressed_group(_group("Coiling Bolts", item=True), gems)
    # a socketable gem keeps its own entry over a granted one of the same name
    assert pressed_group(_group("Frost Bomb"), gems, {"Frost Bomb": {"skillTypes": ["Meta"], "support": False}})


def test_same_named_companions_each_hold_their_own_rage_in_their_own_group():
    """(MECHB93, BEAST4's finding) PoB names every Tamed Companion gem from one shared monster (CalcDefence 205-216
    writes the monster's name into the SHARED grantedEffect.name); the Idol line's Rage is held per Companion from its
    own hits and given to its own group only."""
    from builder.search import models as M
    rage = "Companions in your Presence gain 1 Rage on hit"
    beasts = [("Companion: Starlit Harvester", 2.0, 4), ("Companion: Starlit Harvester", 0.0, 5),
              ("Companion: Starlit Harvester", 1.0, 6)]
    mods, notes = M.companion_runes_model([rage], 0.0, "", 0.0, beasts, 60.0)
    by_group = {m.get("group"): m for m in mods}
    assert set(by_group) == {4, 6}  # (the beast that doesn't hit holds none)
    assert by_group[4]["scale"] != by_group[6]["scale"]  # (each from its own hits)
    assert all(m["skill"] == "Companion: Starlit Harvester" for m in mods)
    # a Rage support keyed by (skill, group) the same way; a plain name (old callers) still reads, unscoped
    mods, _ = M.companion_runes_model([], 0.0, "", 0.0, [], None, {("Companion: Starlit Harvester", 5): (3.0, 1.5)})
    assert [m.get("group") for m in mods] == [5]
    mods, _ = M.companion_runes_model([], 0.0, "", 0.0, [], None, {"Skeletal Warrior": (3.0, 1.5)})
    assert len(mods) == 1 and "group" not in mods[0]


def test_lord_of_the_squall_lines_stay_with_their_own_group_when_pob_names_two_minions_alike():
    """(MECHB93's sweep) PoB names every Spectre / Tamed Companion of a gem alike (CalcDefence 205-216 writes the monster
    into the gem's SHARED grantedEffect.name): an Elemental caster and an attacker under one name must not take each
    other's Archon lines."""
    from dataclasses import replace
    from builder.search import models as M
    text = ["Grant Elemental Archon to your Minions for 5 seconds when they Revive"]
    shared = "Spectre: Powered Zealot"
    caster = M.Skill(shared, group=8, summon={"limit": 1, "duration": 0, "persistent": True,
                                             "spellTypes": {"spell": True, "elemental": True}})
    attacker = M.Skill(shared, group=9, summon={"limit": 1, "duration": 0, "persistent": True,
                                               "spellTypes": {"spell": False}})
    main = replace(M.Skill("Spark", group=1, spell=True), support_stats={M.MINION_PACT_STAT: 100})
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {shared: 1500}}
    mods, notes = M.lord_squall_model(text, [caster, attacker, main], main, stats)
    assert mods and all(m.get("group") == 8 for m in mods)  # (the attacker's group gets nothing)
    assert "its minions attack" in notes[0]["basis"]
