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
