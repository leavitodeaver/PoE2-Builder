"""JEWEL7: the finishing full jewel round (Jewels.final_round, behind POE2_SEARCH_FINAL_JEWEL_ROUND, OFF until gated).

JEWEL7's probes: one more full jewel round on a FINISHED gate build lifted its DPS x1.19 (2b75d on its own head) and x1.51 (2b75b):
the search's final tasks finished 1 of 2 planned passes and finalize ran no jewel round. The round's time is one of finalize's
regrow shares (run.py plan), so the run's total time doesn't grow; a hard stop holds it to its share."""

from __future__ import annotations

import faulthandler

import pytest

from builder import clock
from builder.search import jewels as module
from builder.search.state import OutOfTime


class FakeBuild:
    def __init__(self, score: float = 10.0) -> None:
        self.score, self.evals, self.stop_at = score, 0, None
        self.restored: list[dict] = []

    def snapshot(self) -> dict:
        return {"score": self.score}

    def restore(self, snap: dict) -> None:
        self.restored.append(snap)
        self.score = snap["score"]


def fake_jewels(build: FakeBuild, round_fn) -> module.Jewels:
    jewels = module.Jewels.__new__(module.Jewels)
    jewels.build = build
    jewels.checkpoint = None
    jewels.jewel_round = round_fn
    return jewels


@pytest.fixture
def switch_on(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_SEARCH_FINAL_JEWEL_ROUND", "1")
    monkeypatch.setattr(run_module, "FINAL_REGROW", False)
    monkeypatch.setattr(run_module, "joint_regrow_on", lambda: False)
    return run_module


def test_off_by_default_the_round_never_runs_and_finalize_keeps_its_regrow_time(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_FINAL_JEWEL_ROUND", raising=False)
    assert module.final_round_on() is False
    calls = []
    jewels = fake_jewels(FakeBuild(), lambda deadline, full=True: calls.append(deadline))
    trace: list = []
    assert jewels.final_round(150.0, trace) == 150.0
    assert calls == [] and trace == []


def test_the_round_spends_its_share_of_the_regrow_time_and_hands_back_the_rest(switch_on, monkeypatch):
    build = FakeBuild(10.0)
    seen = {}

    def round_fn(deadline, full=True):
        seen["left"], seen["full"], seen["stop_at"] = deadline - clock.now(), full, build.stop_at
        build.score, build.evals = 10.5, 321
        return True

    jewels = fake_jewels(build, round_fn)
    trace: list = []
    left = jewels.final_round(150.0, trace)  # (the only step on: all of it is its share)
    assert 149.0 < left <= 150.0  # (JEWEL9: it finished at once, so its unused seconds go back to the regrow steps)
    assert seen["full"] is True and 149.0 < seen["left"] <= 150.0
    assert seen["stop_at"] is not None  # (a hard stop at its own deadline while it runs)
    assert build.stop_at is None  # (finalize's own stop afterwards, as it was)
    assert build.score == 10.5 and build.restored == []
    assert jewels.final_round_record["evals"] == 321 and trace[-1][1] == 10.5
    assert "final jewel round" in trace[-1][0]
    # with the final regrow on too, it takes one share of two and leaves the other for the regrow
    monkeypatch.setattr(switch_on, "FINAL_REGROW", True)
    build.score = 10.0
    assert 299.0 < jewels.final_round(300.0) <= 300.0  # (its own share unused, handed back too)


def test_a_round_cut_by_its_stop_goes_back_to_its_last_kept_socket(switch_on):
    build = FakeBuild(10.0)

    def round_fn(deadline, full=True):
        build.score = 10.4  # (a socket kept: the round commits it)
        jewels.checkpoint()
        build.score = 3.0  # (mid-trial when the stop fires)
        raise OutOfTime()

    jewels = fake_jewels(build, round_fn)
    hooked = []
    jewels.checkpoint = lambda: hooked.append(True)  # (the search's own checkpoint hook still hears each kept socket)
    jewels.final_round(60.0)
    assert build.score == 10.4 and jewels.final_round_record["stopped"] is True
    assert hooked == [True] and jewels.checkpoint is not None and jewels.checkpoint() is None and len(hooked) == 2


def test_the_round_is_never_kept_below_where_it_started(switch_on):
    build = FakeBuild(10.0)

    def round_fn(deadline, full=True):
        build.score = 9.0
        return False

    jewels = fake_jewels(build, round_fn)
    jewels.final_round(60.0)
    assert build.score == 10.0


def test_no_regrow_time_means_no_round(switch_on):
    calls = []
    jewels = fake_jewels(FakeBuild(), lambda deadline, full=True: calls.append(deadline))
    assert jewels.final_round(0.0) == 0.0 and calls == []


def test_the_plan_takes_the_rounds_time_from_the_search_as_a_regrow_step(switch_on, monkeypatch):
    """run.py's plan counts the round as one more of finalize's regrow steps: on a 600 s run 150 s (FINAL_REGROW_SHARE),
    taken from the search, so the run's total time is the same; none on a short run."""
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "0")  # (FINALIZE5: and FINALIZE1's spend reserve, as a057a7ccf)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "0")  # (SEARCH69: the old plan, without the tail)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "0")  # (SEARCH71: nor SEARCHT1's finalize tree pass)
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "0")  # (FINALIZE1: nor its point-spend reserve; test_finalize1 pins it)
    def plan(seconds):
        r = switch_on.Run.__new__(switch_on.Run)
        r.seconds, r.workers = seconds, 5
        r.remaining = lambda: seconds
        return r.plan(1)[1], r.regrow_seconds

    assert plan(600) == (60.0 + 150.0, 150.0)
    assert plan(45) == (15.0, 0.0)
    monkeypatch.setenv("POE2_SEARCH_FINAL_JEWEL_ROUND", "0")
    assert plan(600) == (60.0, 0.0)


