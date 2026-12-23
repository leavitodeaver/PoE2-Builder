"""(FINALIZE6; the manager 12 Dec 00:51) finalize's reserve is sized from each required step's LIGHT form (recorded apart
from the full form's readings), never takes more than half the asked time, and a run asked for less than the shortest
workable time says so under "Not finished". Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import inner, tail_costs, unfinished


@pytest.fixture(autouse=True)
def _one_finish_pass(monkeypatch):
    """(FINALIZE9) these pin FINALIZE6's one-pass reserve and one-pass cut: the confirm pass off (test_finalize9 tests it)"""
    monkeypatch.setenv("POE2_SEARCH_FINISH_CONFIRM", "0")
    monkeypatch.setattr(inner, "FINISH_CONFIRM", False)


def test_a_step_that_started_past_the_hard_end_is_read_as_its_light_form():
    # (rows: [label, score, work, wall, evals]; the hard end at work 50 s; PERF192: the costs are the work column's too)
    trace = [["loaded", 0, 0.2, 0.2, 0], ["gem levels (raised; 30.0 s)", 0, 40.0, 40.0, 1],
             ["open sockets", 0, 60.0, 61.0, 1], ["press rates", 0, 63.0, 64.0, 1], ["uptimes", 0, 70.0, 71.0, 1],
             ["fillers", 0, 80.0, 81.0, 1], ["finish passes 2", 0, 90.0, 91.0, 1]]
    out = inner.tail_costs(trace, 1, hard_at=50.0)
    assert out["gem levels"] == 39.8 and "gem levels" + tail_costs.LIGHT not in out  # (started in time: its full form)
    assert out["open sockets"] == 20.0 and "open sockets" + tail_costs.LIGHT not in out  # (started at 40 < 50)
    for step, took in (("press rates", 3.0), ("fillers", 10.0)):  # (started past 50: light, and as run)
        assert out[step] == out[step + tail_costs.LIGHT] == took
    assert "uptimes" + tail_costs.LIGHT not in out and "finish pass" + tail_costs.LIGHT not in out  # (one form)
    assert inner.tail_costs(trace, 1) == {k: v for k, v in out.items() if not k.endswith(tail_costs.LIGHT)}


def test_the_reserve_reads_light_forms_and_a_full_reading_only_as_an_upper_bound(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"gem levels": 70.0, "open sockets": 3.0, "fillers": 40.0, "fillers (light)": 4.0,
                          "finish pass": 50.0, "uptimes": 12.0})
    c = tail_costs.costs(1)
    assert c["gem levels"] == tail_costs.DEFAULTS["gem levels"]  # (a full reading above the default: the default)
    assert c["open sockets"] == 3.0  # (a full reading below the default bounds its light form)
    assert c["fillers"] == 4.0  # (a light reading: the light form's own cost)
    assert c["finish pass"] == 50.0 and c["uptimes"] == 12.0  # (one form: as run)
    assert c["press rates"] == tail_costs.DEFAULTS["press rates"]  # (nothing recorded)
    assert tail_costs.as_run_costs(1)["gem levels"] == 70.0 and tail_costs.as_run_costs(1)["fillers"] == 40.0
    assert tail_costs.required_tail_seconds(1) == sum(c[s] for s in tail_costs.STEPS)


