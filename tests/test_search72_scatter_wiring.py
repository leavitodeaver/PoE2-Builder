"""(SEARCH72; SEARCHT1's idea B, the manager 9 Dec 21:23) run.py's side of the finalize scatter: run.scatter_helpers gives
the best finalist the pipe spec and the idle workers helper tasks, guarded on tree-r10's inner.py (456fef345)."""
from types import SimpleNamespace

from builder.search import inner, run

BEST = {"skeleton": {"label": "x"}, "state": {}}


def _run(workers=4):
    return SimpleNamespace(workers=workers, payload={"request": {}})


def test_without_tree_r10s_inner_nothing_changes(monkeypatch):
    monkeypatch.delattr(inner, "finalize_scatter_spec", raising=False)
    assert run.scatter_helpers(_run(), 1, False, 60.0, BEST) == (None, [])


def test_the_idle_workers_get_helpers(monkeypatch):
    asked = []

    def spec_fn(helpers):
        asked.append(helpers)
        return {"address": "pipe", "authkey": b"k", "helpers": helpers}

    monkeypatch.setattr(inner, "finalize_scatter_spec", spec_fn, raising=False)
    spec, helpers = run.scatter_helpers(_run(4), 2, False, 60.0, BEST)  # (two finalists or a finalist and the floor)
    assert asked == [2] and spec["helpers"] == 2 and len(helpers) == 2
    name, args = helpers[0]
    assert name == "builder.search.inner:finalize_helper_task" and args["address"] == "pipe" and args["skeleton"] == BEST["skeleton"]


def test_no_helpers_on_a_quick_finalize_no_tree_pass_no_idle_worker_or_the_switch_off(monkeypatch):
    monkeypatch.setattr(inner, "finalize_scatter_spec", lambda n: {"helpers": n, "address": "a", "authkey": b""},
                        raising=False)
    assert run.scatter_helpers(_run(), 1, True, 60.0, BEST) == (None, [])
    assert run.scatter_helpers(_run(), 1, False, 0.0, BEST) == (None, [])
    assert run.scatter_helpers(_run(2), 2, False, 60.0, BEST) == (None, [])
    monkeypatch.setattr(inner, "finalize_scatter_spec", lambda n: None, raising=False)
    assert run.scatter_helpers(_run(), 1, False, 60.0, BEST) == (None, [])
