"""COVP3 on real PoB: the Volcano Limit and Frost Bomb fuse-limit reads run through Assumptions on a real build, and
Trail of Caltrops reads its gem's quality Limit (models.caltrops_allowed) from the bridge's levelStats."""
from __future__ import annotations

from builder.search import assumptions, models
from tests.test_covp1_engine import _search, engine  # noqa: F401 (the module fixture)


def test_volcano_reads_its_limit(engine):  # noqa: F811
    search = _search(engine, "Volcano")
    _, notes = search.assumptions.wanted()
    found = [n for n in notes if n.get("entry") == models.VOLCANO_ENTRY]
    print("VOLCANO", found)
    assert found
    assert "Limit" in found[0]["basis"] or "x" in found[0]["value"]


def test_frost_bomb_main_runs_the_fuse_limit_read(engine):  # noqa: F811
    search = _search(engine, "Frost Bomb")
    _, notes = search.assumptions.wanted()  # no crash; on its 6 s cooldown and 4 s fuse the Limit doesn't bind
    found = [n for n in notes if n.get("entry") == models.FROST_BOMB_LIMIT_ENTRY]
    rate = search.build.call("stats", fields=["Speed"]).get("Speed")
    print("FROST BOMB", rate, found)
    assert not found or "detonat" in found[0]["basis"]


def test_trail_of_caltrops_reads_the_quality_limit(engine):  # noqa: F811
    search = _search(engine, "Trail of Caltrops")
    build = search.build
    rows = build.call("activeSkills", levelStats=[models.CALTROPS])["skills"]
    level = next((r.get("levelStats") or {} for r in rows if r["name"] == models.CALTROPS), {})
    print("CALTROPS", level.get(models.CALTROPS_LIMIT_STAT), [r["name"] for r in rows])
    assert models.caltrops_allowed(level) >= models.CALTROPS_MAX
    dps, _, notes = assumptions.trail_of_caltrops(build, build.call("stats", fields=["FullDPS"]))
    print("TRAIL", dps, notes)
    assert dps >= 0
