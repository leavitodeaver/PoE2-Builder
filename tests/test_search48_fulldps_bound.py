"""(SEARCH48; the manager 29 Nov 14:40: e5263f9a broke TRAIN 160's test_searchd1_engine, its extra Full DPS tries running
a step long enough for the pool's watchdog) Search._upkeep_full_dps is bounded: a group adding nothing to PoB's Full
DPS goes back after one recalculation (no press re-rating, no settle to rest), each skill is tried once per group
contents, and a try that loses puts the group back off and out of Full DPS."""
import math
from types import SimpleNamespace

import builder.search.inner as inner

INFO = {"row": {"index": 2, "name": "Bone Cage"}, "uses": 0.54, "seconds": 0.36, "how": "x"}


def _search(full_gain: float):
    calls = []
    groups = {2: {"enabled": False, "fullDPS": False}}
    build = SimpleNamespace(objective=SimpleNamespace(full=True), stats={"FullDPS": 1000.0}, score=0.0)

    def set_group(index, enabled=True, fullDPS=None, **kw):
        calls.append(("set_group", enabled, fullDPS))
        groups[index]["enabled"] = enabled
        if fullDPS is not None:
            groups[index]["fullDPS"] = fullDPS
        on = groups[index]["enabled"] and groups[index]["fullDPS"]
        build.stats = {"FullDPS": 1000.0 + (full_gain if on else 0.0)}
    build.set_group = set_group
    build.groups = lambda: [{"index": 2, "gems": [{"name": "Bone Cage"}, {"name": "Some Support"}]}]
    search = object.__new__(inner.Search)
    search.build = build
    search.assumptions = SimpleNamespace(rate_presses=lambda: calls.append(("rate_presses",)))
    search.press_sync = lambda: calls.append(("press_sync",))
    search._rescore = lambda: calls.append(("rescore",)) or 0.0
    search._rest_rescore = lambda label="": calls.append(("rest",)) or (math.log(build.stats["FullDPS"]), build.stats["FullDPS"])
    return search, calls, groups


def test_a_buff_that_deals_nothing_goes_back_after_one_recalculation_and_is_not_tried_again():
    search, calls, groups = _search(0.0)
    assert search._upkeep_full_dps(INFO) is None
    assert ("rate_presses",) not in calls and ("rest",) not in calls  # (the costly part never runs)
    assert groups[2] == {"enabled": False, "fullDPS": False}
    calls.clear()
    assert search._upkeep_full_dps(INFO) is None and calls == []  # (cached: no PoB call at all)


def test_a_damaging_skill_is_read_at_rest_once():
    search, calls, groups = _search(500.0)
    reading = search._upkeep_full_dps(INFO)
    assert reading == (math.log(1500.0), 1500.0) and ("rest",) in calls and groups[2]["fullDPS"]
    calls.clear()
    assert search._upkeep_full_dps(INFO) is None and calls == []  # (tried once per group contents)


def test_a_losing_try_puts_the_group_back_off_and_out_of_full_dps(monkeypatch):
    # (the drop check: Full DPS reads higher than before but loses to the charged reading: e5263f9a left it on)
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    search, calls, groups = _search(500.0)
    build = search.build
    build.ctx = SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[])))
    build.objective.dps = lambda stats: stats["FullDPS"]
    readings = iter([(10.0, 22026.0), (5.0, 148.0)])  # (charged, off) before the Full DPS try's own reading (7.3)
    rest = search._rest_rescore
    search._rest_rescore = lambda label="": next(readings) if "Full DPS" not in label else rest(label)
    search.upkeep_sync = lambda: False
    search.upkeep_rows = {"Bone Cage": dict(INFO)}
    search.upkeep_drop_losers()
    assert groups[2]["fullDPS"] is False  # (back out of Full DPS)
    assert groups[2]["enabled"] is True and "Bone Cage" in search.upkeep_rows  # (charged beat off: kept up, charged)
