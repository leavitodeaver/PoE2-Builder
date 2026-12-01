"""MECH125's pure tests (no PoB)."""
from builder.search import conditions as c


def _box(var):
    return next(x for x in c.CONDITIONS if x.var == var)


def test_melee_hit_recently_is_your_own_melee_hits_not_a_totems():
    """(MECH125, RESEARCH77 (4)) the box is on for a Melee main you use yourself, off for one a totem uses (an OVERCOUNT
    before), and from your own side Melee Attacks for a non-Melee or totem main (an UNDERCOUNT before)."""
    cond = _box(c.MELEE_RECENTLY_VAR)
    assert cond.value_fn is not None and not cond.main_types
    own = c._hit_melee_recently([], {"_main_types": {"Melee", "Attack"}})
    assert own[0] is True and "your own" in own[1]
    # a totem's socketed attack (byTotem) / a totem skill (TotemLife, SummonsTotem): not yours
    for stats in ({"_main_types": {"Melee", "Attack"}, "_main_by_totem": True},
                  {"_main_types": {"Melee", "Attack"}, "TotemLife": 900},
                  {"_main_types": {"Melee", "SummonsTotem"}}):
        value, basis = c._hit_melee_recently([], stats)
        assert value == 0.0 and "totem's" in basis and "off" in basis
    # a totem main with your own side Melee Attack at 0.125 hits/s: a hit in the last 4 s half the fight
    side = [{"name": "Sunder", "hits": 0.125, "how": "Sunder 0.12 hits/s"}]
    on, basis, up = c._hit_melee_recently([], {"_main_types": {"Melee", "Attack"}, "_main_by_totem": True,
                                                "_own_melee_side": side})
    assert on and abs(up - 0.5) < 1e-9 and "Sunder" in basis
    # a spell main: silent with no own melee (as before), on from a side melee attack (capped at the whole fight)
    assert c._hit_melee_recently([], {"_main_types": {"Spell"}}) == (0.0, "")
    on, basis, up = c._hit_melee_recently([], {"_main_types": {"Spell", "Projectile"},
                                                "_own_melee_side": [{"name": "Shield Charge", "hits": 2.0}]})
    assert on and up == 1.0 and "isn't Melee" in basis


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
