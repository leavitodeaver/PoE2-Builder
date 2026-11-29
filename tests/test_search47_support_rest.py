"""SEARCH47: the support step's real trials read at rest behind POE2_SEARCH_SUPPORT_REST (OFF by default; the manager's
ruling 29 Nov 03:30 from SEARCH46's settle audit: 2b75e's one-settle flips were all Gems.discover's trial commits)."""
from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search.gems import Gems


def _gems(rest=None):
    g = object.__new__(Gems)
    g.build = SimpleNamespace(score=1.0)
    g.rest_score, g.rest_cost = rest, {"reads": 0, "seconds": 0.0}
    return g


def test_off_by_default_a_trial_reads_one_settle():
    assert gems_mod.SUPPORT_REST is False
    g = _gems(rest=lambda label: 9.0)
    assert g.resting() is False and g.trial_score("x") == 1.0 and g.rest_cost["reads"] == 0


def test_on_a_trial_reads_at_rest_and_its_cost_is_counted(monkeypatch):
    monkeypatch.setattr(gems_mod, "SUPPORT_REST", True)
    labels = []
    g = _gems(rest=lambda label: labels.append(label) or 0.5)
    assert g.resting() and g.trial_score("support keep") == 0.5 and g.build.score == 0.5
    assert labels == ["support keep"] and g.rest_cost["reads"] == 1 and g.rest_cost["seconds"] >= 0
    assert _gems(rest=None).resting() is False  # (no search to read it: as before)


def test_discover_ranks_a_condition_source_by_its_rest_reading(monkeypatch):
    # (2b75e's pattern: the first settle after the support goes in reads far from where the build comes to rest)
    g = _gems()
    g.conditions = SimpleNamespace(would_enable=lambda text: True)
    g.ctx = SimpleNamespace(gems={"Src": {"description": "x"}})
    g.build.snapshot = lambda: {}
    g.scouting = False

    def commit(index, names, group=None, resolve=True):
        g.build.score = 3.0 if "Src" in names else 1.0  # (the one-settle reading)
    g.commit, g.take_back = commit, lambda *a: commit(0, [])
    off = g.discover(0, ["A"], [(2.0, (2, "Src"))])
    monkeypatch.setattr(gems_mod, "SUPPORT_REST", True)
    g.rest_score = lambda label: 0.8  # (the same state at rest: a loss)
    on = g.discover(0, ["A"], [(2.0, (2, "Src"))])
    meta = g.discover(0, ["A"], [(2.0, (2, "Src"))], group={"main": False})
    assert [s for s, _ in off] == [3.0] and [s for s, _ in on] == [0.8] and [s for s, _ in meta] == [3.0]
