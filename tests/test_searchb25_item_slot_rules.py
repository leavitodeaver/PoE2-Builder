"""(SEARCHB25; POBA4's redo ranks 534 / 535) an equipped item's own "Can't use ..." line restricts the gear round:
The Bringer of Rain's "Can't use Body Armour" and Thief's Torment's "Can't use other Rings" (gear.ITEM_SLOT_RESTRICTIONS,
gear.OTHER_RINGS). Before, the round bought and kept a Body Armour / a second ring PoB's calculation drops. Pure."""

from __future__ import annotations

import pytest

from builder.search import gear as gear_mod
from builder.search.context import ItemOption
from builder.search.gear import Gear, SlotSpec, item_rules, restricts_slots


def item(name: str, raw: str, item_type: str, unique: bool = False, rare: bool = False) -> ItemOption:
    return ItemOption(name=name, base="Base", type=item_type, sub_type=None, raw=raw, unique=unique, price=1.0,
                      confidence="found", level=1, rare=rare)


BRINGER = item("The Bringer of Rain", "Rarity: UNIQUE\nThe Bringer of Rain\nDecorated Helm\n"
               "{variant:2}+(20-30) to Strength\nCan't use Body Armour", "Helmet", unique=True)
THIEF = item("Thief's Torment", "Rarity: UNIQUE\nThief's Torment\nEmerald Ring\nCan't use other Rings", "Ring",
             unique=True)
VEST = item("Plain Vest", "Rarity: Normal\nPlain Vest", "Body Armour")
RARE_VEST = item("Rare Vest", "Rarity: Rare\nRare Vest\nPlain Vest", "Body Armour", rare=True)
RING = item("Rare Ring", "Rarity: Rare\nRare Ring\nEmerald Ring", "Ring", rare=True)
CAP = item("Plain Cap", "Rarity: Normal\nPlain Cap", "Helmet")


class FakeCtx:
    budget = float("inf")


class FakeBuild:
    """The restriction code's view: sourceLines (the equipped items' applied lines), commits, equip."""

    def __init__(self) -> None:
        self.commits = 0
        self.equipped: dict[str, ItemOption] = {}
        self.locked_slots: set[str] = set()
        self.score = 0.0
        self.ctx = FakeCtx()
        self.extra: list[str] = []

    def _build_texts(self) -> list[str]:
        lines = list(self.extra)
        for option in self.equipped.values():
            lines += [line for line in gear_mod.item_lines(option.raw)]
        return lines

    def spent(self) -> float:
        return 0.0

    def equip(self, slot: str, option: ItemOption | None, active: bool | None = None) -> float:
        if option is None:
            self.equipped.pop(slot, None)
        else:
            self.equipped[slot] = option
        self.commits += 1
        return self.score

    def item_deltas(self, cases: list[dict]) -> list[tuple[float, dict]]:
        return [(1.0, {}) for _ in cases]


def gear_for() -> tuple[Gear, FakeBuild]:
    build = FakeBuild()
    g = Gear.__new__(Gear)
    g.build, g.ctx, g.resolve = build, build.ctx, None
    g.slots = {"Body Armour": SlotSpec("Body Armour"), "Helmet": SlotSpec("Helmet"), "Ring 1": SlotSpec("Ring"),
               "Ring 2": SlotSpec("Ring")}
    g._options = {"Body Armour": [VEST, RARE_VEST], "Helmet": [CAP, BRINGER], "Ring 1": [RING, THIEF],
                  "Ring 2": [RING, THIEF]}
    g.rares = {"Body Armour": RARE_VEST, "Ring 2": RING}
    return g, build


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv(gear_mod.SWITCH_ITEM_SLOT_RULES, raising=False)


def test_the_lines_read_off_the_items():
    assert restricts_slots(BRINGER) and restricts_slots(THIEF)
    assert not restricts_slots(VEST) and not restricts_slots(RING) and not restricts_slots(None)
    assert "Can't use Body Armour" in gear_mod.item_lines(BRINGER.raw)  # (PoB's {variant} tags stripped)


