"""MECHB93: a hand-written group of an item-granted skill is judged as pressed like the item's own group (pure)."""
import dataclasses

import pytest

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


class _TwoCopies:
    """(MECHB94) two Tamed Companion groups PoB names alike (CalcDefence 205-216 writes the monster into the gem's SHARED
    grantedEffect.name), with different Life, defences and stance: what Assumptions.minion_rows / minion_lives /
    minion_boss_kill_rates read through the bridge."""

    ROWS = {3: {"minionLife": 2000.0, "minionLifeRegen": 0.0, "minionDefence": {}, "minionMelee": False,
                "minionRange": 40.0},
            4: {"minionLife": 40000.0, "minionLifeRegen": 0.0, "minionDefence": {}, "minionMelee": True,
                "minionRange": 6.0}}

    def __init__(self):
        self.uses = 0

    def groups(self):
        return [{"index": i, "enabled": True, "gems": [{"name": "Tame Beast", "level": 20, "quality": 0}],
                 "skills": [{"name": "Companion: Crag Leaper"}]} for i in (3, 4)]

    def call(self, method, **kw):
        if method == "sourceLines":
            return {"lines": []}
        if method == "getConfig":
            return {"input": {}}
        if method == "stats":
            return {"Life": 3000.0, "enemySkillTime": 0.0}
        assert method == "useRates"
        self.uses += 1
        return {"rates": [{"index": i, "active": a, **self.ROWS[i]} for i, a in zip(kw["indices"], kw["actives"])]}


def test_same_named_minion_copies_each_read_their_own_life_and_stance():
    """(MECHB94, MECHB93's measurement: a56658fa's seven "Companion: Crag Leaper" copies all read group 8's 8,552 Life
    and RANGED stance, for 7,331-46,400 and six MELEE) Each copy is keyed (skill, socket group): its own row, Life,
    boss-kill rate; a plain-name table (older callers) still reads, as the first copy."""
    from builder.search import models as M
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates, minion_lives
    name = "Companion: Crag Leaper"
    build = _TwoCopies()
    copies = [M.Skill(name, group=g, summon={"limit": 1, "duration": 0, "persistent": True}) for g in (3, 4)]
    pact = dataclasses.replace(M.Skill("Spark", group=1, spell=True), support_stats={M.MINION_PACT_STAT: 100})
    rows = Assumptions(build).minion_rows(copies)
    assert build.uses == 1 and rows[(name, 3)]["minionLife"] == 2000 and rows[(name, 4)]["minionLife"] == 40000
    assert rows[name] is rows[(name, 3)]  # (the plain name: the first copy, as before)
    assert M.copy_get(rows, name, 4)["minionMelee"] and not M.copy_get(rows, name, 3)["minionMelee"]
    assert M.copy_get({name: 1}, name, 4) == 1 and M.copy_get({(name, 3): 2}, name, None) == 2
    assert minion_lives(build, copies + [pact], rows) == {(name, 3): 2000.0, (name, 4): 40000.0}
    assert minion_lives(build, copies + [pact]) == {(name, 3): 2000.0, (name, 4): 40000.0}  # (its own useRates read)
    kills = minion_boss_kill_rates(build, copies, rows, None)
    assert set(kills) == {(name, 3), (name, 4)}
    assert kills[(name, 3)][0] > kills[(name, 4)][0]  # (the 2,000-Life copy dies faster than the 40,000 one)
    # minion_deaths sums each copy at its own rate x its own count (a plain-name table: every copy at the name's rate)
    stats = {M.MINION_BOSS_KILLS_STAT: {(name, 3): (0.5, "a"), (name, 4): (0.1, "b")}}
    per_copy = M.minion_deaths(copies, None, stats)
    plain = M.minion_deaths(copies, None, {M.MINION_BOSS_KILLS_STAT: {name: (0.5, "a")}})
    assert "the boss's hits: 0.600/s (1 x a; 1 x b" in per_copy[1] and "the boss's hits: 1.000/s" in plain[1]
    assert per_copy[0] < plain[0]
    # Minion Pact's uses a Kill: the most killable COPY, not the first copy's Life for both
    one, how = M.pact_uses_per_kill(copies, 100.0, {"Life": 3000.0, "Speed": 1.0,
                                                    "_minion_lives": {(name, 3): 40000.0, (name, 4): 2000.0}})
    assert one == 1 and "group 4" in how
