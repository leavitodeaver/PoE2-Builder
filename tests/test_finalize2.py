"""(FINALIZE2; UIBREAK3's F39 via the manager 11 Dec 07:28) A run whose time runs out in the skill screen before any
setup it screened deals damage: the screen keeps going in the time the rest of the run can spare, and a run that still
has no damaging setup says "Not finished" (feasibility not judged), never "Infeasible: no allowed skill deals damage"
(pure: no PoB; the screen's pool is stubbed)."""
from __future__ import annotations

import pytest

REQUEST = {"schema_version": 1, "name": "f39", "level": 90, "main_skill": None, "ascendancies": ["Blood Mage"],
           "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}


class Pool:
    """The screen's pool: each call's tasks are kept; `answer(call, skeletons)` gives a chunk's entries."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
        call = len(self.calls)
        self.calls.append([s for _, args in tasks for s in args["skeletons"]])
        self.chunks = [*getattr(self, "chunks", []), [args["skeletons"] for _, args in tasks]]
        return [self.answer(call, args["skeletons"]) for _, args in tasks]


def entry(skeleton: dict, dps: float) -> dict:
    return {"skeleton": skeleton, "dps": dps, "value": dps, "rank": dps, "score": dps}


def make_run(seconds: float):
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    return run_module.Run(BuildRequest(**REQUEST), seconds=seconds, workers=1)


def test_a_screen_cut_before_any_damage_screens_the_rest(monkeypatch):
    """The share ends with nothing screened (each chunk cut at its first setup): the setups it never reached are screened
    in the time left, and the first damaging one is shortlisted."""
    run = make_run(600.0)
    pool = Pool(lambda call, chunk: [] if call == 0 else [entry(s, 100.0) for s in chunk[:1]])
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 2 and len(pool.calls[1]) == len(pool.calls[0])  # nothing screened: every setup again
    assert skeletons and not problems
    assert run.payload["screen_shortlist"]
    assert not getattr(run, "screen_unfinished", None)


def test_the_extension_skips_setups_already_screened(monkeypatch):
    run = make_run(600.0)
    pool = Pool(lambda call, chunk: [entry(s, 0.0) for s in chunk[:2]] if call == 0 else [])
    run.skeletons(pool)
    first = {tuple(sorted(s.items())) for chunk in [pool.calls[0]] for s in chunk}
    assert len(pool.calls) == 2
    screened = [s for chunk in pool.chunks[0] for s in chunk[:2]]
    again = {tuple(sorted(s.items())) for s in pool.calls[1]}
    assert not again & {tuple(sorted(s.items())) for s in screened}
    assert len(again) == len(first) - len(screened)


def test_a_short_run_out_of_time_says_not_finished():
    """60 s, and no setup ever comes back (SEARCHB46: the screen goes on past its share for a first damaging setup, so
    this is the case where it found none): the run has no build and says Not finished, with how far it got."""
    from builder.search.run import NOT_FINISHED_REASON

    run = make_run(60.0)
    pool = Pool(lambda call, chunk: [])
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 2 and not skeletons
    assert run.screen_unfinished == {"screened": 0, "of": len(pool.calls[0])}
    result = run.result_infeasible(problems)
    assert result["status"] == "unfinished" and result["feasible"] is None
    assert result["reasons"] == [NOT_FINISHED_REASON.format(screened=0, of=len(pool.calls[0]))]
    assert result["reasons"][0].startswith("Not finished:") and "Infeasible" not in result["reasons"][0]
    assert result["stop_context"] == ["no allowed skill deals damage in PoB with the allowed weapons"]
    assert any(r["step"] == "skill screen" and "no main skill was chosen" in r["detail"] for r in result["unfinished"])


def test_a_whole_screen_with_no_damage_is_still_infeasible():
    """Every setup screened, none dealing damage: that IS the request's answer (no extension, no Not finished)."""
    run = make_run(600.0)
    pool = Pool(lambda call, chunk: [entry(s, 0.0) for s in chunk])
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 1 and not skeletons
    result = run.result_infeasible(problems)
    assert result["status"] == "infeasible" and result["feasible"] is False


def test_a_user_stop_stays_stopped():
    run = make_run(600.0)
    run.should_cancel = lambda: True
    pool = Pool(lambda call, chunk: [])
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 1
    assert run.result_infeasible(problems)["status"] == "stopped"


def test_switch_off_is_the_old_screen(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "SCREEN_TIMEOUT", False)
    run = make_run(600.0)
    pool = Pool(lambda call, chunk: [])
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 1 and not skeletons
    result = run.result_infeasible(problems)
    assert result["status"] == "infeasible" and result["feasible"] is False
    assert result["reasons"] == ["no allowed skill deals damage in PoB with the allowed weapons"]


def test_the_result_page_heads_an_unfinished_run():
    from pathlib import Path

    from builder.search import run as run_module

    js = (Path(run_module.__file__).resolve().parents[1] / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'result.status === "unfinished" ? "Not finished:' in js


@pytest.mark.parametrize("seconds", [120.0, 300.0, 600.0])
def test_the_extension_leaves_finalize_and_two_probes(seconds):
    from builder.search.run import MIN_PROBE

    run = make_run(seconds)
    until = run.screen_more_until()
    _, finalize = run.plan(1)
    # (FINALIZE9, AUDIT90 390c / the manager 11:51: the FULL finalize, the reserve kept; only focus gives it up)
    assert until == pytest.approx(seconds - finalize - 2 * MIN_PROBE)


@pytest.mark.parametrize("seconds", [300.0])
def test_the_extension_switch_off_leaves_all_of_finalize(seconds, monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "PROBES_FIRST", False)
    run = make_run(seconds)
    until = run.screen_more_until()
    _, finalize = run.plan(1)
    assert until == pytest.approx(seconds - finalize - 2 * run_module.MIN_PROBE)


# (FINALIZE2; UIBREAK3's F41) the probe round fits the run's time --------------------------------------------------------

def _sk(skill: str, weapon: str):
    from types import SimpleNamespace

    return SimpleNamespace(main_skill=skill, label=f"{skill} {weapon}")


def test_probes_that_fit():
    from builder.search.run import probes_that_fit

    assert probes_that_fit(87.0, 15.0, 1, 6) == 2  # (bt3 at 120 s on 1 worker: 0.5 x 87 / (15 x 1.45))
    assert probes_that_fit(400.0, 15.0, 6, 6) == 6  # (a 600 s run on 6 workers: every skeleton, one wave)
    assert probes_that_fit(-10.0, 15.0, 2, 6) == 2  # (at least one wave)


def test_spread_by_skill_keeps_every_main_skill_first():
    from builder.search.run import spread_by_skill

    order = spread_by_skill([_sk("Arc", "w1"), _sk("Arc", "w2"), _sk("Spark", "w1"), _sk("Arc", "w3"), _sk("Spark", "w2")])
    assert [s.label for s in order] == ["Arc w1", "Spark w1", "Arc w2", "Spark w2", "Arc w3"]


def test_fit_probes_is_on_by_default():
    from builder.search import run as run_module

    assert run_module.PROBE_FIT is True  # (FINALIZE3: the manager's ruling 13:03; POE2_SEARCH_PROBE_FIT=0 turns it off)


def test_fit_probes_cuts_names_and_replans(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "PROBE_FIT", True)
    run = make_run(120.0)
    skeletons = [_sk("Arc", w) for w in ("w1", "w2", "w3", "w4", "w5", "w6")]
    probe, finalize = run.plan(len(skeletons))
    kept, probe2, finalize2 = run.fit_probes(skeletons, probe, finalize)
    assert [s.label for s in kept] == ["Arc w1", "Arc w2"]
    assert any(n.startswith("The search had time to probe 2 of 6 skeletons") and "Arc w6" in n for n in run.notes)
    assert any(r["step"] == "probes" and r["done"] == 2 and r["of"] == 6 for r in run.unfinished)
    assert f"Probe round: 2 of 6 skeletons probed for {probe2:.0f} s each." in run.notes
    assert finalize2 == pytest.approx(finalize)


def test_fit_probes_unchanged_when_it_fits_off_or_on_the_cpu_clock(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "PROBE_FIT", True)
    skeletons = [_sk("Arc", w) for w in ("w1", "w2", "w3", "w4", "w5", "w6")]
    run = make_run(3600.0)
    probe, finalize = run.plan(6)
    assert run.fit_probes(skeletons, probe, finalize)[0] == skeletons
    run = make_run(120.0)
    run.cpu_clock = True
    assert run.fit_probes(skeletons, *run.plan(6))[0] == skeletons
    monkeypatch.setattr(run_module, "PROBE_FIT", False)
    run = make_run(120.0)
    assert run.fit_probes(skeletons, *run.plan(6))[0] == skeletons


def test_a_screen_extension_fits_the_probe_round_even_with_probe_fit_off(monkeypatch):
    """POE2T20715: the extension keeps back two MIN_PROBE only; the probe round after it is fitted to that."""
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "PROBE_FIT", False)
    run = make_run(600.0)
    pool = Pool(lambda call, chunk: [] if call == 0 else [entry(s, 100.0) for s in chunk[:1]])
    run.skeletons(pool)
    assert run.screen_extended is True
    skeletons = [_sk("Arc", w) for w in ("w1", "w2", "w3", "w4", "w5", "w6")]
    run.started -= 500.0  # (the extension used the run's time)
    probe, finalize = run.plan(6)
    kept, _, _ = run.fit_probes(skeletons, probe, finalize)
    assert len(kept) < len(skeletons)
    plain = make_run(600.0)
    plain.started -= 500.0
    assert plain.fit_probes(skeletons, *plain.plan(6))[0] == skeletons  # (no extension: unchanged)


def test_a_screen_extension_with_time_left_keeps_every_skeleton_that_fits():
    """AUDIT79 A67-151: 600 s, 6 workers, 12 skeletons, an extension that ended early (150 s used): all 12 fit at
    MIN_PROBE, so none is dropped (the planned probe, ~23 s, had kept 6)."""
    from types import SimpleNamespace

    from builder.search.run import Run

    run = make_run(600.0)
    run.workers = 6
    run.screen_extended = True
    run.started -= 150.0
    skeletons = [SimpleNamespace(main_skill=f"S{i % 4}", label=f"S{i % 4} w{i}") for i in range(12)]
    probe, finalize = run.plan(12)
    kept, _, _ = Run.fit_probes(run, skeletons, probe, finalize)
    assert kept == skeletons


def test_a_seeded_run_past_a_cut_screen_fails_as_itself():
    """(FINALIZE3; AUDIT79 A67-146) The screen ran out with nothing damaging, but the PoB code's seed gave the run a
    skeleton: a later failure is headlined as itself ("Infeasible: ... every search task failed"), not as the screen's
    "Not finished"; the screen's row says the main skill came from the code."""
    run = make_run(60.0)
    pool = Pool(lambda call, chunk: [])
    skeletons, problems = run.skeletons(pool)
    assert not skeletons and run.screen_unfinished
    seed = [object()]  # (with_seed's answer: any non-empty skeleton list)
    run.seeded_past_screen(seed)
    assert not run.screen_unfinished
    result = run.result_infeasible(problems + ["every search task failed"])
    assert result["status"] == "infeasible" and "every search task failed" in result["reasons"]
    rows = [r for r in run.unfinished if r["step"] == "skill screen"]
    assert len(rows) == 1 and "PoB code" in rows[0]["detail"] and "no main skill was chosen" not in rows[0]["detail"]


def test_a_seed_that_gives_nothing_keeps_not_finished():
    """The seed failed to load (with_seed returns the empty list): the early exit still says Not finished."""
    run = make_run(60.0)
    pool = Pool(lambda call, chunk: [])
    skeletons, problems = run.skeletons(pool)
    run.seeded_past_screen([])
    assert run.result_infeasible(problems)["status"] == "unfinished"
