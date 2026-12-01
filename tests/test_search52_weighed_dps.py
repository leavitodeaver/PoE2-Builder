"""SEARCH52 (RAMP2's ask, the manager 1 Dec 00:19): Search.weigh_uptimes leaves the last WEIGHED headline on the build
(build.weighed_dps), which fight_ramp.real_fight reads instead of objective.dps before the round's part-time weighing."""
from types import SimpleNamespace

from builder.search import inner
from builder.search.inner import Search


def stub_search(monkeypatch, on: float, off: float, effects: dict):
    monkeypatch.setattr(inner, "_part_time", lambda search: effects)
    monkeypatch.setattr(inner, "_without", lambda search, var, info, on_stats, on_dps: (off / on_dps, {}, {"D": off}))
    monkeypatch.setattr(inner, "_off_stats", lambda search, infos: {"D": on * (off / on) ** len(infos)})
    monkeypatch.setattr(inner, "_uptime_floor_rows", lambda *a: [])
    objective = SimpleNamespace(uptime_factor=1.0, floor_deltas=[])
    objective.dps = lambda stats: stats["D"] * objective.uptime_factor  # (as objective.dps: the factor applied)
    objective.score = lambda stats: objective.dps(stats)
    search = SimpleNamespace(build=SimpleNamespace(objective=objective, stats={"D": on}, score=0.0), play_notes={},
                             floor_without=lambda live, on_stats: [])
    return search


def test_the_weighed_headline_is_left_on_the_build(monkeypatch):
    effects = {"conditionOnslaught": (0.5, {"label": "Onslaught", "value": True})}
    search = stub_search(monkeypatch, on=1000.0, off=600.0, effects=effects)
    Search.weigh_uptimes(search)
    assert search.build.weighed_dps == 800.0  # 1000 x (0.5 + 0.5 x 0.6)
    assert search.build.weighed_dps == search.build.objective.dps(search.build.stats)


def test_with_nothing_part_time_it_is_the_plain_headline(monkeypatch):
    search = stub_search(monkeypatch, on=1000.0, off=600.0, effects={})
    Search.weigh_uptimes(search)
    assert search.build.weighed_dps == 1000.0
