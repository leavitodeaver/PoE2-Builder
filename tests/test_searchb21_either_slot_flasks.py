"""SEARCHB21: Waistgate's either-slot flasks behind POE2_SEARCH_EITHER_SLOT_FLASKS (pure: stub items, no PoB engine)."""
from types import SimpleNamespace

from builder.search import gear

WAISTGATE = "\n".join(["Rarity: Unique", "Waistgate", "Heavy Belt", "Life and Mana Flasks can be equipped in either slot"])


def item(raw: str):
    return SimpleNamespace(raw=raw)


def test_either_slot_needs_the_switch_and_the_line(monkeypatch):
    equipped = {"Belt": item(WAISTGATE), "Flask 1": None}
    monkeypatch.setenv(gear.SWITCH_EITHER_SLOT_FLASKS, "0")
    assert not gear.either_slot_flasks(equipped)  # (=0: off)
    monkeypatch.delenv(gear.SWITCH_EITHER_SLOT_FLASKS, raising=False)
    assert gear.either_slot_flasks(equipped)  # (ON by default, SEARCHB24)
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
    monkeypatch.setenv(gear.SWITCH_EITHER_SLOT_FLASKS, "0")
    assert [o.raw for o in gear.Gear.options(stub, "Flask 1")] == ["life"]
    monkeypatch.delenv(gear.SWITCH_EITHER_SLOT_FLASKS, raising=False)
    assert [o.raw for o in gear.Gear.options(stub, "Flask 1")] == ["life", "mana"]
    assert [o.raw for o in gear.Gear.options(stub, "Flask 2")] == ["mana", "life"]
    assert [o.raw for o in gear.Gear.options(stub, "Helmet")] == ["hat"]


LAVIANGA = "\n".join(["Rarity: Unique", "Lavianga's Spirits", "Ultimate Mana Flask", "Recovers 50% of Mana"])


def test_flask_slot_pool_takes_the_base_when_mechc96s_reader_is_in(monkeypatch):
    """(SEARCHB22) gear.flask_slot_pool: the slot's pool with the old one-argument flasks.slot_pool; the BASE's pool
    through MECHC96's slot_pool(slot, raw) (a Mana flask in Flask 1 reads Mana)."""
    monkeypatch.setattr(gear, "slot_pool", lambda slot: {"Flask 1": "Life", "Flask 2": "Mana"}.get(slot))
    assert gear.flask_slot_pool("Flask 1", LAVIANGA) == "Life"  # (before a43aa62d: the old answer)
    base = lambda slot, raw=None: ("Mana" if raw and "Mana Flask" in raw else {"Flask 1": "Life", "Flask 2": "Mana"}.get(slot))
    monkeypatch.setattr(gear, "slot_pool", base)
    assert gear.flask_slot_pool("Flask 1", LAVIANGA) == "Mana"
    assert gear.flask_slot_pool("Flask 1", "") == "Life" and gear.flask_slot_pool("Flask 2", None) == "Mana"


def test_flask_rate_and_recovery_read_a_mana_flask_in_flask_1(monkeypatch):
    """(SEARCHB22) Gear.flask_rate('Mana') finds a Mana flask in Flask 1, and recovery_stats sums its recovery as Mana,
    once the base pool is read (MECHC96's reader stubbed)."""
    base = lambda slot, raw=None: ("Mana" if raw and "Mana Flask" in raw else {"Flask 1": "Life", "Flask 2": "Mana"}.get(slot))
    monkeypatch.setattr(gear, "slot_pool", base)
    seen = []
    monkeypatch.setattr(gear, "charges_per_second", lambda info, charges, pool: seen.append(("rate", pool)) or 2.0)
    monkeypatch.setattr(gear, "recovery_per_second",
                        lambda info, charges, pool, raw: seen.append(("rec", pool)) or 10.0)
    stub = SimpleNamespace(build=SimpleNamespace(equipped={"Flask 1": item(LAVIANGA), "Flask 2": None}), charges=None)
    stub.flask_info = lambda raws: [{"chargesMax": 60} for _ in raws]
    assert gear.Gear.flask_rate(stub, "Mana") == (2.0, 60.0)
    assert gear.Gear.flask_rate(stub, "Life") == (0.0, 0.0)
    totals = gear.Gear.recovery_stats(stub)
    assert totals[gear.RECOVERY_FIELDS["Mana"]] == 10.0 and totals[gear.RECOVERY_FIELDS["Life"]] == 0.0
