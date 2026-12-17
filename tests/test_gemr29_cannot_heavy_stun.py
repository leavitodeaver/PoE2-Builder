"""GEMR29 (MECHR26 row 27, an OVERCOUNT): a side group scored on a stat set carrying cannot_heavy_stun (Boneshatter's /
Wing Blast's / Hollow Focus's Shockwave sets in the 1.0 overlay; PoB's SkillStatMap has no key for it) builds no Heavy
Stun. The bridge flags the row (cannotHeavyStun) and zeroes its HeavyStunBuildupAvg; conditions.buildup_others drops it
too. Pure (the bridge's half is checked by reading the code)."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import conditions


def _rows(flag: bool) -> dict:
    row = {"name": "Hollow Focus", "triggered": True, "speed": 1.0, "HitChance": 100.0, "HeavyStunBuildupAvg": 20.0,
           "PhysicalHitAverage": 100.0}
    if flag:
        row["cannotHeavyStun"] = True
    return {2: row}


def test_a_flagged_side_row_builds_no_heavy_stun():
    groups = [{"index": 2, "gems": [{"name": "Hollow Focus"}]}]
    assert conditions.buildup_others(_rows(False), groups, {"Hollow Focus"}, 1)["HeavyStun"] == pytest.approx(0.2)
    assert "HeavyStun" not in conditions.buildup_others(_rows(True), groups, {"Hollow Focus"}, 1)


def test_the_bridge_flags_and_zeroes_the_row():
    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = lua[lua.index("(GEMR29, MECHR26 row 27)"):][:900]
    assert '"cannot_heavy_stun"' in block and "entry.cannotHeavyStun = true" in block
    assert "entry.HeavyStunBuildupAvg = 0" in block
