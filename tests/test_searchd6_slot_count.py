"""SEARCHD6: one skill-slot count for the search, the seed's setup and the delivered result's "PoB warnings" check.

- The bridge's LedgerGemGroupsPoB (SEARCH48: as PoB's SkillsTab:UpdateGlobalGemCountAssignments counts, 1805-1850: an
  enabled group with an enabled skill gem no item or tree provides; supports never decide it) is what the objective holds
  a seeded line to, what inner.fit_seed_limits fits a pasted build to, and now what bridge.facts makes the "too many gem
  groups" warning from. PoB's own line reads GlobalGemAssignments, refreshed only when its Skills tab redraws: b07's
  result freshly loaded read 10 there while PoB's count after the calculation read 9 (POE2T6151 / 6154).
- (The result's group 14, four supports and no skill gem, is PoB's cached state of the removed Eagle Pillar group:
  removed="true", written on export so the supports return with the item; not a live group, never counted.)

Fixture: example07_delivered_leftover_supports.txt is SEARCHD5's POE2T6147 b07 result code, delivered "infeasible" on
PoB's "too many gem groups" (10 of 9).
"""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes

CODES = Path(__file__).parent / "fixtures" / "codes"
FIELDS = ["LedgerGemGroupsPoB", "LedgerSkillSlots"]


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


def _too_many(engine) -> list[str]:
    return [w for w in engine.call("facts", fields=[])["warnings"] if "too many gem groups" in w]


SUPPORTS = [{"name": "Cooldown Recovery II", "level": 1, "quality": 0},
            {"name": "Magnified Area II", "level": 1, "quality": 0}]


def test_the_reloaded_result_is_within_its_slots_and_a_leftover_is_not_counted(engine):
    # (PoB's loader drops a supports-only group, so the delivered code reloads without it; the search's live build had it)
    engine.call("loadXml", xml=codes.decode((CODES / "example07_delivered_leftover_supports.txt").read_text().strip()))
    before = engine.call("stats", fields=FIELDS)
    assert before["LedgerSkillSlots"] == 9 and before["LedgerGemGroupsPoB"] == 9 and not _too_many(engine)
    added = engine.call("setGroup", gems=SUPPORTS, fields=FIELDS)  # (a leftover, as b07's search left one)
    assert added["stats"]["LedgerGemGroupsPoB"] == 9  # (supports never decide PoB's count)
    assert not _too_many(engine)  # (nor the delivered warning: the same count)
    after = engine.call("removeGroup", index=added["group"]["index"], fields=FIELDS)["stats"]
    assert after["LedgerGemGroupsPoB"] == 9 and not _too_many(engine)


def test_switching_a_group_on_and_off_moves_pobs_warning_at_once(engine):
    """The warning follows a group switched on or off at once, with the count the search reads (PoB's own line kept the
    count from before the last load's calculation until its Skills tab redrew)."""
    engine.call("loadXml", xml=codes.decode((CODES / "example07_delivered_leftover_supports.txt").read_text().strip()))
    assert not _too_many(engine)
    groups = engine.call("groups")["groups"]
    off = next(g for g in groups if g.get("enabled") is False and not g.get("fromItem")
               and any(not x["support"] for x in g["gems"]))
    count = engine.call("setGroup", index=off["index"], enabled=True, fields=FIELDS)["stats"]["LedgerGemGroupsPoB"]
    assert count == 10 and _too_many(engine) == ["You have too many gem groups allocated. Max allowed is 9. You have 10 "
                                                 "non-item/non-granted gem groups allocated."]
    engine.call("setGroup", index=off["index"], enabled=False, fields=FIELDS)
    assert not _too_many(engine)
