"""(R10 ITEMS6, the manager 12 Dec 07:33) One Ancestral Bond Spirit-per-totem cap (models.bond_totem_spirit) for the Spell
Totem path (totem_model, was a flat 75 that ignored Reservation Efficiency) and the Ballista / other totems' path
(totem_count_model, had none: an OVERCOUNT); Feral's "Cannot Dual Wield" in the gear rules (Gear.allowed). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gear, models

BOND = ["Your Totem Limit is doubled", "No Charge requirement for placing Totems", "Totems reserve 75 Spirit each"]


def test_the_cost_a_totem_is_pobs_reservation_else_the_keystones_text():
    ballista = models.Skill("Artillery Ballista", group=1, totem_limit=4, spirit_reserved=38)
    fits, per, how = models.bond_totem_spirit({"SpiritUnreserved": 102}, ballista, BOND)
    assert (fits, per) == (3, 38) and "PoB's reservation for Artillery Ballista, 38" in how  # (1 + 102 // 38)
    bare = models.Skill("Artillery Ballista", group=1, totem_limit=4)
    assert models.bond_totem_spirit({"SpiritUnreserved": 102}, bare, BOND)[:2] == (2, 75)  # (the text's 75)
    assert models.bond_totem_spirit({"SpiritUnreserved": 102}, ballista, [])[0] is None  # (no Ancestral Bond: no cap)
    assert models.bond_totem_spirit({}, ballista, BOND)[0] is None  # (no Spirit read: no cap)
    assert models.bond_totem_spirit({"SpiritUnreserved": 102}, bare, BOND[:2])[:2] == (2, 75)  # (a partial source)


def test_the_ballista_path_is_held_to_the_totems_its_spirit_pays_for():
    ballista = models.Skill("Artillery Ballista", group=1, attack=True, totem_limit=4, totem_limit_own=2,
                            spirit_reserved=75)
    # doubled: (2 + 2) x 2 = 8 allowed; 74 Spirit left at 75 a totem: only PoB's first
    mods, notes = models.totem_count_model([ballista], ballista, BOND, {"SpiritUnreserved": 74})
    assert notes[0]["value"] == 1 and "held to 1 by the Spirit" in notes[0]["basis"]
    assert not [m for m in mods if m.get("scale", 0) > 0]
    # 300 left: 1 + 4 = 5 of the 8
    mods, notes = models.totem_count_model([ballista], ballista, BOND, {"SpiritUnreserved": 300})
    assert notes[0]["value"] == 5
    assert {m["line"]: m["scale"] for m in mods}["1% more Attack and Cast Speed"] == pytest.approx(400.0)
    # without Ancestral Bond the Spirit never caps it (PoB's limit 4)
    _, notes = models.totem_count_model([ballista], ballista, [], {"SpiritUnreserved": 0})
    assert notes[0]["value"] == 4


def test_the_spell_totem_path_reads_the_same_cap_with_reservation_efficiency():
    main = models.Skill("Fireball", group=1, spell=True, cast_time=0.75)
    stats = {"SpiritUnreserved": 80, "PowerChargesMax": 3, "EnduranceChargesMax": 3}  # (level 20: 2, doubled 4)
    flat = models.Skill("Spell Totem", group=1)
    _, notes = models.totem_model([main, flat], stats, BOND, {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 2  # (1 + 80 // 75, as before)
    halved = models.Skill("Spell Totem", group=1, totem_limit=3, totem_limit_own=3, spirit_reserved=38)
    _, notes = models.totem_model([main, halved], stats, BOND, {"Spell Totem": 20}, main)
    assert notes[0]["value"] == 3  # (1 + 80 // 38: the Arbalest's +100% efficiency, of 4 allowed)


def _gear(offhand: str | None):
    slots = {"Weapon 1": gear.SlotSpec("One Hand Mace")}
    if offhand:
        slots["Weapon 2"] = gear.SlotSpec(offhand)
    fake = SimpleNamespace(slots=slots, bans_kept_skill=lambda option: False, restriction=lambda slot: None)
    fake.dual_wields = lambda: gear.Gear.dual_wields(fake)
    return fake


def test_feral_items_are_no_choice_for_a_dual_wielding_skeleton():
    feral = SimpleNamespace(raw="Nighthowl\nLunar Amulet\nImplicits: 1\n+25 to maximum Energy Shield\nFeral\n")
    plain = SimpleNamespace(raw="Plain\nLunar Amulet\nImplicits: 0\n+25 to maximum Life\n")
    assert gear.Gear.allowed(_gear("One Hand Mace"), "Amulet", feral) is False
    assert gear.Gear.allowed(_gear("One Hand Mace"), "Amulet", plain) is True
    assert gear.Gear.allowed(_gear("Shield"), "Amulet", feral) is True
    assert gear.Gear.allowed(_gear(None), "Amulet", feral) is True
    tagged = SimpleNamespace(raw="X\nLunar Amulet\n{variant:1}Feral\n")
    assert gear.Gear.allowed(_gear("Dagger"), "Amulet", tagged) is False
    assert gear.FERAL_LINE.search("Feral Invocation") is None
