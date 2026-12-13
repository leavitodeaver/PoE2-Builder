"""(SEARCHB31; BUILDTEST10 F28, THE USER's bt47) A required martial weapon (Benevolence, a One Hand Sword) with no main
named: the free main is chosen among the attacks that use that weapon, not a spell beside it. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import required_items, screen_rank


@pytest.fixture(autouse=True)
def _set_one(monkeypatch):
    """Every required item in weapon set 1 unless a test says otherwise (required_items.swap_ok)."""
    monkeypatch.setattr(required_items, "swap_ok", lambda ctx, name, kind: False)

GEMS = {
    "Fireball": {"skillTypes": ["Spell", "Fire"], "weaponTypes": []},
    "Sword Slash": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Sword", "Two Hand Sword"]},
    "Boneshatter": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Mace", "Two Hand Mace"]},
    "Bow Shot": {"skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]},
    "Staff Strike": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["Staff"]},
    "Shield Throw": {"skillTypes": ["Attack", "Projectile"], "weaponTypes": []},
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


def _import_ctx():
    return SimpleNamespace(all_gems=GEMS, gems=GEMS, request=SimpleNamespace(main_skill=None),
                           compiled=SimpleNamespace(filters=SimpleNamespace(forbidden_gems=set())))


def _import_path(monkeypatch, hand_items):
    from builder.search import skeletons

    monkeypatch.setattr(required_items, "required_hand_items", lambda ctx: hand_items)
    monkeypatch.setattr(screen_rank, "minion_main_wanted", lambda request: False)
    monkeypatch.setattr(screen_rank, "main_kinds_wanted", lambda request: [])
    monkeypatch.setattr(skeletons, "paste_main_candidates", lambda facts, main: ["Fireball", "Sword Slash"])
    monkeypatch.setattr(skeletons, "seed_skeletons",
                        lambda ctx, facts, name: ([SimpleNamespace(label=name, main_skill=name)], []))
    saved = SimpleNamespace(label="saved", main_skill="Boneshatter")
    return skeletons.free_main_skills(_import_ctx(), {}, saved, {"Fireball": 9.0, "Sword Slash": 1.0}, ["Bow Shot"])


def test_the_import_path_keeps_its_extra_starts_to_the_attacks_using_a_required_sword(monkeypatch):
    """(SEARCHB32: F28 in skeletons.free_main_skills, a pasted build with no main named)"""
    starts, notes = _import_path(monkeypatch, [("Benevolence", "One Hand Sword", None)])
    assert [s.main_skill for s in starts] == ["Sword Slash"]
    assert any("required One Hand Sword" in n for n in notes)


def test_the_import_path_is_unchanged_without_a_required_martial_weapon(monkeypatch):
    starts, _ = _import_path(monkeypatch, [("A Wand", "Wand", None)])
    assert [s.main_skill for s in starts] == ["Fireball", "Sword Slash", "Bow Shot"]


def test_a_weapon_swap_item_does_not_steer_set_ones_main(monkeypatch):
    """(SEARCHB32; AUDIT92 A67-280) a Dagger that may sit in weapon set 2 (a required skill's holder, a ticked swap item)"""
    monkeypatch.setattr(required_items, "required_hand_items",
                        lambda ctx: [("Benevolence", "One Hand Sword", None), ("A Dagger", "Dagger", None)])
    monkeypatch.setattr(required_items, "swap_ok", lambda ctx, name, kind: kind == "Dagger")
    assert screen_rank.required_weapon_kinds(CTX) == ["One Hand Sword"]


def test_a_dual_wield_keeps_attacks_using_either_weapon(monkeypatch):
    """(SEARCHB32; AUDIT92 A67-281) Sword + Mace: no skill lists both; before, the list fell back to every skill"""
    monkeypatch.setattr(required_items, "required_hand_items",
                        lambda ctx: [("A Sword", "One Hand Sword", None), ("A Mace", "One Hand Mace", None)])
    kinds = screen_rank.required_weapon_kinds(CTX)
    assert kinds == ["One Hand Sword", "One Hand Mace"]
    assert screen_rank.weapon_filter(CTX, sorted(GEMS), kinds) == ["Boneshatter", "Sword Slash"]


def test_a_required_quarterstaff_steers_but_a_caster_staff_does_not(monkeypatch):
    """(SEARCHB32; AUDIT92 A67-282) PoB types a Quarterstaff 'Staff' / 'Warstaff'; a caster staff has sub-type ''"""
    monkeypatch.setattr(required_items, "required_hand_items", lambda ctx: [("A Quarterstaff", "Staff", "Warstaff")])
    kinds = screen_rank.required_weapon_kinds(CTX)
    assert kinds == ["Staff"]
    assert screen_rank.weapon_filter(CTX, sorted(GEMS), kinds) == ["Staff Strike"]
    monkeypatch.setattr(required_items, "required_hand_items", lambda ctx: [("A Staff", "Staff", "")])
    assert screen_rank.required_weapon_kinds(CTX) == []


def test_an_attack_listing_no_weapon_type_is_not_kept_for_a_required_weapon():
    """(A67-283's NIT, kept by choice: Shield Throw isn't used with the sword, so its lines don't pay it off)"""
    assert screen_rank.weapon_filter(CTX, ["Shield Throw", "Sword Slash"], ["One Hand Sword"]) == ["Sword Slash"]
