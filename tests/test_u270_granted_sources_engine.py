"""MISSING13, U270 on real PoB (boots an engine): a skill no gem gives comes from what gives it, and a gem of it counts for nothing.
AUDIT113's A67-683: the Ice Shot request was delivered as a Crushing Earth build with a bow."""
from __future__ import annotations

import pytest

from test_mechr62_engine import engine  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest
from builder.search import granted_sources
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


def made(engine, main, **fields):  # noqa: F811
    payload = make_payload(BuildRequest(level=90, main_skill=main, **fields))
    found, problems = enumerate_skeletons(Context(payload), [main])
    assert found, problems
    search = Search(engine, None, payload, found[0].as_dict(), 0)
    search.setup(quests=False)
    return search


def holding(search, skill) -> list[dict]:
    return [g for g in search.build.groups() if g.get("enabled") is not False and any(x["name"] == skill for x in g["gems"])]


@pytest.mark.parametrize("main", ["Crushing Earth", "Sword Slash", "Maligaro's Extraction"])
def test_a_main_skill_comes_from_its_item(engine, main):  # noqa: F811
    search = made(engine, main)
    held = holding(search, main)
    value = search.summary()
    print("U270", main, [(g["index"], g.get("fromItem"), g.get("source"), [(x["name"], x["level"], x["quality"]) for x in g["gems"]]) for g in held],
          "worn", {s: o.base for s, o in search.build.equipped.items() if o is not None}, "dps", value.get("dps"), search.problems)
    assert len(held) == 1 and held[0].get("fromItem") and held[0].get("main")
    assert not search.sourceless() and not [d for d in value["deficits"] if granted_sources.LABEL in d["label"]]


def test_a_talismans_basic_attack_has_no_quality(engine):  # noqa: F811
    search = made(engine, "Rend")
    held = holding(search, "Rend")
    print("U270 Rend", [[(x["name"], x["level"], x["quality"]) for x in g["gems"]] for g in held])
    assert len(held) == 1 and next(x["quality"] for x in held[0]["gems"] if x["name"] == "Rend") == 0
    assert not search.sourceless()


@pytest.mark.parametrize("main, skill, slot", [("Spark", "Blood Nova", "Belt"), ("Ice Shot", "Toxic Pustules", "Weapon 1")])
def test_a_required_suffix_skill_is_on_its_rare(engine, main, skill, slot):  # noqa: F811
    search = made(engine, main, require={"skills": [skill]})
    held, item = holding(search, skill), search.build.equipped.get(slot)
    print("U270", skill, "in", slot, item and item.base, [(g.get("fromItem"), [(x["name"], x["level"]) for x in g["gems"]]) for g in held], search.problems)
    assert item is not None and f"Grants Skill: Level 20 {skill}" in item.raw
    assert len(held) == 1 and held[0].get("fromItem") and not search.sourceless()


def test_a_gem_of_it_on_a_bow_counts_for_nothing(engine):  # noqa: F811
    search = made(engine, "Ice Shot")
    before = search.summary()["dps"]
    search.build.set_group(gems=[{"name": "Crushing Earth", "level": 20, "quality": 20}], fullDPS=True)
    rows = search.sourceless()
    with_it = search.summary()
    assert [(r["skill"], r["worn"]) for r in rows] == [("Crushing Earth", False)]
    assert [d for d in with_it["deficits"] if granted_sources.LABEL in d["label"] and d["hard"]]
    notes = search.drop_sourceless()
    after = search.summary()["dps"]
    print("U270 bow: without", before, "with the gem", with_it["dps"], "after", after, notes)
    assert notes and "Druidic Staff" in notes[0] and not search.sourceless() and not holding(search, "Crushing Earth")
    assert after == pytest.approx(before, rel=1e-3)


def two_sets(search, raw, off_hand=None) -> None:
    """Puts `raw` into the other weapon set of the build."""
    search.build.call("equip", slot="Weapon 1 Swap", raw=raw, fields=[])
    if off_hand:
        search.build.call("equip", slot="Weapon 2 Swap", raw=off_hand, fields=[])
    search.build.refresh()


