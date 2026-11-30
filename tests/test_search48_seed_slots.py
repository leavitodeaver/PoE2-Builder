"""SEARCH48 (SEARCHD5's hand-back, the manager 29 Nov ~18:30): a seeded line is held to the build's skill slots too,
counted as PoB counts them (enabled groups with an enabled active gem no item or tree provides: SkillsTab.lua's
UpdateGlobalGemCountAssignments), so a b07 search can no longer deliver 10 groups of 9."""
from __future__ import annotations

import faulthandler
import json
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes
from builder.request.schema import DefenceStyle
from builder.search import objective

ORACLE = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "gate4-20261123-073445.json"
LABEL = "Skill groups over the build's skill slots"


def _groups_deficit(stats: dict, enforced: bool) -> list:
    judge = objective.Objective.__new__(objective.Objective)  # (only what _deficits reads)
    judge.penalties, judge.points_slack, judge.style, judge.groups_enforced = [], 0, DefenceStyle.ANY, enforced
    return [d for d in judge._deficits(stats) if d[0] == LABEL]


def test_a_seeded_line_is_held_to_its_slots_by_pobs_count():
    seed = {objective.SKILL_SLOTS: 9, objective.GEM_GROUPS: 13}  # (13 groups, some disabled: the seed's own count)
    assert _groups_deficit({**seed, objective.GEM_GROUPS_POB: 9}, enforced=False) == []
    assert _groups_deficit({**seed, objective.GEM_GROUPS_POB: 10}, enforced=False) == [(LABEL, 1, True)]  # (b07)
    # (a search's own line: as before, every non-item group counted)
    assert _groups_deficit({**seed, objective.GEM_GROUPS_POB: 9}, enforced=True) == [(LABEL, 4, True)]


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


def test_pobs_count_leaves_a_disabled_group_out(engine):
    fields = [objective.GEM_GROUPS, objective.GEM_GROUPS_POB]
    row = json.loads(ORACLE.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    before = engine.call("stats", fields=fields)
    assert 1 <= before[objective.GEM_GROUPS_POB] <= before[objective.GEM_GROUPS]
    groups = engine.call("groups")["groups"]
    target = next(g for g in groups if g.get("enabled") is not False and not g.get("source")
                  and any(not n.get("support") for n in g.get("gems") or []))
    after = engine.call("setGroup", index=target["index"], enabled=False, fields=fields)["stats"]
    assert after[objective.GEM_GROUPS_POB] == before[objective.GEM_GROUPS_POB] - 1
    assert after[objective.GEM_GROUPS] == before[objective.GEM_GROUPS]  # (the old count keeps a disabled group)
