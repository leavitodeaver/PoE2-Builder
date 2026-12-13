"""(SEARCHB31; BUILDTEST10 F28, THE USER's bt47) A required martial weapon (Benevolence, a One Hand Sword) with no main
named: the free main is chosen among the attacks that use that weapon, not a spell beside it. Pure."""
from types import SimpleNamespace

from builder.search import required_items, screen_rank

GEMS = {
    "Fireball": {"skillTypes": ["Spell", "Fire"], "weaponTypes": []},
    "Sword Slash": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Sword", "Two Hand Sword"]},
    "Boneshatter": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Mace", "Two Hand Mace"]},
    "Bow Shot": {"skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]},
}
CTX = SimpleNamespace(all_gems=GEMS, gems=GEMS)


def test_a_required_sword_keeps_the_sword_attacks(monkeypatch):
    monkeypatch.setattr(required_items, "required_hand_items",
                        lambda ctx: [("Benevolence", "One Hand Sword", None)])
    kinds = screen_rank.required_weapon_kinds(CTX)
    assert kinds == ["One Hand Sword"]
    assert screen_rank.weapon_filter(CTX, sorted(GEMS), kinds) == ["Sword Slash"]


def test_caster_weapons_and_off_hands_do_not_narrow(monkeypatch):
    monkeypatch.setattr(required_items, "required_hand_items",
                        lambda ctx: [("A Wand", "Wand", None), ("A Staff", "Staff", ""), ("A Shield", "Shield", None)])
    assert screen_rank.required_weapon_kinds(CTX) == []


def test_no_attack_uses_it_leaves_the_list(monkeypatch):
    assert screen_rank.weapon_filter(CTX, ["Fireball", "Bow Shot"], ["One Hand Sword"]) == ["Fireball", "Bow Shot"]
