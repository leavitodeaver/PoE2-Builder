"""SEARCH69 (COV76's bt2 via the manager 9 Dec 05:37): Ancestral Warrior Totem's spirits use a socketed Attack, so the
search sockets one (Gems.attack_totem_round), and a named main that deals none of the DPS is a WARNING (run.named_main_zero).
Pure. Real PoB: probe POE2T16925 (scratch/search68/probes/awt69.py): 0 DPS -> Earthquake socketed, main DPS 12 at setup."""
from builder.search import gems as gems_mod
from builder.search.gems import Gems
from builder.search.run import named_main_zero

GEMS = {
    "Ancestral Warrior Totem": {"skillTypes": ["Meta", "SummonsTotem", "Melee"], "weaponTypes": ["One Hand Mace"]},
    "Boneshatter": {"skillTypes": ["Attack", "Melee", "Totemable"], "weaponTypes": ["One Hand Mace", "Two Hand Mace"]},
    "Leap Slam": {"skillTypes": ["Attack", "Totemable", "Cooldown"], "weaponTypes": ["One Hand Mace"]},
    "Herald of Ice": {"skillTypes": ["Attack", "Totemable", "Persistent"], "weaponTypes": ["One Hand Mace"]},
    "Spear Stab": {"skillTypes": ["Attack", "Totemable"], "weaponTypes": ["Spear"]},
    "Mace Strike": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Mace"]},  # (not Totemable)
    "Fireball": {"skillTypes": ["Spell", "Totemable"]},
    "Close Combat": {"support": True, "skillTypes": ["Attack", "Totemable"], "weaponTypes": ["One Hand Mace"]},
}


def test_the_attacks_the_totem_can_hold_follow_pobs_rule():
    g = object.__new__(Gems)
    g.ctx = type("Ctx", (), {"gems": GEMS})()
    assert g.attack_totem_attacks("Ancestral Warrior Totem") == ["Boneshatter"]
    assert "Ancestral Warrior Totem" in gems_mod.ATTACK_TOTEMS


def test_a_named_main_with_no_dps_of_its_own_is_a_warning():
    assert "WARNING" in named_main_zero("Ancestral Warrior Totem", {"dps": 35629.0, "main_dps": 0.0})
    assert named_main_zero(None, {"dps": 35629.0, "main_dps": 0.0}) is None  # (the search chose the main)
    assert named_main_zero("Boneshatter", {"dps": 35629.0, "main_dps": 1200.0}) is None
    assert named_main_zero("Boneshatter", {"dps": 0.0, "main_dps": 0.0}) is None  # (no damage at all: a reason already)
