"""SEARCH51 (the manager 30 Nov 18:11-18:41; MECHC81's POE2T0791-0797; RESEARCH76 R76-3; THE USER: "an item-granted
skill adds a skill slot and then immediately fills that slot with its skill"): a group whose first skill gem is an item- or
tree-granted Meta costs 0 of the build's skill slots, whatever is socketed into it; and a gate reference is never
hard-failed on the slot count (Objective.slots_hard)."""
from __future__ import annotations

import faulthandler

import pytest

from builder import ROOT
from builder.data import GameData
from builder.pob import codes
from builder.request.schema import DefenceStyle
from builder.search import objective

LABEL = "Skill groups over the build's skill slots"


def _slot_deficits(stats: dict, hard: bool, enforced: bool = False) -> list:
    judge = objective.Objective.__new__(objective.Objective)  # (only what _deficits reads)
    judge.penalties, judge.points_slack, judge.style, judge.groups_enforced = [], 0, DefenceStyle.ANY, enforced
    judge.slots_hard = hard
    return [d for d in judge._deficits(stats) if d[0] == LABEL]


def test_a_reference_is_never_hard_failed_on_the_slot_count():
    over = {objective.SKILL_SLOTS: 9, objective.GEM_GROUPS: 11, objective.GEM_GROUPS_POB: 11}
    assert _slot_deficits(over, hard=True) == [(LABEL, 2, True)]
    assert _slot_deficits(over, hard=False) == []


def test_an_objective_holds_its_lines_to_the_slots_by_default():
    judge = objective.Objective.__new__(objective.Objective)
    assert getattr(judge, "slots_hard", True) is True  # (_deficits' default for an Objective made before the field)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    yield pob
    pob.close()
    if enabled:
        faulthandler.enable()


FIELDS = [objective.GEM_GROUPS_POB, objective.GEM_GROUPS, objective.SKILL_SLOTS, objective.GRANTED_SLOTS]


@pytest.mark.parametrize("ref", ["2b75b", "2b75d"])
def test_a_granted_metas_socketed_skill_uses_no_slot(engine, ref):
    """2b75b: the wand's Spellslinger holding Detonate Dead and Bijouborne's Cast on Charm Use holding Ball Lightning;
    2b75d: Thundergod's Wrath holding Ball Lightning and Cast on Critical holding Snap / Living Bomb. PoB's own counter
    read both 11 groups of 9; the real characters use 9."""
    engine.call("loadXml", xml=codes.decode((ROOT / "benchmarks" / "reference" / f"{ref}.txt").read_text().strip()))
    stats = engine.call("stats", fields=FIELDS)
    assert stats[objective.GEM_GROUPS_POB] == 9, stats
    assert stats[objective.GEM_GROUPS_POB] <= stats[objective.SKILL_SLOTS]
    assert stats[objective.GRANTED_SLOTS] >= 2, stats  # (each fills the slot it adds)
