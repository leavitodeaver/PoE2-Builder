"""SEARCHD1 on real PoB, the ONE whole-run smoke (SEARCHD11 split it from test_searchd1_engine.py so it is its own
piece: the manager 5 Dec 20:22, approving SEARCH64's finding: each whole run took 75-105 min on a loaded PC): a whole
optimize-one-part run (the pool, the part's search, both finalizes) delivers before / after, holds the rest, and never
ranks below its seed. The Continue run's floor wiring is pure: test_searchd11_floor_wiring.py."""

from __future__ import annotations

import pytest

from builder import ROOT
from builder.request.schema import BuildRequest

CODE = ROOT / "benchmarks" / "reference" / "2b75c.txt"
# (TRAIN194) the same checks on a simple build: minutes, where the player's build above takes about 4 hours. The tool
# made it (a two-minute search for Rapid Assault, the empty slots filled with plain rares): gear in nine slots, two
# flasks, six skill groups, a tree of ten points. Not covered by it: a full tree, jewels, a player's uniques, and hours of slow steps
# without a silent worker or the memory running out. The one above stays the test for those.
SIMPLE = ROOT / "tests" / "data" / "wholerun_simple_seed.txt"


def request(code=CODE, **extra) -> BuildRequest:
    return BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, seed_code=code.read_text().strip(),
                        budget={"gear_tier": "endgame"}, objective="boss", **extra)


@pytest.fixture
def steady(monkeypatch):
    """(SEARCHD5; the manager 28 Nov 16:06: the two whole-run tests failed three times on a busy PC, "worker silent
    181s" and "the fill's 90 s ran out", and passed beside TRAIN 157 under the same load) The test's own budget on the
    work clock (gate4 --work's: each worker's seconds are work done, not wall time; Run's cpu_clock with
    POE2_SEARCH_WORK_CLOCK=1, read by the workers when they start) and a looser silence limit for its pool (600 s
    against the pool's 180), so PC load changes how long the test takes, not what it checks. The real search's limits
    stay as they are."""
    import functools

    from builder.pob import pool
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_SEARCH_WORK_CLOCK", "1")
    # (SEARCHD14; TRAIN174's ask 10 Dec 02:25: the test took 42-49 min) both finalizes skip reapply_drift's fresh rescore
    # (inner.TEST_SKIP_FRESH_SWITCH, tests only: ~600 s of each finalize's ~2,075 s on a capped probe, POE2T17181); this
    # test checks the focus run's wiring, not the drift check, which keeps its own tests
    monkeypatch.setenv("POE2_SEARCH_TEST_SKIP_FRESH", "1")
    monkeypatch.setattr(run_module, "EnginePool", functools.partial(pool.EnginePool, silence_limit=600.0))
    return {"cpu_clock": True}


@pytest.mark.own_pob_engine
def test_a_one_part_run_delivers_before_and_after_and_holds_the_rest(steady):
    one_part_run(CODE, steady)


@pytest.mark.own_pob_engine
def test_a_one_part_run_on_a_simple_build(steady):
    one_part_run(SIMPLE, steady)


def one_part_run(code, steady) -> None:
    from builder.search.run import Run

    run = Run(request(code, focus={"kind": "slot", "slot": "Gloves"}, origin={"kind": "focus"}), workers=2, seconds=45,
              **steady)
    result = run.execute()
    assert result.get("code"), result.get("reasons")
    focus = result["focus"]
    floor = result["floor"]
    print("one part, Gloves:", {k: focus.get(k) for k in ("dps_before", "dps_after", "passes", "undone", "overtime")},
          "floor:", floor, "why:", [n for n in result["notes"] if n.startswith("The build you gave was")])
    assert focus["held_changed"] == [], focus
    # What the code guarantees is RANK, not DPS (SEARCHD2; TRAIN 143's POE2T5753: 481,942 delivered against the seed's
    # 501,578): the part's moves are kept on the score, which counts the request's floors, and the floor delivers the
    # search's build when it ranks at least as high (objective.rank_key: fewer requirements short first, then the goal).
    # When the DPS falls the result says why in plain words.
    assert floor is not None and floor["delivered_key"] <= floor["seed_key"], floor
    if focus["dps_after"] < focus["dps_before"] - 1e-6:
        assert any(n.startswith("The build you gave was") for n in result["notes"]), result["notes"]
    assert "before" in focus and "after" in focus
