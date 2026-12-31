"""(MISSING_LIST U231, E0's find, an UNDERCOUNT) A weapon's own attack when the off hand has no row of its own. 1.0's
CharacterMeleeSkills files such an off hand under "Any"; this PoB's CalcSetup asks for 0.5's "Unarmed" (or "Buckler") and
found nothing, so every two-handed weapon, bow and crossbow, a single weapon with a shield and a Spear with a Buckler had
no "Default Attack" group, and a skill that needs Combo was held to 0 uses. engine/data10_patch.lua (note 4c) lets such an
off hand read the "Any" row, as PoB's own later code does (dev branch, itemLib.getDefaultSkills). Real PoB."""
from __future__ import annotations

import faulthandler

import pytest

from builder.pob import data10
from builder.preview import traps


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    made = PobEngine()
    traps.install(made)  # (this PoB has no trap base of its own)
    yield made
    made.close()
    if enabled:
        faulthandler.enable()


def _rare(base, *implicits):
    return "\n".join(["Rarity: Rare", "X", base, "Item Level: 82", f"Implicits: {len(implicits)}", *implicits])


def _weapon(engine, main, off=None):
    """{skill name: (group sources)} of a bare level 90 build that wields these."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for slot, raw in (("Weapon 1", main), ("Weapon 2", off)):
        if raw:
            engine.call("equip", slot=slot, fields=[], raw=raw)
    out: dict[str, list] = {}
    for g in engine.call("groups")["groups"]:
        for gem in g.get("gems") or []:
            out.setdefault(gem["name"], []).append(g.get("source"))
    return out


OWN = "Default Attack"


@pytest.mark.parametrize("main, off, attacks", [
    ("Wrapped Quarterstaff", None, ["Quarterstaff Strike"]),
    ("Shortbow", None, ["Bow Shot"]),
    ("Makeshift Crossbow", None, ["Crossbow Shot"]),
    ("Wooden Club", None, ["Mace Strike"]),
    ("Wooden Club", "Splintered Tower Shield", ["Mace Strike"]),
    ("Hardwood Spear", None, ["Spear Stab", "Spear Throw"]),
    ("Hardwood Spear", "Leather Buckler", ["Spear Stab", "Spear Throw"]),
    ("Clay Trap", None, ["Shrapnel Trap"]),  # (FIX2, U358)
])
def test_a_weapon_brings_its_own_attack_whatever_the_off_hand_holds(engine, main, off, attacks):
    got = _weapon(engine, _rare(main), off and _rare(off))
    print("GROUPS", main, off, got)
    for name in attacks:
        assert got.get(name) == [OWN], (name, got)


def test_a_pair_with_a_row_of_its_own_keeps_it(engine):
    got = _weapon(engine, _rare("Shortsword"), _rare("Shortsword"))
    print("GROUPS two swords", got)
    assert got.get("Sword Slash") == [OWN] and got.get("Parry") == [OWN]
    assert sum(OWN in sources for sources in got.values()) == 2


def test_a_hand_without_a_weapon_strikes_unarmed_at_most_once(engine):
    """An item elsewhere makes PoB build the groups; the empty hands' row is "Unarmed" with "Any" in 1.0."""
    got = _weapon(engine, None, _rare("Leather Buckler"))
    print("GROUPS no weapon, buckler", got)
    assert all(len(sources) == 1 for sources in got.values())
    assert set(got) <= {"Punch", "Unarmed Strike", "Parry"}


def test_a_unique_trap_weapons_line_gives_no_second_shrapnel_trap(engine):
    """(FIX2, U358) Rune Gear's text says "Grants Skill: Shrapnel Trap": the weapon's own attack, once, at your level."""
    raw = ("Rarity: Unique\nRune Gear\nSpike Trap\nLevelReq: 43\nImplicits: 1\nGrants Skill: Shrapnel Trap\n"
           "+63 to Accuracy Rating\n")
    got = _weapon(engine, raw)
    print("GROUPS Rune Gear", got)
    assert got.get("Shrapnel Trap") == [OWN]
    group = next(g for g in engine.call("groups")["groups"] if g.get("source") == OWN)
    assert group["gems"][0]["level"] > 10


def test_the_free_trap_is_thrown_between_two_uses_of_a_slow_one(engine):
    """(FIX2, U358) Its row: once per 3 s, 0 Mana, and marked as the weapon's own, so its time is the time left over."""
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=_rare("Clay Trap"))
    engine.call("addSkillGroup", text="Concussive Trap 13/0 1", main=True)
    index = next(g["index"] for g in engine.call("groups")["groups"] if g.get("source") == OWN)
    row = engine.call("useRates", indices=[index])["rates"][0]
    print("ROW", {k: row.get(k) for k in ("name", "speed", "cooldown", "castRate", "defaultCopy", "LedgerImpaleChance")})
    assert row["defaultCopy"] and row["speed"] == pytest.approx(1 / 3, rel=0.01)
    assert 0.2 < models.press_action(row) < 1.0
    assert engine.call("stats", fields=["TotalDPS"])["TotalDPS"] > 0
