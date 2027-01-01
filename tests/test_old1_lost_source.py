"""(OLD1, U300) A code's own copy of an item's skill, whose item the search replaced, goes out before the finish reads the build."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import granted_sources, inner

SKILL, OTHER = "Crushing Earth", "Ice Shot"


def search_with(main_is_lost: bool, item: bool):
    """A build with Ice Shot, a copy of Crushing Earth with a support, and (item) the staff's own group for it."""
    groups = [{"index": 1, "main": not main_is_lost, "enabled": True, "fullDPS": True, "gems": [{"name": OTHER, "level": 20, "quality": 0, "support": False}]},
              {"index": 2, "main": main_is_lost, "enabled": True, "fullDPS": True, "gems": [
                  {"name": SKILL, "level": 20, "quality": 0, "support": False}, {"name": "Magnified Area II", "level": 1, "quality": 0, "support": True}]}]
    if item:
        groups.append({"index": 3, "enabled": False, "fullDPS": False, "fromItem": True, "slot": "Weapon 1", "gems": [{"name": SKILL}]})
    build = SimpleNamespace(groups=lambda: groups, equipped={}, score=1.0, call=lambda *a, **k: {"items": []},
                            remove_group=lambda index: groups.remove(next(g for g in groups if g["index"] == index)))
    made = SimpleNamespace(build=build, ctx=SimpleNamespace(all_gems={}, granted_by={}, granting_bases=lambda *a: []), problems=[], settled=[])
    made.sourceless = lambda: inner.Search.sourceless(made)
    made.drop_sourceless = lambda **k: inner.Search.drop_sourceless(made, **k)
    made.settle = lambda: made.settled.append(1)
    return made, groups


@pytest.fixture(autouse=True)
def the_games_word(monkeypatch):
    monkeypatch.setattr(granted_sources, "not_gems", lambda groups: {SKILL: "a Druidic Staff"})


def test_a_copy_without_its_item_goes_out():
    search, groups = search_with(main_is_lost=False, item=False)
    trace = []
    inner.lost_sources(search, trace)
    assert [g["gems"][0]["name"] for g in groups] == [OTHER] and search.settled and not search.sourceless()
    assert SKILL in search.problems[0] and "no longer has" in search.problems[0] and trace


def test_a_copy_beside_its_item_stays():
    search, groups = search_with(main_is_lost=False, item=True)
    inner.lost_sources(search, [])
    assert len(groups) == 3 and not search.problems and not search.settled


def test_the_main_skill_stays_for_the_refusal():
    search, groups = search_with(main_is_lost=True, item=False)
    inner.lost_sources(search, [])
    assert len(groups) == 2 and not search.problems and search.sourceless()
