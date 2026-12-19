"""REQ1 (THE USER 18 Dec 2026: "we need to add item rarity as an optional requirement"): the optional item rarity floor,
Floors.item_rarity. Pure tests (no PoB): the schema, the compiled floor, its result row, the objective's percent
reading, the closing step's affix line and the bridge hook's presence."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from builder import ROOT
from builder.data import GameData
from builder.request.constraints import (FACT_FIELDS, RARITY_LABEL, RARITY_STAT, Penalty, compile_request,
                                         rarity_check)
from builder.request.schema import BuildRequest, Floors
from builder.search import objective as obj
from builder.search.gear import GAP_LINES

FIXTURE = Path(__file__).parent / "fixtures" / "requests" / "item_rarity_mapper.json"


@pytest.fixture(scope="module")
def data():
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_the_floor_is_off_by_default_and_bounded():
    assert Floors().item_rarity is None
    assert Floors(item_rarity=80).item_rarity == 80
    assert Floors(item_rarity=-20).item_rarity == -20  # (a build may carry reduced rarity; a floor below 0 is allowed)
    with pytest.raises(ValidationError):
        Floors(item_rarity=-101)
    with pytest.raises(ValidationError):
        Floors(item_rarity=10001)


def test_the_request_example_carries_it():
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert BuildRequest(**body).floors.item_rarity == 60


def penalties(request: BuildRequest, data) -> dict[str, Penalty]:
    compiled = compile_request(request, data)
    return {p.stat: p for p in [*compiled.penalties, *compiled.soft_penalties]}


def test_no_floor_unless_asked(data):
    assert RARITY_STAT not in penalties(BuildRequest(main_skill="Spark", level=90), data)


def test_a_set_floor_is_a_hard_floor_at_any_level(data):
    for level in (30, 90):  # (unlike movement speed, not tied to the endgame: the user's floor, whenever asked)
        found = penalties(BuildRequest(main_skill="Spark", level=level, floors={"item_rarity": 60}), data)
        p = found[RARITY_STAT]
        assert (p.label, p.floor, p.soft) == (RARITY_LABEL, 60, False)
        assert p.deficit({RARITY_STAT: 30.0}) == pytest.approx(0.5)
        assert p.deficit({RARITY_STAT: 75.0}) == 0.0


def test_its_stats_are_in_every_result_facts():
    assert {RARITY_STAT, "ItemRarityExclusive", "ItemRarityBlocked"} <= set(FACT_FIELDS)


def row(stats: dict, floor: float = 60):
    return rarity_check(Penalty(RARITY_LABEL, RARITY_STAT, floor), {"stats": stats})


def test_the_row_says_met_or_short_by_how_much():
    met = row({RARITY_STAT: 72.0})
    assert met.ok is True and met.delivered == "72" and met.requested == "≥ 60"
    short = row({RARITY_STAT: 38.0})
    assert short.ok is False and short.delivered == "38 (short by 22)"
    assert "isn't counted" in short.note  # (rarity from how an enemy dies: named, not counted)


def test_the_row_names_an_exclusion_or_a_block():
    assert "only its own rarity counts" in row({RARITY_STAT: 20.0, "ItemRarityExclusive": 1}).note
    assert "no increase counts" in row({RARITY_STAT: 0.0, "ItemRarityBlocked": 1}).note
    missing = row({})
    assert missing.ok is False and "read as 0" in missing.note


def test_the_compiled_check_uses_the_row(data):
    compiled = compile_request(BuildRequest(main_skill="Spark", level=90, floors={"item_rarity": 60}), data)
    facts = {"className": "", "ascendClassName": "", "skillGroups": [], "passives": [], "items": [], "warnings": [],
             "stats": {RARITY_STAT: 45.0}}
    rows = []
    for check in compiled.checks:
        try:
            rows.append(check(facts))
        except (KeyError, TypeError, AttributeError):
            continue  # (other rows need facts this pure test doesn't make)
    mine = [r for r in rows if r.label == RARITY_LABEL]
    assert len(mine) == 1 and mine[0].delivered == "45 (short by 15)" and mine[0].ok is False


def test_the_objective_reads_its_gap_in_points():
    assert RARITY_STAT in obj.PERCENT_FLOOR_STATS


def test_the_closing_step_knows_its_affix_line():
    pattern = GAP_LINES[RARITY_LABEL]
    assert pattern.search("24% increased Rarity of Items found")
    # (not rarity that depends on how an enemy dies, nor fish)
    assert not pattern.search("30% increased Rarity of Items Dropped by Enemies killed with a Critical Hit")
    assert not pattern.search("25% increased Rarity of Fish Caught")


def test_the_bridge_writes_it_in_every_pass():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "function bridge.setItemRarity(env)" in text
    hook = text.index("wrappedPerform = function(env, ...)")
    assert "bridge.setItemRarity(env)" in text[hook:hook + 3000]
    for line in ("your other modifiers to rarity of items found do not apply",
                 "you cannot increase the rarity of items found"):
        assert line in text
