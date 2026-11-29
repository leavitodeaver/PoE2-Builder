"""(SEARCH46; GEM53's POE2T9841 / POE2T0508 on b19) The upkeep drop check tries a damaging kept-up skill in Full DPS
before switching it off, and keeps it there when that reads best."""
import math
from types import SimpleNamespace

import builder.search.inner as inner


def _search(monkeypatch, full_reading):
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    enabled = {2: True}
    objective = SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}, full=True, dps=lambda stats: stats["dps"])
    build = SimpleNamespace(objective=objective, stats={"dps": 1.0}, score=0.0,
                            ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[]))))
    build.set_group = lambda index, enabled=True, _on=enabled, **kw: _on.__setitem__(index, enabled)
    search = object.__new__(inner.Search)
    search.build = build

    def rescore():
        d = 832_704.0  # (Bone Cage's hits count 0 out of Full DPS: on, charged, or off read the same)
        build.stats, build.score = {"dps": d}, math.log(d)
        return build.score
    search._rescore = rescore
    search.upkeep_sync = lambda: False
    search.upkeep_rows = {"Bone Cage": {"row": {"index": 2, "name": "Bone Cage"}, "uses": 0.54, "seconds": 0.36, "how": "x"}}
    search._upkeep_full_dps = lambda info: full_reading
    return search, enabled


def test_a_damaging_kept_up_skill_goes_into_full_dps_instead_of_off(monkeypatch):
    search, _ = _search(monkeypatch, (math.log(1_987_450.0), 1_987_450.0))
    assert search.upkeep_drop_losers() == []
    assert search.upkeep_full["Bone Cage"]["with"] == 1_987_450.0 and "Bone Cage" not in search.upkeep_rows


def test_without_a_full_dps_gain_it_is_dropped_as_before(monkeypatch):
    search, enabled = _search(monkeypatch, None)
    assert search.upkeep_drop_losers() == ["Bone Cage"] and not enabled[2]
    assert not getattr(search, "upkeep_full", None)
