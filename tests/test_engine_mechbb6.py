"""MECHBB6 (real PoB): AUDIT65 A65-212, a Rolling Slam main's two slams reach the hit readers (build.main_hits_per_use
2); A65-206(a) / A65-228, a request that bans the lodged-hammer entry gets no lodged cycle."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import models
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


def _settled(engine, main: str, skills=(), forbid=()) -> Search:
    payload = make_payload(BuildRequest(main_skill=main, level=90, require=Choices(skills=list(skills)),
                                        forbid_ledger_entries=list(forbid)))
    skeleton = enumerate_skeletons(Context(payload), [main, *skills])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    return search


def test_a_rolling_slam_main_reads_two_hits_a_use(engine):
    search = _settled(engine, "Rolling Slam")
    note = next((n for n in search.assumptions.active if "one use performs" in str(n.get("label"))), None)
    print("PROBE rolling slam", note, getattr(search.build, "main_hits_per_use", None))
    assert note is not None
    assert search.build.main_hits_per_use == pytest.approx(2.0)


def test_a_banned_lodged_cycle_leaves_pobs_rate(engine):
    search = _settled(engine, "Forge Hammer", ["Infernal Cry"], [models.FORGE_LODGED_ENTRY])
    tags = [m.get("tag") for m in search.assumptions.mods or [] if isinstance(m, dict)]
    notes = [n for n in search.assumptions.active if n.get("entry") == models.FORGE_LODGED_ENTRY]
    print("PROBE banned lodged", [n.get("label") for n in notes], getattr(search.build, "forge_shatters", None))
    assert models.FORGE_LODGED_ENTRY not in tags
    assert notes and "banned" in notes[0]["label"]
    assert not any("waits lodged" in str(n.get("basis")) for n in search.assumptions.active)


def test_a_stampede_main_reads_its_hits_a_use(engine):
    search = _settled(engine, "Stampede")
    notes = [n for n in search.assumptions.active if str(n.get("label")).startswith("Stampede:")]
    print("PROBE stampede", [(n.get("label"), n.get("value")) for n in notes],
          getattr(search.build, "main_hits_per_use", None))
    mods = [m for m in search.assumptions.mods if m.get("skill") == "Stampede" and m.get("name") == "DPS"
            and models.HIT_CUT_PER_USE in m]
    if mods:  # (the run-up play: its hits a use reach the readers)
        assert search.build.main_hits_per_use == pytest.approx(mods[0][models.HIT_CUT_PER_USE])
    else:  # (POE2T14446: the base build plays the Slam alone, one hit a use, PoB's)
        assert any("the Slam alone" in str(n.get("label")) for n in notes)
        assert search.build.main_hits_per_use is None


def test_a_bonestorm_main_reads_its_spikes_a_release(engine):
    search = _settled(engine, "Bonestorm")
    print("PROBE bonestorm", [(n.get("label"), n.get("value")) for n in search.assumptions.active
                              if str(n.get("label")).startswith("Bonestorm")],
          getattr(search.build, "main_hits_per_use", None))
    spikes = [n for n in search.assumptions.active if "spikes a channel" in str(n.get("label"))]
    if spikes:  # (the full channel: what reaches a boss of his width of its 20 spikes and their 20 blasts, U514)
        from builder.search import bosses

        radius = bosses.hit_radius(search.build.stats)[0]
        note = next(n for n in search.assumptions.active if "what reaches the boss" in str(n.get("label")))
        print("PROBE bonestorm lands", radius, note["value"], note["basis"])
        spike, blast = 2 * radius / 4, 2 * (radius + 0.5) / 4  # (the base blast; more with the build's area)
        assert search.build.main_hits_per_use == pytest.approx(20 * spike) or 20 * (spike + blast) - 1e-6 <= search.build.main_hits_per_use < 40


def test_supporting_fire_command_presses_are_counted(engine):
    search = _settled(engine, "Supporting Fire")
    presses = getattr(search.build, models.ITEM_PRESSES, None) or {}
    notes = [n for n in search.assumptions.active if "Command" in str(n.get("label"))]
    print("PROBE supporting fire", presses.get("Command: Supporting Fire"),
          [(n.get("label"), n.get("value"), str(n.get("basis"))[:200]) for n in notes])
    assert presses.get("Command: Supporting Fire") and presses["Command: Supporting Fire"][0] > 0
