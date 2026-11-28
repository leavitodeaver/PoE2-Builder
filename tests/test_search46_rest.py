"""(SEARCH46; GEM53 / the manager 28 Nov: b15's upkeep drop check compared single settles that don't repeat, x0.852 on an
unchanged build) Search._rest_rescore settles a reading to rest (under 0.1%, at most 4 settles, else the lower of the
last two), and the drop check's on / off readings both come from it. Pure: stand-ins whose settles drift."""
import math
from types import SimpleNamespace

import builder.search.inner as inner


def _search(dps_seq):
    build = SimpleNamespace(stats={})
    build.objective = SimpleNamespace(dps=lambda stats: stats["dps"])
    search = object.__new__(inner.Search)
    search.build = build
    seq = list(dps_seq)

    def rescore():
        d = seq.pop(0) if len(seq) > 1 else seq[0]
        build.stats, build.score = {"dps": d}, math.log(d)
        return build.score
    search._rescore = rescore
    return search


def test_a_reading_that_repeats_is_at_rest_after_two_settles():
    search = _search([100.0, 100.0, 999.0])
    assert search._rest_rescore("x") == (math.log(100.0), 100.0)
    assert search.upkeep_rest_log == [{"label": "x", "dps": [100.0, 100.0], "at_rest": True}]


def test_a_drifting_reading_settles_where_it_comes_to_rest():
    search = _search([32.2, 27.5, 27.5])  # (b15's pattern: the second settle of an unchanged build moves it)
    assert search._rest_rescore()[1] == 27.5 and search.upkeep_rest_log[-1]["dps"] == [32.2, 27.5, 27.5]


def test_an_oscillating_reading_takes_the_lower_of_the_last_two():
    search = _search([10.0, 12.0, 10.0, 12.0, 10.0])
    assert search._rest_rescore()[1] == 10.0 and search.upkeep_rest_log[-1]["at_rest"] is False


def test_the_drop_check_compares_both_sides_at_rest(monkeypatch):
    """A skill worth +5% at rest whose 'charged' single settle drifts down 15%: kept (the single-settle check dropped it)."""
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    enabled = {5: True}
    objective = SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}, dps=lambda stats: stats["dps"])
    build = SimpleNamespace(objective=objective, stats={"dps": 1.0}, score=0.0,
                            ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[]))))
    build.set_group = lambda index, enabled=True, _on=enabled: _on.__setitem__(index, enabled)
    build.groups = lambda: [{"main": False, "enabled": enabled[5], "gems": [{"name": "Sigil of Power"}]}]
    search = object.__new__(inner.Search)
    search.build = build
    state = {"fresh": True}

    def rescore():
        at_rest = 105.0 if enabled[5] else 100.0
        d = at_rest * (0.85 if state["fresh"] else 1.0)  # (the first settle after a change reads 15% low)
        state["fresh"] = False
        build.stats, build.score = {"dps": d}, math.log(d)
        return build.score
    search._rescore = rescore
    orig = build.set_group

    def set_group(index, enabled=True):
        state["fresh"] = True
        orig(index, enabled)
    build.set_group = set_group
    search.upkeep_rows = {"Sigil of Power": {"row": {"index": 5}, "uses": 0.03, "seconds": 0.5, "how": "x"}}
    search.upkeep_sync = lambda: False
    assert search.upkeep_drop_losers() == [] and enabled[5]