def test_the_reserve_never_takes_more_than_half_the_asked_time(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    full = tail_costs.required_tail_seconds(1)
    assert full > 60.0
    assert tail_costs.required_tail_seconds(1, run_seconds=120.0) == 60.0
    assert tail_costs.required_tail_seconds(1, run_seconds=10 * full) == full
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")
    assert tail_costs.required_tail_seconds(1, run_seconds=120.0) == 0.0


def _run(seconds, workers=1, cpu_clock=False):
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    request = {"schema_version": 1, "name": "f6", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    return run_module.Run(BuildRequest(**request), seconds=seconds, workers=workers, cpu_clock=cpu_clock)


def test_a_short_run_caps_its_reserve_and_says_so_under_not_finished(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    shortest = tail_costs.shortest_seconds(1)
    short = _run(120.0)
    short.plan(1)
    assert short.required_tail_seconds == 60.0 < tail_costs.required_tail_seconds(1)
    rows = [r for r in unfinished.rows(short) if r["step"] == "run time"]
    assert len(rows) == 1 and rows[0]["detail"].startswith(f"asked 120 s; the shortest workable time on 1 worker(s) is "
                                                           f"{-(-shortest // 1):.0f} s")
    short.plan(1)  # (a second plan, the probe fit's: still one row)
    assert len([r for r in unfinished.rows(short) if r["step"] == "run time"]) == 1
    long = _run(shortest + 1.0)
    long.plan(1)
    assert long.required_tail_seconds == tail_costs.required_tail_seconds(1)
    assert not [r for r in unfinished.rows(long) if r["step"] == "run time"]
    assert tail_costs.short_note(shortest + 1.0, 1) is None and tail_costs.short_note(shortest - 1.0, 1)


def test_the_hint_stays_the_whole_light_tail_not_the_capped_reserve(tmp_path, monkeypatch):
    from builder.search import run as run_module
    from builder.search.inner import SPEND_POINTS_MIN

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"fillers (light)": 2.0})
    monkeypatch.setattr(run_module, "PROBES_FIRST", False)  # (FINALIZE8: the formula before the skeleton tries first)
    c = tail_costs.costs(1)
    tail = tail_costs.required_tail_seconds(1)
    assert tail_costs.shortest_seconds(1) == max(c["warm"] + run_module.MIN_PROBE * run_module.PROBE_OVERRUN
                                                 + run_module.FINALIZE_WRAP + 5.0 + SPEND_POINTS_MIN + tail,
                                                 tail / tail_costs.RESERVE_SHARE)  # (the reserve uncapped there)
    assert tail_costs.required_tail_seconds(1, run_seconds=tail_costs.shortest_seconds(1)) == tail
    assert tail_costs.shortest_seconds(1, measured=False) > tail_costs.shortest_seconds(1)  # (the gates: defaults)


def test_a_full_form_leaves_the_later_steps_light_forms_before_the_hard_end(monkeypatch):
    # (POE2T20730: the open-socket fill and the fillers ran to the hard end; the finish pass then ran past it)
    now = [1000.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    light = {"gem levels": 5.0, "open sockets": 20.0, "press rates": 1.0, "granted presses": 6.0, "uptimes": 6.0,
             "fillers": 30.0, "finish pass": 40.0}
    assert inner.owed(light, "fillers") == 40.0 and inner.owed(light, "finish pass") == 0.0
    assert inner.owed(light, "open sockets") == 1.0 + 6.0 + 6.0 + 30.0 + 40.0 + inner.gear_module.FILLERS_MIN_SECONDS  # (FINALIZE6 (2): the trials' minimum)
    hard = inner.FinalizeClock(200.0)  # (the hard end at 1200)
    owe = inner.owed(light, "open sockets")
    assert inner.light_end(hard, 1500.0, 20.0, owe) == 1200.0 - owe  # (the full form ends before the rest's light forms)
    assert inner.light_end(hard, 1050.0, 20.0, owe) == 1050.0  # (its own window, when that's earlier)
    now[0] = 1150.0  # (no room left: its light form, never less)
    assert inner.light_end(hard, 1500.0, 20.0, owe) == 1170.0
    assert inner.press_end(hard, 50.0) == 1150.0 and inner.press_end(hard) == 1200.0  # (never before now)
    assert hard.past(60.0) and not hard.past() and not hard.past(40.0)
    monkeypatch.setattr(inner, "TAIL_LOOKAHEAD", False)
    assert inner.owed(light, "open sockets") == 0.0
    monkeypatch.setattr(inner, "TAIL_LOOKAHEAD", True)
    assert inner.owed({}, "fillers") == 0.0  # (no costs given: a quick retry, the gates)


def test_the_finish_pass_that_would_end_past_the_hard_end_is_the_capped_last_one(monkeypatch):
    from types import SimpleNamespace

    now = [1000.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    hard = inner.FinalizeClock(30.0)  # (the hard end at 1030; a pass costs 40 s)
    dps = iter([100.0, 140.0, 100.0, 140.0, 100.0])

    class Objective:
        def dps(self, stats):
            return stats["dps"]

    build = SimpleNamespace(score=0.0, stats={"dps": 100.0}, objective=Objective(), snapshot=lambda: None,
                            restore=lambda s: None)
    search = SimpleNamespace(build=build)

    def one_pass():
        now[0] += 40.0
        build.stats = {"dps": next(dps)}
        build.score = build.stats["dps"] / 1000

    inner.finish_to_rest(search, one_pass, done=1, hard=hard, ahead=40.0)
    assert search.finish_passes == 2 and search.finish_cut  # (one pass here, the capped last one: 40 s, not 80)
    for switch, passes in ((False, 3), (True, 2)):  # (PERF186 row 3, HARD_TAIL: no capped pass past the end)
        monkeypatch.setattr(inner, "HARD_TAIL", switch)
        now[0] = 1000.0
        dps = iter([140.0, 100.0, 140.0, 100.0, 140.0])
        build.stats, build.score = {"dps": 100.0}, 0.1
        inner.finish_to_rest(search, one_pass, done=1, hard=inner.FinalizeClock(30.0))  # (no look-ahead: FINALIZE5's two)
        assert search.finish_passes == passes


def test_finalize_keeps_the_rests_light_forms_at_each_full_form():
    import inspect

    from builder.search import run as run_module

    src = inspect.getsource(inner.finalize_task)
    for step in ("gem levels", "open sockets", "press rates", "granted presses", "fillers"):
        assert f'owed(light, "{step}")' in src
    assert 'ahead=(one_pass + owed(light, "finish pass")' in src  # (FINALIZE9: one pass's light form)
    assert '"light": {**{k: c[k] for k in tail_costs.STEPS}, "audit index": c["audit index"],' in inspect.getsource(
        run_module.finalize_costs_args)  # (FINALIZE7: "why items" follows it)


def test_the_fillers_fallback_fill_and_the_export_are_read_and_reserved(tmp_path, monkeypatch):
    # (the manager 12 Dec 01:19; POE2T20731's rows)
    monkeypatch.setattr(tail_costs, "P90", False)  # (FINALIZE11: the slowest-reading rule, POE2_SEARCH_RESERVE_P90=0)
    trace = [["loaded", 0, 0.3, 0.3, 0],
             ["fillers (trials' window ended: Boots got the bare fill) [late fill 27.3 s, trials 9.5 s, bare fill 16.7 s]",
              0, 53.8, 53.8, 1],
             ["finish passes 2", 0, 98.1, 98.1, 1], ["sync / meta notes", 0, 98.1, 98.1, 0],
             ["play guide + export", 0, 104.2, 104.2, 0], ["reload check", 0, 104.6, 104.6, 0],
             ["recovery / checks' stats", 0, 104.6, 104.6, 0], ["reapply check", 0, 104.9, 104.9, 0]]
    out = inner.tail_costs(trace, 1)
    assert out["bare fill"] == 16.7 and abs(out["export"] - 6.5) < 1e-9
    assert "export" in tail_costs.STEPS and "export" in tail_costs.ONE_FORM and inner.TAIL_ORDER[-2:] == ("export", "re-settle")  # (FINALIZE7: the re-settle after it)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    for finish, bare in ((33.5, 12.0), (44.3, 16.7), (27.9, 9.0)):
        tail_costs.record(1, {"finish pass": finish, "fillers": 80.0, "bare fill": bare, "export": 6.5})
    c = tail_costs.costs(1)
    assert c["finish pass"] == 44.3  # (the slowest recent pass, not the median 33.5)
    assert c["fillers"] == 16.7  # (no light reading: the slowest fallback fill, their light form)
    assert c["export"] == 6.5 and tail_costs.required_tail_seconds(1) == sum(c[s] for s in tail_costs.STEPS)
    tail_costs.record(1, {"fillers (light)": 14.0})
    assert tail_costs.costs(1)["fillers"] == 14.0  # (a light reading wins)


def test_the_look_ahead_keeps_the_export_and_the_fillers_own_fallback(monkeypatch):
    import inspect

    light = {"fillers": 17.0, "finish pass": 44.0, "export": 7.0}
    assert inner.owed(light, "finish pass") == 7.0 and inner.owed(light, "fillers") == 51.0
    src = inspect.getsource(inner.finalize_task)
    assert 'owed(light, "fillers") + (float(light.get("fillers", 0.0) or 0.0) if TAIL_LOOKAHEAD' in src
    assert 'ahead=(one_pass + owed(light, "finish pass")' in src  # (FINALIZE9: one pass's light form)


def test_the_coverage_audits_index_build_is_timed_and_cut_when_it_wont_end_in_time(tmp_path, monkeypatch):
    # (POE2T20732: 41.3 s from 17 s before the hard end)
    monkeypatch.setattr(tail_costs, "P90", False)  # (FINALIZE11: the slowest-reading rule, POE2_SEARCH_RESERVE_P90=0)
    import inspect

    trace = [["loaded", 0, 0.5, 0.5, 0], ["recovery / checks' stats", 0, 200.8, 200.8, 0],
             ["blind spots (index built)", 0, 242.1, 242.1, 0]]
    assert abs(inner.tail_costs(trace, 0)["audit index"] - 41.3) < 1e-9
    assert "audit index" not in inner.tail_costs([trace[0], trace[1], ["blind spots", 0, 201.0, 201.0, 0]], 0)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    assert tail_costs.costs(1)["audit index"] == tail_costs.DEFAULTS["audit index"]
    for took in (107.8, 41.3):
        tail_costs.record(1, {"audit index": took})
    assert tail_costs.costs(1)["audit index"] == 107.8  # (the slowest recent)
    assert "audit index" not in tail_costs.STEPS  # (a disclosure, cut when it won't fit: not reserved)
    src = inspect.getsource(inner.finalize_task)
    assert "if hard.past(audit_ahead) and not index_ready:" in src
    assert 'audit_ahead = float(light.get("audit index", 0.0) or 0.0) if TAIL_LOOKAHEAD else 0.0' in src


class _Build:
    """A build whose state is its score: snapshot / restore as Build's (restore reads `restored_reads` when set)."""

    def __init__(self, score):
        self.score, self.restores, self.restored_reads, self.unfinished = score, 0, None, []

    def snapshot(self):
        return {"score": self.score}

    def restore(self, snap):
        self.restores += 1
        self.score = snap["score"] if self.restored_reads is None else self.restored_reads


def _guide_case(monkeypatch, moves):
    from types import SimpleNamespace

    build = _Build(-20.448)
    calls = []

    def rows(search, fresh_base=None):
        calls.append(fresh_base)
        if moves:
            build.score = moves.pop(0)
        return [{"var": f"row{len(calls)}"}], ["sockets"]

    monkeypatch.setattr(inner, "_guide_rows", rows)
    trace = []
    play, sockets = inner.guide_on_delivered(SimpleNamespace(build=build), trace)
    return build, calls, trace, play


def test_the_play_guide_never_leaves_the_delivered_build_changed(monkeypatch):
    # (POE2T20733: the finish at rest at -20.448, the guide's re-score left -58.595 and a 0-DPS named main)
    build, calls, trace, play = _guide_case(monkeypatch, [-58.595, -20.448])
    assert build.score == -20.448 and build.restores == 1  # (the checked state put back)
    assert calls == [None, False] and play == [{"var": "row2"}]  # (the guide again, on the delivered basis)
    assert trace and "put back" in trace[0][0] and not unfinished.rows(build)
    build, calls, trace, _ = _guide_case(monkeypatch, [-58.595, -40.0])  # (the second guide moved it too: back again)
    assert build.score == -20.448 and build.restores == 2 and "put back again" in trace[0][0]
    build, calls, trace, _ = _guide_case(monkeypatch, [])  # (nothing moved: one guide, no put-back, no row)
    assert calls == [None] and build.restores == 0 and not trace


def test_a_put_back_that_doesnt_read_the_checked_score_is_named(monkeypatch):
    from types import SimpleNamespace

    build = _Build(-20.448)
    build.restored_reads = -21.0
    monkeypatch.setattr(inner, "_guide_rows", lambda search, fresh_base=None: (
        setattr(build, "score", -58.6 if fresh_base is None else build.score) or [], []))
    inner.guide_on_delivered(SimpleNamespace(build=build), [])
    rows = [r for r in unfinished.rows(build) if r["part"] == "play guide"]
    assert len(rows) == 1 and "-21.0000" in rows[0]["detail"]
    monkeypatch.setattr(inner, "GUIDE_KEEPS", False)  # (the switch off: the guide's state kept, as before)
    build2 = _Build(-20.448)
    monkeypatch.setattr(inner, "_guide_rows", lambda search, fresh_base=None: (setattr(build2, "score", -58.6) or [], []))
    inner.guide_on_delivered(SimpleNamespace(build=build2), [])
    assert build2.score == -58.6 and build2.restores == 0


def test_finalize_reads_the_guide_on_the_delivered_state():
    import inspect

    from builder.search import play_guide

    assert "play, open_sockets = guide_on_delivered(search, trace, hard)" in inspect.getsource(inner.finalize_task)
    assert "play_guide.guide(search)" not in inspect.getsource(inner.finalize_task)
    assert "fresh_base_on() if fresh_base is None else fresh_base" in inspect.getsource(play_guide.guide)


def _timeline(run_seconds, monkeypatch, tmp_path):
    """(the manager 12 Dec 01:41 (2)) finalize's required steps on a model clock: the run planned at `run_seconds` on 1
    worker with this PC's defaults, the search ending on plan, the non-required steps taking their planned share, then
    each required step its FULL form's as-run cost (open sockets its whole FILL_SECONDS window, LOW: the slowest case)
    within light_end; returns the fillers' trials' window (their stop less their start)."""
    from builder.search import gems as gems_module
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    run = _run(run_seconds)
    _, finalize = run.plan(1)
    light = run_module.finalize_costs_args(run, quick=False)["light"]
    grace = max(run_module.FINALIZE_GRACE_MIN, run_module.FINALIZE_GRACE_SHARE * run_seconds)
    now = [0.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    hard = inner.FinalizeClock(finalize + grace)
    now[0] = finalize - run.required_tail_seconds  # (the planned non-required steps)
    full = {"gem levels": 14.0, "press rates": 1.0, "granted presses": 6.0, "uptimes": 7.0, "play": 5.0,
            "choices": 11.0}  # (as run, POE2T20731-20733; gem levels with its weigh)
    for step in inner.TAIL_ORDER[:inner.TAIL_ORDER.index("fillers")]:
        if step == "open sockets":
            end = inner.light_end(hard, now[0] + gems_module.FILL_SECONDS, light["open sockets"],
                                  inner.owed(light, "open sockets"))
            now[0] = end
        elif step == "light supports":  # (FINALIZE12: one form; it takes its whole reserved reading)
            now[0] += light["light supports"]
        else:
            now[0] += full[step]
    stop = hard.before(inner.owed(light, "fillers") + light["fillers"])
    return stop - now[0]


def test_a_run_twice_the_hint_gives_the_fillers_trials_their_time(monkeypatch, tmp_path):
    from builder.search import gear

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    hint = tail_costs.shortest_seconds(1)
    assert _timeline(2 * hint, monkeypatch, tmp_path) >= gear.FILLERS_MIN_SECONDS - 1e-6
    monkeypatch.setattr(inner, "TRIALS_BEFORE", ())  # (without the trials' share: the open-socket fill takes them)
    # (FINALIZE12: the control at the hint without the light support step, whose 45 s reserve widens the hint and so
    # the slack; with it at 0 the hint and the timeline are as before it)
    monkeypatch.setitem(tail_costs.DEFAULTS, "light supports", 0.0)
    hint = tail_costs.shortest_seconds(1)
    assert _timeline(2 * hint, monkeypatch, tmp_path) < gear.FILLERS_MIN_SECONDS


def test_play_and_choices_are_read_and_reserved():
    trace = [["loaded", 0, 0.0, 0.0, 0], ["play", 0, 5.0, 5.0, 0], ["resolve", 0, 5.5, 5.5, 0],
             ["press rates", 0, 6.0, 6.0, 0], ["uptimes", 0, 12.0, 12.0, 0], ["choices", 0, 23.2, 23.2, 0]]
    out = inner.tail_costs(trace, 0)
    assert out["play"] == 5.5 and abs(out["choices"] - 11.2) < 1e-9
    assert {"play", "choices"} <= set(tail_costs.STEPS) and {"play", "choices"} <= set(tail_costs.ONE_FORM)
    assert inner.TAIL_ORDER.index("open sockets") < inner.TAIL_ORDER.index("play") < inner.TAIL_ORDER.index("press rates")
    assert inner.TAIL_ORDER.index("uptimes") < inner.TAIL_ORDER.index("choices") < inner.TAIL_ORDER.index("fillers")