@pytest.fixture(scope="module")
def search():
    from builder.data import GameData
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest, Choices
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], require=Choices()))
    found = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Spark"])[0][0].as_dict(), 0)
    found.setup(quests=False)
    found.gear.lam = 0.0
    jewels = found.jewels
    if not jewels.sockets():  # (the bare skeleton holds no socket: one near the tree for the round to fill, as test_jewel1)
        near = engine.call("frontier", maxDistance=12, sockets="only")["nodes"]
        if near:
            found.build.allocate(add=[min(near, key=lambda n: n["distance"])["id"]])
        jewels.sync()
    if not jewels.sockets():
        pytest.skip("no allocated jewel socket on this skeleton")
    yield found
    if enabled:
        faulthandler.enable()


def test_on_real_pob_the_round_fits_its_share_and_never_lowers_the_build(search, monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_FINAL_JEWEL_ROUND", "1")
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "FINAL_REGROW", False)
    monkeypatch.setattr(run_module, "joint_regrow_on", lambda: False)
    build = search.build
    before, started = build.score, clock.now()
    trace: list = []
    left = search.jewels.final_round(20.0, trace)
    took = clock.now() - started
    record = search.jewels.final_round_record
    print("PROBE final round", record, trace)
    assert abs(left - (20.0 - min(20.0, record["seconds"]))) < 0.5  # (JEWEL9: what it didn't use goes back)
    assert build.score >= before - 1e-9
    assert took < 20.0 + 15.0  # (its stop holds it to its share; a snapshot / restore past the stop is the slack)
    assert record["evals"] > 0


def test_a_round_that_uses_its_whole_share_hands_back_nothing_more(switch_on, monkeypatch):
    """(JEWEL9) What the regrow steps get back is the share less the seconds the round used: all of it used, nothing back;
    a share of two with the final regrow on, the other share back."""
    now = [1000.0]
    monkeypatch.setattr(module.clock, "now", lambda: now[0])
    build = FakeBuild(10.0)

    def round_fn(deadline, full=True):
        now[0] = deadline  # (it ran to its deadline)
        return False

    jewels = fake_jewels(build, round_fn)
    assert jewels.final_round(150.0) == 0.0
    monkeypatch.setattr(switch_on, "FINAL_REGROW", True)
    assert jewels.final_round(300.0) == 150.0

    def half(deadline, full=True):
        now[0] += 40.0  # (done after 40 of its 150 s)
        return True

    assert fake_jewels(FakeBuild(10.0), half).final_round(300.0) == 260.0