def test_nothing_restricted_without_the_items():
    g, build = gear_for()
    build.equipped.update({"Helmet": CAP, "Ring 1": RING})
    assert all(g.restriction(s) is None for s in g.slots)
    assert g.options("Body Armour") == [VEST, RARE_VEST]


def test_bringer_of_rain_takes_the_body_armour_off_and_offers_none():
    g, build = gear_for()
    build.equipped.update({"Body Armour": RARE_VEST, "Helmet": BRINGER})
    build.commits += 1
    assert g.restriction("Body Armour") == "empty" and g.restriction("Helmet") is None
    assert g.options("Body Armour") == [] and g.build_rare("Body Armour", deadline=float("inf")) is None
    notes = g.enforce_restrictions()
    assert "Body Armour" not in build.equipped and "Body Armour" not in g.rares and notes
    # the helmet swapped for another one: the slot is open again
    build.equip("Helmet", CAP)
    assert g.restriction("Body Armour") is None and g.options("Body Armour") == [VEST, RARE_VEST]


def test_thiefs_torment_empties_the_other_ring_slot_only():
    g, build = gear_for()
    build.equipped.update({"Ring 1": THIEF, "Ring 2": RING})
    build.commits += 1
    assert g.restriction("Ring 2") == "empty" and g.restriction("Ring 1") is None
    g.enforce_restrictions()
    assert build.equipped == {"Ring 1": THIEF}


def test_a_third_ring_slot_is_other_too():
    rules = item_rules({"Can't use other Rings"}, {"Ring 2": THIEF}, ["Ring 1", "Ring 2", "Ring 3", "Helmet"])
    assert rules == {"Ring 1": "empty", "Ring 3": "empty"}


def test_two_copies_leave_one():
    g, build = gear_for()
    build.equipped.update({"Ring 1": THIEF, "Ring 2": THIEF})
    build.commits += 1
    assert g.restriction("Ring 1") == g.restriction("Ring 2") == "empty"
    g.enforce_restrictions()
    assert list(build.equipped.values()) == [THIEF]


def test_a_line_pob_does_not_apply_restricts_nothing():
    # the item is equipped, but its line isn't among the build's applied lines (an unselected variant, a hidden ring)
    assert item_rules(set(), {"Ring 1": THIEF, "Helmet": BRINGER}, ["Ring 1", "Ring 2", "Body Armour"]) == {}


def test_switch_off_is_the_old_reading(monkeypatch):
    monkeypatch.setenv(gear_mod.SWITCH_ITEM_SLOT_RULES, "0")
    g, build = gear_for()
    build.equipped.update({"Body Armour": RARE_VEST, "Helmet": BRINGER, "Ring 1": THIEF, "Ring 2": RING})
    build.commits += 1
    assert all(g.restriction(s) is None for s in g.slots)


# (SEARCHB25) the adaptive slot order: a plain Normal placeholder (the skeleton's white weapon) counts as empty -------

def test_a_white_placeholder_weapon_goes_with_the_empty_slots():
    from builder.search.gear import adaptive_order, placeholder

    white = item("Dueling Wand", "Rarity: Normal\nDueling Wand", "Wand")
    rare = item("Rare Wand", "Rarity: Rare\nRare Wand\nDueling Wand", "Wand", rare=True)
    assert placeholder(None) and placeholder(white) and not placeholder(rare) and not placeholder(THIEF)
    equipped = {"Weapon 1": white, "Helmet": CAP, "Body Armour": RARE_VEST}
    order = adaptive_order(["Weapon 1", "Body Armour", "Helmet", "Amulet"],
                           lambda s: placeholder(equipped.get(s)), {})
    assert order == ["Weapon 1", "Helmet", "Amulet", "Body Armour"]
    equipped["Weapon 1"] = rare  # once the search has put a rare there, it's ordered by its gain like the rest
    order = adaptive_order(["Weapon 1", "Body Armour", "Helmet", "Amulet"],
                           lambda s: placeholder(equipped.get(s)), {"Weapon 1": 1.0, "Body Armour": 2.0})
    assert order == ["Helmet", "Amulet", "Body Armour", "Weapon 1"]
