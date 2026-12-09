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


def test_set_and_group_limited_lines_reach_a_skills_own_damage_over_time(engine):
    """COV76 (the manager 9 Dec 02:09): PoB's dotCfg carries no skillCond, so the bridge mirrors its BridgeStatSet /
    BridgeGroup flags onto the skill's own ModList conditions; a Rune-set or group-scoped line now moves the Rune DoT."""
    from builder.search import models

    search = _settled(engine, "Bitter Dead")
    build = search.assumptions.build
    base = [m for m in search.assumptions.mods if m.get("tag") != models.BITTER_DOT_ENTRY]
    def dot(mods):  # (read as the uptime test does: the stats call after the assumptions are set)
        build.call("setAssumptions", mods=mods, fields=[])
        return number_or_zero(build.call("stats", fields=["TotalDot"]).get("TotalDot"))

    tags = sorted({str(m.get("tag")) for m in search.assumptions.mods})
    whole = dot(base)
    bare = dot([])
    own = [m for m in base if m.get("skill") == "Bitter Dead" or m.get("statSets") or m.get("group") is not None]
    index = next(g["index"] for g in build.groups() if any(k["name"] == "Bitter Dead" for k in g["skills"]))
    by_sets = [(r.get("label"), r.get("TotalDot")) for r in build.call("setRates", index=index, active=1)["sets"] or []]
    print("DIAG", bare, by_sets, own)
    whole = dot(base)
    group = next(g["index"] for g in build.groups() if any(k["name"] == "Bitter Dead" for k in g["skills"]))
    by_set = models.line("1% less Damage", 50.0, skill="Bitter Dead", sets=["Rune"])
    by_group = {**models.line("1% less Damage", 50.0, skill="Bitter Dead"), "group": group}
    other_set = models.line("1% less Damage", 50.0, skill="Bitter Dead", sets=["Explosion"])
    got = {name: dot(base + [m]) for name, m in (("set", by_set), ("group", by_group), ("other", other_set))}
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])
    print("PROBE", whole, got, len(base), len(search.assumptions.mods), tags)
    assert whole > 0
    assert got["set"] == pytest.approx(whole * 0.5, rel=1e-3)
    assert got["group"] == pytest.approx(whole * 0.5, rel=1e-3)
    assert got["other"] == pytest.approx(whole, rel=1e-3)  # (another set's line stays off the Rune)
