"""PERF188 rows 1-2 (POE2T35041: one probe task's ascendancy step ran 127.65 s past its deadline): the hard stop fires
once (Build.tick), so a broad `except Exception` that catches it left the rest of the task with no stop.
- Tree.point_value lets OutOfTime through;
- the ascendancy round reads the point bonus from this ascendancy's own nodes (another class's point nodes cost
  point_value's what-ifs for a bonus of 0);
- Search.step arms the stop again after a step that returned past a stop it caught (STOP_REARM)."""
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.state import OutOfTime
from builder.search.tree import Tree
from tests.test_ggg3_ascendancy_spend import ASC, POINT, _Build, _tree


def test_point_value_lets_the_hard_stop_through():
    tree = Tree.__new__(Tree)
    tree.candidates = {}

    def frontier(points):
        raise OutOfTime()

    tree.frontier = frontier
    with pytest.raises(OutOfTime):
        tree.point_value()
    tree.frontier = lambda points: (_ for _ in ()).throw(RuntimeError("a stand-in"))  # (other errors: as before)
    tree.build = SimpleNamespace(call=lambda *a, **k: {"nodes": []})
    assert tree.point_value() == 0.0


def test_another_ascendancys_point_node_costs_no_point_value():
    build = _Build({5}, {5: 4.0}, {5: 4.0})
    tree = _tree(build, ASC, {5: "Notable"}, [[5, 7]])
    tree.ctx.nodes[900] = {"linked": [], "stats": [POINT], "ascendancy": "Pathfinder"}  # (not in this class's graph)
    calls = []
    tree.point_value = lambda points=1: calls.append(points) or 0.0
    tree.ascendancy_round(None)
    assert calls == []
    # (this class's own point node still asks it)
    build = _Build({5}, {5: 4.0}, {5: 4.0})
    tree = _tree(build, ASC, {5: "Notable"}, [[5, 7]], {7: [POINT]})
    tree.point_value = lambda points=1: calls.append(points) or 0.0
    tree.ascendancy_round(None)
    assert calls == [1]


class _StepBuild:
    def __init__(self):
        self.score, self.evals, self.stop_at, self.stopped, self.phase = 1.0, 0, 50.0, False, None

    def snapshot(self):
        return "snap"


def _search(build):
    search = inner.Search.__new__(inner.Search)
    search.build, search.timing, search.overrun = build, {}, {}
    search.deadline, search.stop_at, search.boundary = 40.0, 50.0, "boundary"
    search.task_steps = 0  # (PERF192, ARM_FIRST_STEP: __init__ sets it, and every step counts itself there)
    return search


def _swallow(build):
    build.stopped, build.stop_at = True, None  # (Build.tick fired; the step's broad except caught it)


def test_a_step_that_swallowed_the_stop_arms_it_again():
    build = _StepBuild()
    search = _search(build)
    search.step("ascendancy", _swallow, build)
    assert build.stop_at == 50.0 and search.stops_swallowed == {"ascendancy": 1}
    # (no stop fired: nothing changes)
    build = _StepBuild()
    search = _search(build)
    search.step("supports", lambda: None)
    assert build.stop_at == 50.0 and not getattr(search, "stops_swallowed", {})


def test_the_switch_off_leaves_it_swallowed(monkeypatch):
    monkeypatch.setattr(inner, "STOP_REARM", False)
    build = _StepBuild()
    search = _search(build)
    search.step("ascendancy", _swallow, build)
    assert build.stop_at is None


def test_the_export_reserves_its_slow_readings(tmp_path, monkeypatch):
    """(PERF188 row 2) the export, the last required step, reads the ~90th percentile of its recent readings."""
    import json

    from builder.search import tail_costs

    path = tmp_path / "costs.json"
    path.write_text(json.dumps({"3": {"export": [14.5, 22.0, 7.9, 12.4, 32.3]}}), encoding="utf-8")  # (PERF187's gate)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(path))
    assert "export" in tail_costs.WORST
    assert abs(tail_costs.costs(3)["export"] - tail_costs.quantile([14.5, 22.0, 7.9, 12.4, 32.3], 0.9)) < 1e-9
    assert tail_costs.costs(3)["export"] > 28.0  # (the median was 14.5)
