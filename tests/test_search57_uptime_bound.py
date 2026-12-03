"""SEARCH57 (TIME5's POE2T11046 via the manager 3 Dec, an OVERCOUNT): a part-time effect never lifts the weighed DPS above
its always-on reading: each row's ratio is counted at most 1 and the product at most 1. 68b6d904a1's press-fit state read
two chill rows at 249.18 / 213.22 (factors 66.6 / 55.9, multiplied: uptime factor 249). Pure: test_search48's stand-in."""
from builder.search import inner
from tests.test_search48_uptime_floor import stub_search


def test_a_without_state_above_the_with_state_is_not_credited(monkeypatch):
    monkeypatch.setattr(inner, "UPTIME_BOUND", True)
    effects = {"conditionEnemyChilled": (0.73, {"label": "Chilled", "value": True}),
               "conditionChilledRecently": (0.73, {"label": "You chilled an enemy Recently", "value": True})}
    search, objective, _ = stub_search(monkeypatch, on=100.0, off=24_918.0, effects=effects)
    inner.Search.weigh_uptimes(search)
    assert objective.uptime_factor == 1.0
    assert all(r["ratio_above_1"] and r["factor"] == 1.0 for r in search.uptime_rows)


def test_a_buff_still_weighs_below_one(monkeypatch):
    monkeypatch.setattr(inner, "UPTIME_BOUND", True)
    effects = {"conditionOnslaught": (0.5, {"label": "Onslaught", "value": True})}
    search, objective, _ = stub_search(monkeypatch, on=1000.0, off=500.0, effects=effects)
    inner.Search.weigh_uptimes(search)
    assert abs(objective.uptime_factor - 0.75) < 1e-9


def test_the_bounds():
    assert inner.bounded_ratio(249.18) == 1.0 and inner.bounded_ratio(0.9) == 0.9
    assert inner.capped_uptime_factor(2034.0, [50.0]) == 1.0 and inner.capped_uptime_factor(0.4, [0.5]) == 0.4


def test_a_linked_group_cannot_lift_another_effects_weight(monkeypatch):
    """(SEARCH58) _weigh_or_groups / _weigh_shared_flags were fed the RAW ratios and readings: two linked boxes whose
    states read above the all-on DPS gave a correction above 1, which lifted a real buff's x0.75 back toward 1. With the
    readings bounded as the rows are, the group's expected value is an average of readings <= 1 and the buff keeps its
    weight."""
    monkeypatch.setattr(inner, "UPTIME_BOUND", True)
    effects = {"conditionCritRecently": (0.5, {"label": "Crit Recently", "value": True}),
               "conditionSkillCritRecently": (0.5, {"label": "Skill Crit Recently", "value": True}),
               "conditionOnslaught": (0.5, {"label": "Onslaught", "value": True})}
    single = {"conditionCritRecently": 2.0, "conditionSkillCritRecently": 2.0, "conditionOnslaught": 0.5}
    search, objective, _ = stub_search(monkeypatch, on=100.0, off=100.0, effects=effects)
    monkeypatch.setattr(inner, "_without", lambda s, var, info, on_stats, on: (single[var], {}, {"D": on * single[var]}))
    # (the two Crit boxes together read x50: not independent, so the either / or group is weighed state by state)
    monkeypatch.setattr(inner, "_off_stats", lambda s, infos: {"D": 100.0 * (50.0 if len(infos) == 2 else 2.0)})
    inner.Search.weigh_uptimes(search)
    assert abs(objective.uptime_factor - 0.75) < 1e-9  # (Onslaught's 0.5 + 0.5 x 0.5; the Crit group counts as 1)
    monkeypatch.setattr(inner, "UPTIME_BOUND", False)
    inner.Search.weigh_uptimes(search)
    assert objective.uptime_factor > 0.75  # (the old reading: the group's raw states lift the product)
