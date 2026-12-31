"""FINALIZE8 (AUDIT86 pass 382's NITs, the manager 12 Dec 06:08 (3)): the fresh re-score's dropped press choices are
read; the optional steps' look-aheads owe the required re-settle; a hard-stopped step's kept state is settled and
compared back before it is kept."""
import inspect
from types import SimpleNamespace

from builder.search import inner
from builder.search.state import OutOfTime


class SettleBuild:
    """A build whose settle moves its score to `settles_to` (None: settle changes nothing)."""

    def __init__(self, settles_to=None):
        self.score, self.state, self.stop_at, self.stopped, self.restored = 1.0, "start", None, False, []
        self.settles_to = settles_to
        self.objective = SimpleNamespace(deficits=lambda stats: [], _weight=lambda d: 0.0,
                                         score=lambda stats: self.score)
        self.stats = {}

    def snapshot(self):
        return {"score": self.score, "state": self.state}

    def restore(self, snap):
        self.score, self.state = snap["score"], snap["state"]
        self.restored.append(snap["state"])


def _search(build, raise_in_settle=False):
    calls = []

    def settle():
        calls.append(build.stop_at)
        if raise_in_settle:
            raise OutOfTime()
        if build.settles_to is None:
            return False
        build.score = build.settles_to
        return True
    return SimpleNamespace(build=build, step=lambda phase, fn, *a: fn(*a), settle=settle, calls=calls)


def _cut_at(build, score):
    def body():
        build.state, build.score = "mid-trial", score
        raise OutOfTime()
    return body


def test_a_kept_state_that_settles_below_the_start_gives_the_start_back(monkeypatch):
    from builder.search import gear as gear_module

    monkeypatch.setattr(gear_module, "shortfall_of", lambda build: 0.0)
    build = SettleBuild(settles_to=0.9)  # (read 1.2 mid-trial, 0.9 once settled: below the start's 1.0)
    search = _search(build)
    assert inner.kept_stop(search, 50.0, "open sockets", _cut_at(build, 1.2)) == (None, True)
    assert build.state == "start" and build.score == 1.0
    assert search.calls and all(at is None for at in search.calls)  # (settled under the outer stop only, here none)
    build2 = SettleBuild(settles_to=1.1)  # (still above the start once settled: kept, at its settled score)
    inner.kept_stop(_search(build2), 50.0, "open sockets", _cut_at(build2, 1.2))
    assert build2.state == "mid-trial" and build2.score == 1.1
    build3 = SettleBuild(settles_to=0.9)
    inner.kept_stop(_search(build3, raise_in_settle=True), 50.0, "open sockets", _cut_at(build3, 1.2))
    assert build3.state == "start"  # (the outer stop firing mid-settle: the start comes back)
    assert build3.stop_at is None and not build3.stopped


def test_the_kept_settle_switch_keeps_the_old_behaviour(monkeypatch):
    from builder.search import gear as gear_module

    monkeypatch.setattr(gear_module, "shortfall_of", lambda build: 0.0)
    monkeypatch.setattr(inner, "KEPT_SETTLE", False)
    build = SettleBuild(settles_to=0.9)
    search = _search(build)
    inner.kept_stop(search, 50.0, "open sockets", _cut_at(build, 1.2))
    assert build.state == "mid-trial" and not search.calls


def test_the_optional_look_aheads_owe_the_required_re_settle():
    src = inspect.getsource(inner.finalize_task)
    assert 'audit_ahead += owed(light, "export")' in src
    assert 'why_ahead += owed(light, "export")' in src
    assert 'fresh_ahead += owed(light, "export")' in src
    assert inner.owed({"why items": 9.0, "re-settle": 2.0}, "export") == 2.0
    assert inner.owed({}, "export") == 0.0  # (no costs given: the gates, a quick retry)


class _Drift:
    def __init__(self):
        self.build = SimpleNamespace(objective=SimpleNamespace(dps=lambda stats: 100.0), stats={})

    def settle(self):
        return False


