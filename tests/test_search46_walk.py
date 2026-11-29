"""(SEARCH46) The upkeep rate walk (inner.UPKEEP_WALK): a kept-up skill whose whole value is read from its use rate is
cast at the fraction of its needed rate our full score likes best; one with an effect counted whatever the rate is left
at its needed rate (a lower rate would overcount). Pure: a stand-in Search whose score reads objective.upkeep_rates."""
import math
from types import SimpleNamespace

import builder.search.inner as inner

NEED, CAST = 0.25, 1.0  # (once per its 4 s duration, 1 s a cast: 25% of the fight)


def _search(monkeypatch, fixed: float, by_rate: float):
    monkeypatch.setattr(inner, "UPKEEP_PRESS", True)
    monkeypatch.setattr(inner, "UPKEEP_WALK", True)
    monkeypatch.setattr(inner, "upkeep_use", lambda row: (NEED, "once per its 4.00 s duration", CAST))
    enabled = {3: True}
    objective = SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}, dps=lambda stats: math.exp(stats["score"]))
    build = SimpleNamespace(objective=objective, stats={"score": 0.0}, score=0.0,
                            ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[]))))
    build.set_group = lambda index, enabled=True, _on=enabled: _on.__setitem__(index, enabled)
    build.groups = lambda: [{"main": False, "enabled": enabled[3], "gems": [{"name": "Thunderstorm"}]}]
    search = object.__new__(inner.Search)
    search.build = build
    search.upkeep_candidates = lambda: {"Thunderstorm": {"index": 3}} if enabled[3] else {}

    def rescore():
        rate = objective.upkeep_rates.get("Thunderstorm")
        share = 1.0 if rate is None else min(1.0, rate / NEED)  # (no rate read: PoB's own, full uptime)
        value = (fixed + by_rate * share) if enabled[3] else 0.0
        score = value + math.log(1 - objective.upkeep_busy)
        build.stats, build.score = {"score": score}, score
        return score
    search._rescore = rescore
    return search


def test_a_skill_read_wholly_from_its_rate_is_cast_at_the_best_fraction(monkeypatch):
    search = _search(monkeypatch, 0.0, 0.3)  # (0.3 f + ln(1 - 0.25 f): best at f = 0.75 of the grid)
    search.upkeep_round()
    info = search.upkeep_rows["Thunderstorm"]
    assert abs(info["uses"] - 0.75 * NEED) < 1e-12 and info["need"] == NEED
    assert info["how"].startswith("at 75% of the rate that keeps it up")
    assert abs(search.build.objective.upkeep_busy - 0.75 * NEED * CAST) < 1e-9
    assert set(info["walk"]) == {"0.25", "0.5", "0.75", "1"}
    assert info["with"] > info["walk"]["1"]["dps"] - 1e-9


def test_a_skill_with_an_effect_counted_whatever_the_rate_keeps_its_needed_rate(monkeypatch):
    search = _search(monkeypatch, 0.1, 0.3)  # (0.1 of it read at full uptime at any rate: a lower rate overcounts)
    search.upkeep_round()
    info = search.upkeep_rows["Thunderstorm"]
    assert info["uses"] == NEED and "refused" in info["walk"]
    assert info["how"] == "once per its 4.00 s duration"


def test_the_walk_is_off_by_default():
    assert inner.os.environ.get("POE2_SEARCH_UPKEEP_WALK") == "1" or inner.UPKEEP_WALK is False

