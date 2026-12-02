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