def test_the_fresh_scores_dropped_press_choices_are_read_and_said(monkeypatch):
    out = {}

    def fresh():
        out["press_dropped"] = ["Gone Skill"]
        return 100.0
    drift = inner.reapply_drift(_Drift(), fresh, out)
    assert drift["press_dropped"] == ["Gone Skill"]
    assert "press_dropped" not in inner.reapply_drift(_Drift(), None, {})  # (no fresh score: nothing to say)
    notes = []
    monkeypatch.setattr(inner.unfinished, "note", lambda build, where, part, detail="": notes.append((part, detail)))
    assert inner.press_dropped_note(object(), drift) and "Gone Skill" in notes[0][1]
    assert not inner.press_dropped_note(object(), {"press_dropped": []})
    src = inspect.getsource(inner.finalize_task)
    assert "out=fresh_out" in src and "read_afresh(search, fresh, late, fresh_out)" in src
    assert "press_dropped_note(build, result[\"reapply_drift\"])" in src
    assert 'out["press_dropped"] = list(fresh.press_dropped)' in inspect.getsource(inner.fresh_score)


def test_the_guides_own_row_and_unchanged_choices_are_recorded():
    # (POE2T20742: export read 0.5 / 0.7 s where the guide's own row took its 10-13 s; unchanged choices wrote no row,
    # so their ~10 s went into the fillers' reading)
    trace = [["uptimes", 0, 10.0, 10.0, 0], ["choices (unchanged)", 0, 20.0, 20.0, 0],
             ["fillers [bare fill 5.0 s]", 0, 30.0, 30.0, 0], ["finish passes 1", 0, 60.0, 60.0, 0],
             ["sync / meta notes", 0, 60.5, 60.5, 0],
             ["play guide: its re-score moved the score -1.0 -> -1.1; the delivered state put back", 0, 72.5, 72.5, 0],
             ["budget guard", 0, 73.0, 73.0, 0], ["play guide + export", 0, 74.0, 74.0, 0],
             ["reload check", 0, 75.0, 75.0, 0]]
    out = inner.tail_costs(trace, 1)
    assert out["choices"] == 10.0 and out["fillers"] == 10.0
    assert abs(out["export"] - 15.0) < 1e-9  # (0.5 + 12.0 + 0.5 + 1.0 + 1.0: the guide's row and the guard counted)
    src = inspect.getsource(inner.finalize_task)
    assert 'trace.append(["choices (unchanged)", round(build.score, 4)])' in src


# (the manager's RULING 12 Dec 09:43: the reserve never takes the skeleton tries' time; POE2T20745 / 20746 probed 1-2 of
# 6 skeletons with it, 5 of 6 without)

def _run(seconds, workers=1):
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    request = {"schema_version": 1, "name": "f8", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    return run_module.Run(BuildRequest(**request), seconds=seconds, workers=workers)


def test_the_probe_round_is_planned_and_fitted_without_the_reserve(tmp_path, monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    run = _run(300.0)
    probe, finalize = run.plan(6)
    reserve = run.required_tail_seconds
    assert reserve > 60.0  # (the light tail: most of the time a 300 s run on 1 worker has)
    assert run.probe_finalize == finalize - reserve  # (the focus rounds and later stops still read the full finalize)
    fit_first = run_module.probes_that_fit(run.remaining() - run.probe_finalize, run_module.MIN_PROBE, 1, 6)
    fit_before = run_module.probes_that_fit(run.remaining() - finalize, run_module.MIN_PROBE, 1, 6)
    assert fit_first > fit_before  # (more skeletons tried)
    monkeypatch.setattr(run_module, "PROBES_FIRST", False)
    old = _run(300.0)
    old_probe, old_finalize = old.plan(6)
    assert old.probe_finalize == old_finalize and old_probe <= probe  # (the switch off: as before)
    src = inspect.getsource(run_module.Run)
    assert 'self.remaining() - getattr(self, "probe_finalize", finalize), MIN_PROBE' in src  # (fit_probes)
    assert "self.remaining() < halving_stop(finalize, getattr(self, \"probe_finalize\", finalize), probe," in src  # (the halving rounds: FINALIZE9, A67-211)
    assert "focus_seconds = self.remaining() - finalize - closing" in src  # (the reserve: from the improvement time)


def test_the_hint_asks_for_the_time_that_holds_the_probe_share_and_the_reserve(tmp_path, monkeypatch):
    from builder.search import run as run_module
    from builder.search import tail_costs
    from builder.search.inner import SPEND_POINTS_MIN

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    c, tail = tail_costs.costs(1), tail_costs.required_tail_seconds(1)
    other = c["warm"] + run_module.FINALIZE_WRAP + 5.0 + SPEND_POINTS_MIN
    first = tail_costs.shortest_seconds(1)
    assert first >= other + tail / (1.0 - run_module.PROBE_FIT_SHARE) - 1e-9
    monkeypatch.setattr(run_module, "PROBES_FIRST", False)
    assert tail_costs.shortest_seconds(1) <= first
