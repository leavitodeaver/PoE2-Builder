"""(FINALIZE4, A67-167) The finished build's gem relevel is never cut by finalize's hard end (THE USER's 4 Dec rule:
every gem at the highest level the build can pay for): past it, the main group goes first and the uptime weigh is
skipped; POE2_SEARCH_RELEVEL_ALWAYS=0 gives FINALIZE3's cut. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_module
from builder.search import inner


class Now:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _search():
    calls = []
    gems = SimpleNamespace(relevel_notes=[])

    def relevel_added(every=None, main_first=False):
        calls.append(("relevel", every, main_first))
        gems.relevel_notes.append({"gem": "Arc"})
        return True
    gems.relevel_added = relevel_added
    search = SimpleNamespace(build=SimpleNamespace(score=2.0), gems=gems,
                             weigh_uptimes=lambda: calls.append(("weigh",)))
    return search, calls


def test_relevel_runs_past_the_hard_end_main_first_without_the_weigh(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    monkeypatch.setattr(inner, "RELEVEL_ALWAYS", True)
    hard = inner.FinalizeClock(10.0)
    now.t = 2000.0
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, hard, trace)
    assert calls == [("relevel", True, True)]
    assert hard.cuts == [] and not getattr(search.build, "unfinished", None)
    assert "raised" in trace[0][0] and "past the time limit" in trace[0][0]
    assert search.gems.relevel_notes[0]["where"] == "finish"


def test_relevel_in_time_weighs_first_in_plain_order(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, inner.FinalizeClock(30.0), trace)
    assert calls == [("weigh",), ("relevel", True, False)]
    assert "past the time limit" not in trace[0][0]


def test_relevel_always_off_gives_the_old_cut(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    monkeypatch.setattr(inner, "RELEVEL_ALWAYS", False)
    hard = inner.FinalizeClock(10.0)
    now.t = 2000.0
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, hard, trace)
    assert calls == [] and hard.cuts == ["gem levels"]
    assert search.build.unfinished[0]["part"] == "gem levels"


def test_relevel_both_switches_off_runs_nothing(monkeypatch):
    monkeypatch.setattr(inner, "RELEVEL_FINISH", False)
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", False)
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, inner.FinalizeClock(None), trace)
    assert calls == [] and trace == []


def test_main_first_orders_the_main_group_first(monkeypatch):
    seen = []
    groups = [{"index": 1, "main": False, "fromItem": False, "label": "x", "gems": [{"name": "A", "support": False}]},
              {"index": 2, "main": True, "fromItem": False, "label": "y", "gems": [{"name": "B", "support": False}]}]
    g = gems_module.Gems.__new__(gems_module.Gems)
    g.build = SimpleNamespace(groups=lambda: groups)
    g.ctx = SimpleNamespace(request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0)))
    monkeypatch.setattr(gems_module.Gems, "_relevel_paid",
                        lambda self, group, raise_, floor: seen.append(group["index"]) or False)
    g.relevel_added(every=True, main_first=True)
    assert seen == [2, 1]
    seen.clear()
    g.relevel_added(every=True)
    assert seen == [1, 2]
