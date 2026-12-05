"""SEARCHB21: Waistgate's either-slot flasks behind POE2_SEARCH_EITHER_SLOT_FLASKS (pure: stub items, no PoB engine)."""
from types import SimpleNamespace

from builder.search import gear

WAISTGATE = "\n".join(["Rarity: Unique", "Waistgate", "Heavy Belt", "Life and Mana Flasks can be equipped in either slot"])


def item(raw: str):
    return SimpleNamespace(raw=raw)


def test_either_slot_needs_the_switch_and_the_line(monkeypatch):
    equipped = {"Belt": item(WAISTGATE), "Flask 1": None}
    monkeypatch.delenv(gear.SWITCH_EITHER_SLOT_FLASKS, raising=False)
    assert not gear.either_slot_flasks(equipped)  # (OFF by default)
    monkeypatch.setenv(gear.SWITCH_EITHER_SLOT_FLASKS, "1")
    assert gear.either_slot_flasks(equipped)
    assert not gear.either_slot_flasks({"Belt": item("Rarity: Rare\nX\nHeavy Belt"), "Flask 1": None})
    assert not gear.either_slot_flasks({})
    # (a flask's own text never switches it on)
    assert not gear.either_slot_flasks({"Flask 2": item("Life and Mana Flasks can be equipped in either slot")})


def test_either_slot_offer_is_own_pool_first_then_the_other_once():
    life = [item("Lif A"), item("Lif B")]
    mana = [item("Lavianga's Spirits"), item("Melting Maelstrom"), item("Lif B")]
    one = gear.either_slot_options("Flask 1", [life, mana])
    two = gear.either_slot_options("Flask 2", [life, mana])
    assert [o.raw for o in one] == ["Lif A", "Lif B", "Lavianga's Spirits", "Melting Maelstrom"]
    assert [o.raw for o in two] == ["Lavianga's Spirits", "Melting Maelstrom", "Lif B", "Lif A"]


def test_gear_options_uses_both_pools_only_when_on(monkeypatch):
    stub = SimpleNamespace(build=SimpleNamespace(equipped={"Belt": item(WAISTGATE)}))
    pools = {"Flask 1": [item("life")], "Flask 2": [item("mana")], "Helmet": [item("hat")]}
    stub.options_by_pool = lambda slot: pools[slot]
    monkeypatch.delenv(gear.SWITCH_EITHER_SLOT_FLASKS, raising=False)
    assert [o.raw for o in gear.Gear.options(stub, "Flask 1")] == ["life"]
    monkeypatch.setenv(gear.SWITCH_EITHER_SLOT_FLASKS, "1")
    assert [o.raw for o in gear.Gear.options(stub, "Flask 1")] == ["life", "mana"]
    assert [o.raw for o in gear.Gear.options(stub, "Flask 2")] == ["mana", "life"]
    assert [o.raw for o in gear.Gear.options(stub, "Helmet")] == ["hat"]
