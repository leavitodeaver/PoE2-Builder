"""MECH125's pure tests (no PoB)."""
from builder.search import conditions as c


def _box(var):
    return next(x for x in c.CONDITIONS if x.var == var)


def test_bypass_skills_share_one_budget_of_the_players_time():
    """(MECH125, an OVERCOUNT: probe POE2T0919, 1aa2456756) two bypass Warcries each capped at their own use rate took
    192% of the fight; together they now take at most BYPASS_TIME_MOST, every cap scaled by one factor."""
    import pytest
    out = {"Rage": [("Arctic Howl", 6.07, "how", 8.0, 15.0), ("Ferocious Roar", 6.07, "how", 8.0, 15.0)]}
    timing = {"Arctic Howl": (1 / 6.31, 0.24), "Ferocious Roar": (1 / 6.31, 0.24)}
    held = c.bypass_time_shared(out, timing)
    used = sum(timing[n][0] * (timing[n][1] + cap) for n, cap, *_ in held["Rage"])
    assert used == pytest.approx(c.BYPASS_TIME_MOST)
    assert held["Rage"][0][1] == pytest.approx(held["Rage"][1][1]) and held["Rage"][0][4] == 15.0
    assert "held with Arctic Howl, Ferocious Roar" in held["Rage"][0][2]
    # one skill whose spam fits the budget: unchanged
    one = {"Endurance": [("Infernal Cry", 1.0, "how", 8.0)]}
    assert c.bypass_time_shared(one, {"Infernal Cry": (0.8, 0.125)}) == one
