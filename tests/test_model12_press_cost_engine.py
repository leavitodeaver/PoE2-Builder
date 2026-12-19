"""MODEL12 (BUILDTEST5 bt28 (b)): real PoB. A Combo-held main carries main_cap's tagged DPS line, and mana_cap charges
its cost at that share (Assumptions.main_press_share)."""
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
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_combo_held_main_is_charged_its_cost_at_its_press_share(engine):
    from builder.search.assumptions import MAIN_PRESS_TAG, main_press_share

    main = "Tempest Bell"
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    # (ROLES14, the manager's decision 19 Dec 13:19) the 1.0 Tempest Bell builds Combo only from OTHER skills' Strikes
    # (game-27491293 act_int.lua: "Build Combo by successfully Striking Enemies with other skills"), so a skeleton with no
    # Strike reads 0 uses (the no-source rule, right) and the press cap this test is about never shows: a quarterstaff
    # Strike feeds it
    search.build.call("addSkillGroup", text="Ice Strike 20/0 1", fullDPS=False)
    search.settle()
    mods = getattr(search.assumptions, "mods", None) or []
    line = next((m for m in mods if m.get("tag") == MAIN_PRESS_TAG), None)
    share = main_press_share(mods, main)
    cost = search.build.call("stats", fields=["ManaPerSecondCost", "ManaRegenRecovery"])
    print("PROBE MODEL12 press", line, share, cost, search.assumptions.cost_scale, flush=True)
    assert line is not None and 0 < share < 1


def test_a_companions_group_row_carries_its_minions_own_attack_rate(engine):
    main = "Raise Zombie"  # (a minion group: its minions attack on their own, as a Companion does)
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    index = (search.build.main_group() or {}).get("index")
    row = next(iter(search.build.call("useRates", indices=[index])["rates"]), {})
    print("PROBE MODEL12 companion row", {k: row.get(k) for k in ("name", "speed", "minionSpeed", "minionHitChance",
                                                               "cullMultiplier")}, flush=True)
    assert (row.get("minionSpeed") or 0) > 0
