"""(UI10, 22 Dec 2026; the manager 03:25) On real PoB: a gloves-only run, its finish included, ends with the same amulet, body
armour, supports and skills it started with. The builds are two short runs' results (POE2T18964, POE2T18968): before, the
finish of the first one's gloves-only run changed the amulet and the body armour, filled support sockets and added a skill
pair, and its gloves grant the main skill, which a run that swapped them lost."""

from __future__ import annotations

import faulthandler

import pytest

from builder import ROOT
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import outside_part
from builder.search.context import make_payload

CODES = ROOT / "tests" / "fixtures" / "codes"
GLOVES = {"kind": "slot", "slot": "Gloves"}


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.mark.own_pob_engine  # (a search's calls differ run to run)
@pytest.mark.parametrize("name, main", [("one_part_spark_wand", "Spark"), ("one_part_thunderfist_main", "Crackling Palm")])
def test_a_gloves_only_run_leaves_the_rest_of_the_build_as_it_was(engine, name, main):
    from builder.search.focus import focus_task
    from builder.search.inner import finalize_task, seed_task

    code = (CODES / f"{name}.txt").read_text(encoding="utf-8").strip()
    payload = make_payload(BuildRequest(class_name="Sorceress", level=30, seed_code=code, objective="boss", focus=GLOVES,
                                        require={"skills": ["Spark"]}, origin={"kind": "focus", "central_skill": main}))
    skeleton = seed_task(engine, None, payload)["skeleton"]
    found = focus_task(engine, None, payload, skeleton, 20.0, GLOVES)
    final = finalize_task(engine, None, payload, found["skeleton"], found["state"], 0.0)
    before, after = outside_part.read(code), outside_part.read(final["code"])
    for slot in sorted((set(before["items"]) | set(after["items"])) - {"Gloves"}):
        assert sorted(before["items"].get(slot, ())) == sorted(after["items"].get(slot, ())), slot
    assert before["tree"] == after["tree"]
    # every skill and support still in its group (a level the build can't use may be lowered, each change named)
    gems = lambda build: sorted([g[0] for g in group["gems"]] for group in build["groups"] if group["slot"] != "Gloves")
    assert gems(before) == gems(after)
    said = outside_part.changes(before, after, GLOVES)
    assert all(" level " in line or "switched off" in line for line in said), (said, final["held_log"])
    lead = lambda build: {group["gems"][0][0] for group in build["groups"] if group["gems"]}
    assert main in lead(before) and main in lead(after), found["focus"]["undone"]