def last_check(search) -> list[tuple[str, bool]]:
    """What the finished result's own check says (Run.result reads the facts)."""
    facts = search.build.call("facts", fields=[])
    return [(r["skill"], r["idle"]) for r in granted_sources.sourceless(facts["skillGroups"], facts["items"], search.ctx.all_gems)]


@pytest.mark.parametrize("main, weapon, other", [("Ice Shot", "Bow", "Crushing Earth"), ("Crushing Earth", "Staff", "Ice Shot")])
def test_a_weapon_in_the_other_set_gives_its_skill(engine, main, weapon, other):  # noqa: F811
    """(THE USER, 26 Dec 18:25) A bow and a Druidic Staff, a weapon set each: Crushing Earth is really there, whichever is in hand; Path of
    Building holds the item's group for it, also after saving and loading. Without the staff it has no source again."""
    second = made(engine, other).build.equipped
    raw, off = second["Weapon 1"].raw, getattr(second.get("Weapon 2"), "raw", None)
    search = made(engine, main)
    assert search.build.equipped["Weapon 1"].type == weapon
    two_sets(search, raw, off)
    if other == "Ice Shot":
        search.build.set_group(gems=[{"name": other, "level": 20, "quality": 0}], fullDPS=True)
    held = [g for g in holding(search, "Crushing Earth") if g.get("fromItem")]
    print("U270 two sets", main, [(g["slot"], g["set1"], g["set2"], g.get("main")) for g in held], last_check(search))
    assert len(held) == 1 and held[0]["slot"] == ("Weapon 1 Swap" if main == "Ice Shot" else "Weapon 1")
    assert not search.sourceless() and not last_check(search)
    search.build.set_group(gems=[{"name": "Crushing Earth", "level": 20, "quality": 0}, {"name": "Magnified Area II", "level": 1, "quality": 0}])
    assert not search.sourceless() and not last_check(search) and not search.drop_sourceless()
    search.build.call("loadXml", xml=search.build.call("exportXml")["xml"])
    assert not search.sourceless() and not last_check(search)
    if main == "Ice Shot":
        search.build.call("equip", slot="Weapon 1 Swap", raw=None, fields=[])
        search.build.refresh()
        assert last_check(search) == [("Crushing Earth", False)]


def test_a_weapons_own_attack_comes_from_either_set(engine):  # noqa: F811
    """A bow in hand and a one-handed mace in the other set: Path of Building's own group for Mace Strike stands there for it."""
    search = made(engine, "Ice Shot")
    search.build.set_group(gems=[{"name": "Mace Strike", "level": 20, "quality": 0}])
    assert last_check(search) == [("Mace Strike", False)]  # (no mace in either set)
    base = next(b["name"] for b in search.ctx.data.bases if b["type"] == "One Hand Mace" and not b.get("hidden"))
    two_sets(search, f"Rarity: NORMAL\n{base}\nItem Level: 80")
    held = holding(search, "Mace Strike")
    print("U270 Mace Strike", [(g.get("slot"), g.get("fromItem"), g.get("set1"), g.get("set2")) for g in held], last_check(search))
    assert any(g.get("fromItem") and g.get("slot") == "Weapon 1 Swap" for g in held) and not last_check(search)


def test_an_aura_of_the_set_not_in_use_is_no_source(engine):  # noqa: F811
    """(0.5.5: an aura of an inactive weapon set no longer applies) Transience from a Chronal Sceptre in the other set."""
    sceptre = next(o.raw for o in made(engine, "Raise Zombie", require={"skills": ["Transience"]}).build.equipped.values()
                   if o is not None and o.base == "Chronal Sceptre")
    search = made(engine, "Ice Shot")
    two_sets(search, sceptre)
    held = holding(search, "Transience")
    print("U270 Transience", [(g["slot"], g["set1"], g["set2"], g["skills"]) for g in held])
    assert [g["slot"] for g in held] == ["Weapon 1 Swap"] and not last_check(search)
    search.build.set_group(gems=[{"name": "Transience", "level": 20, "quality": 0}])
    assert last_check(search) == [("Transience", True)] and [r["skill"] for r in search.sourceless()] == ["Transience"]
    notes = search.drop_sourceless()
    print("U270 Transience", notes)
    assert "other weapon set" in notes[0] and not last_check(search)
