"""(MISSING_LIST U231, E0's find, an UNDERCOUNT) A weapon's own attack when the off hand has no row of its own. 1.0's
CharacterMeleeSkills files such an off hand under "Any"; this PoB's CalcSetup asks for 0.5's "Unarmed" (or "Buckler") and
found nothing, so every two-handed weapon, bow and crossbow, a single weapon with a shield and a Spear with a Buckler had
no "Default Attack" group, and a skill that needs Combo was held to 0 uses. engine/data10_patch.lua (note 4c) lets such an
off hand read the "Any" row, as PoB's own later code does (dev branch, itemLib.getDefaultSkills). Real PoB."""
from __future__ import annotations

import faulthandler

import pytest

from builder.pob import data10


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    made = PobEngine()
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
