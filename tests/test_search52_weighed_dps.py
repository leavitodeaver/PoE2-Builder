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


def _state_search(weighed):
    """(SEARCH55, A52-3) a stand-in with what Search._scoring_state / _put_scoring_state read."""
    objective = SimpleNamespace(**{k: None for k in Search.SCORING_FIELDS})
    build = SimpleNamespace(objective=objective)
    if weighed is not None:
        build.weighed_dps = weighed
    search = SimpleNamespace(build=build, assumptions=SimpleNamespace(**{k: None for k in Search.ASSUMPTION_FIELDS}),
                             conditions=SimpleNamespace(uptimes={}, found_uptimes=None), uptime_cache={},
                             uptime_floor={}, uptime_rows=[], play_notes={}, press_rows={}, upkeep_rows={},
                             upkeep_dropped={}, SCORING_FIELDS=Search.SCORING_FIELDS,
                             ASSUMPTION_FIELDS=Search.ASSUMPTION_FIELDS, BUILD_FIELDS=Search.BUILD_FIELDS)
    return search


def test_a_restore_puts_back_the_weighed_headline_of_the_state_it_restores():
    # (AUDIT52 A52-3: a rejected trial re-weighed, then the restore kept the REJECTED state's weighed_dps)
    search = _state_search(800.0)
    saved = Search._scoring_state(search)
    search.build.weighed_dps = 650.0  # (the trial's weighing)
    Search._put_scoring_state(search, saved)
    assert search.build.weighed_dps == 800.0


def test_a_restored_state_never_weighed_has_no_weighed_headline():
    search = _state_search(None)
    saved = Search._scoring_state(search)
    search.build.weighed_dps = 650.0
    Search._put_scoring_state(search, saved)
    assert getattr(search.build, "weighed_dps", None) is None


def test_the_minion_readings_go_with_their_state_too():
    # (AUDIT52 A52-7: MECH-B's Build.minion_alive / minion_boss_kills, read one pass behind)
    search = _state_search(800.0)
    search.build.minion_alive = {"Raise Zombie": 0.8}
    saved = Search._scoring_state(search)
    search.build.minion_alive = {"Raise Zombie": 0.2}
    search.build.minion_boss_kills = 3.0
    Search._put_scoring_state(search, saved)
    assert search.build.minion_alive == {"Raise Zombie": 0.8} and not hasattr(search.build, "minion_boss_kills")
