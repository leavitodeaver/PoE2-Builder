"""(U330) The stage log, POE2_SEARCH_STAGE_LOG: one line for each stage of a search, OFF by default. No engine: a stand-in
build whose steps score it."""

from __future__ import annotations

import inspect
import json
import re
import types

import pytest

from builder.search import coarse_fill, inner, stage_log
from builder.search.inner import OutOfTime, Search


class Goal:
    def dps(self, stats: dict) -> float:
        return stats["dps"]


class StandIn:
    """What the log reads of a build."""

    def __init__(self, score: float = 1.0) -> None:
        self.label, self.score, self.evals, self.commits = "Witch, Fireball", score, 0, 0
        self.objective, self.stats, self.phase, self.stop_at = Goal(), {"dps": 100.0}, "setup", None

    def commit(self, score: float) -> None:
        self.commits += 1
        self.score = score
        stage_log.committed(self)

    def snapshot(self) -> dict:
        return {"score": self.score}


@pytest.fixture
def log(tmp_path, monkeypatch):
    where = tmp_path / "log"
    monkeypatch.setenv(stage_log.SWITCH, str(where))
    yield where
    stage_log.close()


def ended(where) -> list[dict]:
    return [r for r in stage_log.read(where) if "seconds" in r]


def test_off_writes_nothing_and_opens_no_stage(tmp_path, monkeypatch):
    monkeypatch.delenv(stage_log.SWITCH, raising=False)
    monkeypatch.chdir(tmp_path)
    build = StandIn()
    with stage_log.stage(build, "gear"):
        assert stage_log.open_stages == []
        build.commit(2.0)
    stage_log.event("status", message="hello")
    assert list(tmp_path.iterdir()) == []


def test_a_stage_says_when_what_it_tried_and_what_it_gained(log):
    build = StandIn()
    with stage_log.stage(build, "gear", deadline=stage_log.clock.now() + 20):
        build.evals += 7
        build.commit(1.5)
        build.commit(1.2)  # (a trial that was worse)
        build.commit(1.5)  # (put back: no better than before)
        build.commit(1.8)
    [row] = ended(log)
    assert (row["stage"], row["inside"], row["line"]) == ("gear", [], "Witch, Fireball")
    assert (row["tries"], row["scorings"], row["kept"]) == (7, 4, 2)
    assert row["gain"] == pytest.approx(0.8) and row["score"] == 1.8 and row["dps"] == 100.0
    assert row["begin"] <= row["end"] and 19 < row["left"] <= 20 and row["cut"] is None


def test_a_stage_inside_another_and_a_whole_task_around_them(log):
    build = StandIn()
    with stage_log.stage(None, "optimize_task"):
        with stage_log.stage(build, "jewels"):
            with stage_log.stage(build, "item_socket_trial"):
                build.evals += 3
                build.commit(2.0)
            build.evals += 1
    rows = {r["stage"]: r for r in ended(log)}
    assert rows["item_socket_trial"]["inside"] == ["optimize_task", "jewels"]
    assert rows["jewels"]["tries"] == 4 and rows["jewels"]["kept"] == 1  # (its parts' tries are its own too)
    task = rows["optimize_task"]
    assert (task["tries"], task["kept"], task["gain"]) == (4, 1, None)  # (and each counted once in the task)


def test_a_cut_stage_names_its_stop_and_claims_no_gain(log):
    build = StandIn()
    with pytest.raises(OutOfTime), stage_log.stage(build, "tree"):
        build.commit(9.0)  # (inside a trial: the search goes back to its last whole state)
        raise OutOfTime()
    [row] = ended(log)
    assert row["cut"] == "OutOfTime" and row["gain"] is None
    assert stage_log.open_stages == []


def test_the_first_score_of_a_new_build_is_no_gain(log):
    build = StandIn(score=float("-inf"))
    with stage_log.stage(build, "setup"):
        build.commit(1.0)
    assert ended(log)[0]["gain"] is None
    json.loads((next(log.glob("stages-*.jsonl"))).read_text(encoding="utf-8").splitlines()[-1])


def test_the_search_logs_each_step_it_makes(log):
    build = StandIn()
    search = types.SimpleNamespace(build=build, timing={}, overrun={}, deadline=None, task_steps=0, boundary=None)

    def fn(by: float) -> None:
        build.evals += 2
        build.commit(build.score + by)

    assert Search.step(search, "gear", fn, 0.5) is True
    assert Search.step(search, "jewels", fn, 0.0) is False
    rows = ended(log)
    assert [r["stage"] for r in rows] == ["gear", "jewels"]
    assert [r["kept"] for r in rows] == [1, 0]
    assert rows[0]["gain"] == pytest.approx(search.timing["gear"][2]) and rows[0]["tries"] == search.timing["gear"][1]


