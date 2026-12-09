"""COV76-V9 (real PoB): Bitter Dead's Rune set DoT at its rune's share of the fight; the probe prints PoB's numbers."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def _settled(engine, main: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=main))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    return search


def test_bitter_dead_rune_dot_goes_with_its_uptime(engine):
    search = _settled(engine, "Bitter Dead")
    note = next(n for n in search.assumptions.active
                if n["label"].startswith("Bitter Dead's rune damage at the share of the fight"))
    build = search.assumptions.build
    stats = build.call("stats", fields=["TotalDPS", "TotalDot", "CombinedDPS", "Speed"])
    sets = [(s.get("label"), s.get("TotalDot"), s.get("CombinedDPS")) for s in build.call(
        "setRates", index=next(g["index"] for g in build.groups()
                              if any(k["name"] == "Bitter Dead" for k in g["skills"])), active=1)["sets"] or []]
    print("PROBE", note, stats, sets)
    assert note["entry"] == "model-cov76-bitter-rune-dot-uptime"
    if note["value"] == "x0.00":  # (no Corpse: the Rune set's DoT is cut to 0)
        assert number_or_zero(stats.get("TotalDot")) < 1e-6  # (POE2T16208 before the fix: 121.75)


def number_or_zero(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0
