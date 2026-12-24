"""(ITEMS30, 1.0.1) Pale Sovereign's Demand on real PoB: the worn items decide which bonuses count, in the build and in every what-if."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import affinity


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


SOCKET = 2491  # a jewel socket near the Witch
FIELDS = ["Life", "FireResistTotal", "FireResist", "TotalDPS"]
PLAIN = {"Helmet": "Iron Crown", "Gloves": "Stocky Mitts", "Boots": "Rough Greaves", "Belt": "Rawhide Belt", "Amulet": "Crimson Amulet",
         "Ring 1": "Iron Ring", "Ring 2": "Iron Ring"}


def rare(base: str, *lines: str) -> str:
    return "\n".join(["Rarity: Rare", "Probe", base, "Implicits: 0", *lines]) + "\n"


def jewel(*names: str, lines: tuple[str, ...] = ()) -> str:
    """The jewel with these Affinities; `lines`: plain modifiers on it, to compare a bonus with."""
    return "\n".join(["Rarity: Unique", affinity.NAME, "Diamond", "Limited to: 1", "Implicits: 0", *map(affinity.line, names), *lines]) + "\n"


def start(engine, skill: str = "Boneshatter 20/0 1", weapon: str = "") -> str:
    """A bare build with a mace and one allocated jewel socket; the socket's slot name."""
    engine.call("newBuild")
    engine.call("setClass", className="Witch", ascendancy="Infernalist")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text=skill, main=True)
    engine.call("equip", slot="Weapon 1", raw=weapon or rare("Flanged Mace", "Adds 40 to 80 Fire Damage"))
    engine.call("allocate", add=[SOCKET])
    return f"Jewel {SOCKET}"


def reached(engine) -> list[str]:
    return [r["text"] for r in engine.call("sourceLines")["lines"] if str(r.get("source", "")).startswith("affinity:")]


def wear(engine, slots, line: str) -> dict:
    for slot in slots:
        stats = engine.call("equip", slot=slot, raw=rare(PLAIN[slot], line), fields=FIELDS)["stats"]
    return stats


def test_each_item_with_a_life_modifier_reaches_the_next_bonus(engine):
    slot = start(engine)
    bare = engine.call("equip", slot=slot, raw=jewel("Lesser Vitae"), fields=FIELDS)["stats"]
    assert reached(engine) == []
    one = wear(engine, ["Helmet"], "+50 to maximum Life")
    without, plain = engine.call("itemDeltas", cases=[{"slot": slot, "raw": jewel()}, {
        "slot": slot, "raw": jewel(lines=("+30 to maximum Life",))}], fields=FIELDS)["results"]
    assert one["Life"] == plain["Life"] >= without["Life"] + 30 and without["Life"] > bare["Life"]
    assert reached(engine) == ["+30 to maximum Life"]
    wear(engine, ["Gloves", "Boots"], "+20 to maximum Life")
    assert reached(engine) == affinity.table()["Lesser Vitae"]["lines"]


def test_an_item_counts_once_and_another_modifier_type_not_at_all(engine):
    slot = start(engine)
    engine.call("equip", slot=slot, raw=jewel("Lesser Vitae", "Moderate Dispersion"))
    engine.call("equip", slot="Helmet", raw=rare(PLAIN["Helmet"], "+50 to maximum Life", "+2 Life Regeneration per second", "+30 to Accuracy Rating"))
    found = engine.call("affinities")
    assert [a["items"] for a in found["affinities"]] == [[1, 1], [0, 0]]
    assert found["worn"][0]["slot"] == "Helmet" and {"life", "attack"} <= set(found["worn"][0]["tags"])


def test_a_what_if_counts_its_own_item(engine):
    """The gear search scores items by what-ifs: a Fire Resistance ring is worth the bonus it unlocks too."""
    slot = start(engine)
    engine.call("equip", slot=slot, raw=jewel("Moderate Dispersion"), fields=FIELDS)
    before = engine.call("stats", fields=FIELDS)
    ring = rare("Iron Ring", "+200% to Fire Resistance")
    trial = engine.call("itemDeltas", cases=[{"slot": "Ring 1", "raw": ring}], fields=FIELDS)["results"][0]
    worn = engine.call("equip", slot="Ring 1", raw=ring, fields=FIELDS)["stats"]
    assert trial["FireResistTotal"] == worn["FireResistTotal"] == before["FireResistTotal"] + 215 and worn["FireResist"] == 75
    both = engine.call("equip", slot="Ring 2", raw=ring, fields=FIELDS)["stats"]
    assert both["FireResist"] == 76  # (two items: +1% to Maximum Fire Resistance)


def test_a_what_if_jewel_and_the_undo_leave_the_build_as_it_was(engine):
    slot = start(engine)
    wear(engine, ["Helmet", "Gloves", "Boots"], "+20 to maximum Life")
    before = engine.call("stats", fields=FIELDS)
    lesser, thirty, greater, sixty = engine.call("itemDeltas", fields=FIELDS, cases=[{"slot": slot, "raw": raw} for raw in (
        jewel("Lesser Vitae"), jewel(lines=("+30 to maximum Life",)), jewel("Greater Vitae"), jewel(lines=("+60 to maximum Life",)))])["results"]
    assert lesser["Life"] == thirty["Life"] >= before["Life"] + 30
    assert greater["Life"] == sixty["Life"] >= before["Life"] + 60
    assert engine.call("stats", fields=FIELDS) == before and reached(engine) == []


def test_seven_fire_items_raise_the_level_of_fire_skills(engine):
    """The seventh bonus has to reach the gems, before PoB makes its skills."""
    slot = start(engine, "Fireball 20/0 1", rare("Withered Wand", "(74-89)% increased Fire Damage"))
    six = ["Helmet", "Gloves", "Boots", "Belt", "Amulet"]
    wear(engine, six, "+1% to Fire Resistance")
    engine.call("equip", slot=slot, raw=jewel("Greater Molten"))
    assert affinity.table()["Greater Molten"]["lines"][6] == "+1 to Level of all Fire Skills"
    before = engine.call("stats", fields=FIELDS)
    assert len(reached(engine)) == 6
    ring = rare("Iron Ring", "+1% to Fire Resistance")
    same = rare("Iron Ring", "+1% to Fire Resistance", "+1 to Level of all Fire Spell Skills")
    seven = engine.call("equip", slot="Ring 1", raw=ring, fields=FIELDS)["stats"]
    assert len(reached(engine)) == 7 and seven["TotalDPS"] > 1.03 * before["TotalDPS"]
    engine.call("equip", slot=slot, raw=None)
    plain = engine.call("equip", slot="Ring 1", raw=ring, fields=FIELDS)["stats"]
    levelled = engine.call("equip", slot="Ring 1", raw=same, fields=FIELDS)["stats"]
    assert seven["TotalDPS"] / before["TotalDPS"] == pytest.approx(levelled["TotalDPS"] / plain["TotalDPS"], rel=0.02)


def test_under_the_old_rules_it_does_nothing(engine, monkeypatch):
    slot = start(engine)
    engine.call("equip", slot=slot, raw=jewel("Lesser Vitae"))
    wear(engine, ["Helmet"], "+50 to maximum Life")
    assert reached(engine) == ["+30 to maximum Life"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert engine.call("affinities") == {"active": False}