def test_the_finishs_rows_are_logged_as_they_come(log):
    build = StandIn()
    trace = inner.TimedTrace(build, inner.clock.now(), inner.time.perf_counter())
    trace.append(["gear polish", 1.25])
    [row] = [r for r in stage_log.read(log) if r.get("event") == "finish step"]
    assert (row["step"], row["score"], row["line"]) == ("gear polish", 1.25, "Witch, Fireball")
    assert len(trace[0]) == 5  # (the trace itself as before)


def test_a_finish_row_says_which_settings_moved(log):
    build = StandIn()
    config = {"conditionLowMana": True, "customMods": "10% more Damage\n5% increased Cast Speed"}
    build.call = lambda name, **_: {"input": dict(config)}
    trace = inner.TimedTrace(build, inner.clock.now(), inner.time.perf_counter())
    trace.append(["weighed", 2.0])
    config.update(conditionLowMana=False, customMods="10% more Damage\n4% increased Cast Speed")
    trace.append(["polish", 1.8])
    trace.append(["open sockets", 1.8])
    moved = [r["moved"] for r in stage_log.read(log) if r.get("event") == "finish step"]
    assert moved == [None, "conditionLowMana True -> False; -5% increased Cast Speed; +4% increased Cast Speed", ""]


def test_the_runs_messages_are_logged_but_not_its_progress(log):
    from builder.search.run import Run

    seen = []
    run = types.SimpleNamespace(on_event=seen.append, started=inner.clock.now())
    Run.emit(run, "status", message="Probing 3 skeleton(s) for 20s", labels=["a", "b"])
    Run.emit(run, "progress", evals=5)
    [row] = [r for r in stage_log.read(log) if "event" in r]
    assert row["event"] == "status" and row["message"].startswith("Probing 3") and "labels" not in row
    assert [e["kind"] for e in seen] == ["status", "progress"]


def test_the_list_of_a_passs_stages_is_the_searchs_own():
    """A stage added to a pass has to be named here too, or the reader can't say that nothing reached it."""
    source = inspect.getsource(Search.blocks)
    steps = source[source.index("steps = ["):source.index("if STARVED_EARLY")]
    assert tuple(re.findall(r'^            \("([^"]+)",', steps, flags=re.M)) == stage_log.PASS_STAGES


def test_the_reader_names_what_never_began_and_what_never_ended(log):
    build = StandIn()
    with stage_log.stage(None, "optimize_task"):
        for name in ("gear", "gear", "supports"):
            with stage_log.stage(build, name):
                build.evals += 1
                build.commit(build.score + 0.5)
    stage_log.event("status", message="Probing")
    stage_log._write({"began": 1.0 + stage_log.time.time(), "pid": 1, "run": 0, "line": "Monk", "stage": "tree", "inside": []})
    found = stage_log.table(stage_log.read(log))
    rows = {r["stage"]: r for r in found["stages"]}
    assert rows["gear"]["times"] == 2 and rows["gear"]["gain"] == pytest.approx(1.0) and rows["gear"]["kept"] == 2
    assert "jewels" in found["never"] and "gear" not in found["never"] and "tree" not in found["never"]
    assert [r["stage"] for r in found["stopped"]] == ["tree"]
    shown = stage_log.text(stage_log.read(log))
    assert "Stages of a pass that never began: ascendancy, tree rebuild" in shown
    assert "and never ended: tree (Monk)" in shown and "status: Probing" in shown


def test_the_parts_stand_under_their_stage(log):
    build = StandIn()
    with stage_log.stage(None, "optimize_task"):
        with stage_log.stage(build, "jewels"):
            with stage_log.stage(build, "try_new_socket"):
                pass
        with stage_log.stage(build, "conditions"):
            pass
    rows = stage_log.read(log)
    for row in rows:
        if row.get("seconds") is not None and row["stage"] == "optimize_task":
            row["seconds"] = 12.0  # (of which its two stages took next to nothing)
    assert "In no named part: optimize_task 12 s" in stage_log.text(rows)
    order = [r["stage"] for r in stage_log.tree_order(stage_log.table(stage_log.read(log))["stages"])]
    assert order == ["optimize_task", "jewels", "try_new_socket", "conditions"]


def test_the_places_that_log(log):
    """The coarse fill's steps, the jewel round's parts and the methods that no step wraps."""
    from builder.search.jewels import Jewels

    build = StandIn()
    jewels = types.SimpleNamespace(build=build, _round_parts=None)
    assert Jewels._part(jewels, "try_new_socket", lambda: True) is True
    assert [r["stage"] for r in ended(log)] == ["try_new_socket"]
    assert "stage_log.stage(search.build" in inspect.getsource(coarse_fill)
    for method in (Search.setup, Search.setup_seed, Search.weigh_uptimes, Search.kick):
        assert hasattr(method, "__wrapped__")
