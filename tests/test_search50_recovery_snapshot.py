"""SEARCH50 (MECHB78's note, the manager 29 Nov ~19:08): build.recovery_main_hits (MECHC74: the main skill's own share of
each recovery source, set beside recovery_sources by Assumptions.life_mana_income) is kept in the search's state
snapshots (Build.snapshot / restore, Search.state / load) with recovery_sources, so a restored state reads its own and
not the last trial's. Real PoB."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def ctx():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    return Context(make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], require=Choices())))


@pytest.fixture(scope="module")
def search(ctx):
    from builder.pob.engine import PobEngine
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    found = Search(PobEngine(), None, make_payload(ctx.request), skeleton.as_dict(), 0)
    found.setup(quests=False)
    yield found
    if enabled:
        faulthandler.enable()


def test_a_build_snapshot_keeps_the_main_skills_recovery_share(search):
    build = search.build
    build.recovery_main_hits = {"LifeRegenRecovery": 12.5}
    snap = build.snapshot()
    assert snap["recovery_main_hits"] == {"LifeRegenRecovery": 12.5}
    hooks, build.after_load = build.after_load, []  # (the restore's own work only: no model re-run after it)
    try:
        build.recovery_main_hits = {"LifeRegenRecovery": 99.0}
        build.restore(snap)
        assert build.recovery_main_hits == {"LifeRegenRecovery": 12.5}
    finally:
        build.after_load = hooks


def test_an_old_snapshot_without_it_restores_an_empty_share(search):
    build = search.build
    snap = build.snapshot()
    snap.pop("recovery_main_hits")
    hooks, build.after_load = build.after_load, []
    try:
        build.recovery_main_hits = {"LifeRegenRecovery": 99.0}
        build.restore(snap)
        assert build.recovery_main_hits == {}
    finally:
        build.after_load = hooks


def test_the_search_state_carries_it(search):
    search.build.recovery_main_hits = {"ManaRegenRecovery": 3.0}
    assert search.state()["recovery_main_hits"] == {"ManaRegenRecovery": 3.0}
