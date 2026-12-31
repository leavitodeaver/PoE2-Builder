"""SEARCH51 (the manager 30 Nov: YES): Search.include_granted doesn't run a granted skill's trial again on the state it
already failed on (each trial is a full press round; the finish passes call it on an unchanged build: POE2T0131's 2b75c
seed finalize spent 120 s per call keeping nothing)."""
from types import SimpleNamespace

from builder.search import inner


class _Build:
    def __init__(self):
        self.score = 10.0
        self.stats = {}
        self.ctx = SimpleNamespace(all_gems={"x": {}}, gems={})
        self.objective = SimpleNamespace(full=True)
        self.flags = {1: (True, True), 2: (True, False)}  # (group 1 the main, group 2 the granted skill)
        self.equipped = {}

    def groups(self):
        return [{"index": i, "main": i == 1, "fromItem": i == 2, "enabled": e, "fullDPS": f,
                 "gems": [{"name": "Granted" if i == 2 else "Main"}]} for i, (e, f) in self.flags.items()]

    def call(self, method, **kwargs):
        if method == "groups":  # (SEARCHB46: the second copy of a granted skill is folded first; none here)
            return {"groups": [], "mainSocketGroup": 1}
        return {"nodes": []} if method == "allocatedNodes" else {"SkillDPS": None}

    def snapshot(self):
        return dict(self.flags)

    def restore(self, snap):
        self.flags = dict(snap)

    def set_group(self, index, enabled=None, fullDPS=None, **kwargs):
        e, f = self.flags[index]
        self.flags[index] = (e if enabled is None else enabled, f if fullDPS is None else fullDPS)


def _search(build, trials):
    search = inner.Search.__new__(inner.Search)
    search.build = build
    search.seed_notes = []
    search.assumptions = SimpleNamespace(rate_presses=lambda: None)
    search.press_sync = lambda: None
    search._rescore = lambda: None
    search._scoring_state = lambda: {}
    search._put_scoring_state = lambda saved: None
    search.shortfall = lambda stats: 0.0
    search.press_round = lambda limit: trials.append(build.score)  # (the trial: the build doesn't gain)
    return search


def test_a_failed_trial_is_not_run_again_on_the_same_state(monkeypatch):
    monkeypatch.setattr(inner, "pressed_group", lambda group, gems, granted=None: True)
    build, trials = _Build(), []
    search = _search(build, trials)
    assert search.include_granted() is False
    assert search.include_granted() is False  # (the same build: no second press round)
    assert len(trials) == 1
    build.score = 10.0005  # (a re-settle's sliver: still the same build)
    search.include_granted()
    assert len(trials) == 1
    build.score = 10.5  # (the build moved: tried again)
    search.include_granted()
    assert len(trials) == 2
    assert build.flags[2] == (True, False)  # (put back each time)
