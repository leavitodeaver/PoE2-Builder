"""MECHR62 for TRAIN190 on real PoB (boots an engine): AUDIT108's builds. The finish charges a pressed Infusion source it read
between passes (A67-534), and a chosen press rate and a minion count survive a rejected trial and the code (A67-535, A67-539)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import inner, minion_counts, play_guide, play_state
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MANA = "+20000 to maximum Mana\nRegenerate 5000 Mana per second\n300000% increased Spell Damage\n"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()


def start(engine, main: str, side: str | None, mods: str, full: bool = False, **request) -> Search:
    payload = make_payload(BuildRequest(main_skill=main, **request))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), [main])[0][0].as_dict(), 0, full=full)
    search.setup(quests=False)
    if side:
        search.build.call("addSkillGroup", text=f"{side} 20/0 1")
    search.build.call("setConfig", vars={"customMods": mods}, fields=[])
    rest(search)
    return search


def rest(search: Search) -> float:
    for _ in range(10):
        if not search.settle():
            break
    return dps(search)


def dps(search: Search) -> float:
    return search.build.objective.dps(search.build.stats)


CASES = [("Arc", "Snap", "Snap"), ("Firestorm", "Living Bomb", "Living Bomb")]


@pytest.mark.parametrize("main, side, name", CASES)
def test_the_presses_are_charged_and_their_rate_kept(engine, main, side, name):
    search = start(engine, main, side, MANA, ascendancies=["Stormweaver"])
    build, objective = search.build, search.build.objective
    search.choose_remnant_press()
    rest(search)
    search.weigh_uptimes()  # (the settle reuses the part-time ratios read before the rate was chosen: 0.9947 for 1.0 here)
    settled, chosen = rest(search), dict(objective.remnant_press)
    print(main, side, "settled", round(settled, 1), chosen, "busy", round(search.assumptions.press_busy, 4))
    assert 0 < chosen[name] < 1 and search.assumptions.press_busy > 0  # (a rate the search chose, and its time)

    # A67-534: a models pass with no conditions pass before it, as the finish's weighing and guide make them
    for _ in range(3):
        search.assumptions.apply()
        assert dps(search) == pytest.approx(settled, rel=1e-3)
    search.weigh_uptimes()
    got = inner.deliver_at_rest(search)
    print("delivered", round(dps(search), 1), got and {k: got[k] for k in ("from", "to")})
    assert search.assumptions.press_busy > 0 and dps(search) == pytest.approx(settled, rel=2e-3)
    rest(search)

    # A67-535: a rejected trial of the other rate
    snap, play = build.snapshot(), play_state.read(search)
    assert play["remnant_press"] == chosen
    objective.remnant_press = {name: 0.0}
    print("the trial", round(rest(search), 1))
    build.restore(snap)
    assert objective.remnant_press == chosen and dps(search) == pytest.approx(settled, rel=1e-3)
    assert rest(search) == pytest.approx(settled, rel=1e-3)

    # the play its code carries, on the same build with no choice made (a Continue, the reload check, a re-score)
    objective.remnant_press = {}
    print("at every press", round(rest(search), 1))
    assert play_state.put(search, play_state.of_xml(play_state.write(build.call("exportXml")["xml"], play))) == []
    assert rest(search) == pytest.approx(settled, rel=1e-3) and objective.remnant_press == chosen


def test_a_rejected_minion_count_leaves_the_score_and_a_kept_one_is_a_step(engine):
    """A67-539 (the main skill's own score: full=False) and A67-540."""
    search = start(engine, "Skeletal Sniper", None, "+300 to Spirit", class_name="Witch", ascendancies=["Infernalist"])
    build, objective = search.build, search.build.objective
    one, snap = dps(search), build.snapshot()
    row, = [r for r in minion_counts.raisable(search.gems) if "Sniper" in r["name"]]
    minion_counts._set(search.gems, row, 6)
    six = rest(search)
    print("one", round(one, 1), "six", round(six, 1), "count", objective.main_gem_count)
    assert objective.main_gem_count == 6 and six > 1.5 * one
    rows = [r for r in play_guide.guide(search) if r["var"].startswith("minions:")]
    print(rows)
    assert len(rows) == 1 and "set Skeletal Sniper to 6 minions" in rows[0]["play"] and rows[0]["dps_with"] > rows[0]["dps_without"]
    assert dps(search) == pytest.approx(six, rel=1e-3)  # (the guide's own trial is put back)
    build.restore(snap)
    assert objective.main_gem_count == 1 and dps(search) == pytest.approx(one, rel=1e-3)
    assert not [r for r in play_guide.guide(search) if r["var"].startswith("minions:")]
