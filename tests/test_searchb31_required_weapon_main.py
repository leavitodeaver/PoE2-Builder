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
