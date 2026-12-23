"""MECHR61 for TRAIN190 on real PoB (boots an engine): Pounce's wolves die with the fight (row 1), a reader of an Infusion pays
for the presses that make it (row 2), and a required skill that a passive grants is held (row 5). The file plans on the 1.0
passive tree, as the site does, whatever the runner's POE2_TREE says (row 5's skills have no build on the 0.5 tree)."""
from __future__ import annotations

import faulthandler
import os

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import assumptions, models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MANA = "+20000 to maximum Mana\nRegenerate 5000 Mana per second\n300000% increased Spell Damage"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob import tree10
    from builder.pob.engine import PobEngine

    if tree10.ensure() is None:
        pytest.skip("no 1.0 tree")
    enabled, old = faulthandler.is_enabled(), os.environ.get("POE2_TREE")
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    os.environ["POE2_TREE"] = "1.0"  # (TRAIN190: the train's runner doesn't set it)
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if old is None:
            os.environ.pop("POE2_TREE", None)
        else:
            os.environ["POE2_TREE"] = old
        if enabled:
            faulthandler.enable()


def start(engine, main: str, required: list[str] | None = None, **request) -> tuple[Search, Context]:
    payload = make_payload(BuildRequest(main_skill=main, **request, **({"require": Choices(skills=required)} if required else {})))
    context = Context(payload)
    search = Search(engine, None, payload, enumerate_skeletons(context, [main])[0][0].as_dict(), 0)
    search.setup(quests=False)
    return search, context


def rest(search: Search) -> float:
    for _ in range(10):
        if not search.settle():
            break
    return search.build.objective.dps(search.build.stats)


def test_a_required_pounces_wolves_are_only_counted_while_alive(engine, monkeypatch):
    seen = {}
    for on in (False, True):
        monkeypatch.setattr(models, "WOLVES_ALIVE", on)
        search, _ = start(engine, "Shred", ["Pounce"], level=90)
        seen[on] = rest(search)
    print("Pounce, wolves always there / while alive", seen)
    assert 0 < seen[True] < 0.5 * seen[False]  # (POE2T36850: 401.4 -> 53.8)


def test_an_inhibitor_pays_for_the_frost_bomb_it_reads(engine, monkeypatch):
    def built(support: bool) -> Search:
        search, _ = start(engine, "Spark", ascendancies=["Stormweaver"])
        if support:
            search.build.set_group(index=search.build.main_group()["index"], gems=[
                {"name": "Spark", "level": 20, "quality": 20}, {"name": "Cold Inhibitor", "level": 1, "quality": 0}])
        search.build.call("addSkillGroup", text="Frost Bomb 20/0 1")
        search.build.call("setConfig", vars={"customMods": MANA}, fields=[])
        return search

    unread = built(False)
    rest(unread)
    assert not getattr(unread.build, assumptions.REMNANT_PRESS_OFFERED, None)  # (nothing reads it: nothing is charged)
    free = built(True)
    with monkeypatch.context() as patch:
        patch.setattr(assumptions, "remnants_read", lambda *a, **k: None)
        before = rest(free)
    paid = built(True)
    charged = rest(paid)
    assert "Frost Bomb" in getattr(paid.build, assumptions.REMNANT_PRESS_OFFERED)
    paid.choose_remnant_press()
    chosen = rest(paid)
    print("Inhibitor + Frost Bomb: free / every press charged / the search's rate", before, charged, chosen)
    assert charged < 0.95 * before and charged <= chosen < before  # (POE2T36856: 384,427 / 323,803 / 347,759)


@pytest.mark.parametrize("skill", ["Blood Reservoir", "Assassin's Mark"])
def test_a_required_skill_a_passive_grants_is_held(engine, skill):
    search, context = start(engine, "Spark", [skill])
    search.tree.ascendancy_round()  # (the search's own round: setup allocates no ascendancy passive)
    search.resolve()
    held = {x.get("name") for g in search.build.groups() for x in [*(g.get("gems") or []), *(g.get("skills") or [])]}
    ascendancy = search.build.call("facts", fields=[]).get("ascendClassName")
    print(skill, ascendancy, context.skill_source(skill))
    assert skill in held and ascendancy in context.ascendancies
