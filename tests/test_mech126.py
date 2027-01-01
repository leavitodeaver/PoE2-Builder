"""MECH126's pure tests (no PoB)."""
import pytest

from builder.search import conditions as c


def test_bypass_rate_is_the_searchs_play_choice():
    """(MECH126; the manager's brief item 3, THE USER's no-flat-rates rule) how much of the fight a bypass skill takes is
    a play choice: the search's chosen rate caps what the spare charges pay for; its plain rate is the "without it" row;
    with no choice the earlier reading (every spare charge) stays, labelled as the default."""
    cap, how = c.bypass_chosen_cap(5.0, 0.25, None)
    assert cap == 5.0 and "no rate chosen" in how
    cap, how = c.bypass_chosen_cap(5.0, 0.25, 1.25)
    assert cap == pytest.approx(1.0) and "the search chose 1.250" in how
    assert c.bypass_chosen_cap(5.0, 0.25, 0.25)[0] == 0.0  # (without it: on its cooldown)
    assert c.bypass_chosen_cap(5.0, 0.25, 0.1)[0] == 0.0  # (never below its cooldown)
    assert c.bypass_chosen_cap(5.0, 0.25, 99.0)[0] == 5.0  # (never above its use rate)
    rates = c.bypass_trial_rates(0.25, 6.25)
    assert rates[0] == 0.25 and rates[-1] == 6.25 and len(rates) == len(c.BYPASS_TRIAL_SHARES)

    class B:
        pass
    b = B()
    assert c.bypass_press_rates(b) == {}
    setattr(b, c.BYPASS_TIMING, {"Arctic Howl": (0.25, 6.25), "Stuck": (1.0, 1.0)})
    assert c.bypass_press_rates(b) == {"Arctic Howl": rates}


def test_bypass_row_says_when_the_search_chose_no_bypass():
    """(MECH126) a bypass skill the search keeps on its cooldown isn't called short of charges."""
    _, rows, inc = c.bypass_mods({"Infernal Cry": (0.0, "x; the search chose 0.125 uses/s (a play choice)", 1.0, 8.0)})
    assert not inc and "chose not to bypass" in rows[0]["value"]
    _, rows, _ = c.bypass_mods({"Infernal Cry": (0.0, "x", 0.0, 8.0)})
    assert "no charge to spare" in rows[0]["value"]


def test_each_ground_walks_out_at_its_own_radius(monkeypatch):
    """(MECH126; GEM57's held note) Incinerate's ground 1.4 m and Ball Lightning's 0.9 m (an OVERCOUNT at the 2 m
    default), Frost Nexus' Chilled Ground patch 3 m (an UNDERCOUNT at 2 m); the others keep 2 m."""
    from builder.search import models
    seen = []

    def stay(stats, radius, seconds, per_second, still=0.0):
        seen.append(radius)
        return 0.5, 0.5, f"r{radius}"
    monkeypatch.setattr(c, "ground_stay", stay)
    far = {"_distance_choice": (8.0, "")}
    _, how = c.ignited_ground({"Incinerate": (0.05, "x"), "Ball Lightning": (0.1, "y"), "Explosive Spear": (0.1, "z")},
                              [], far)
    assert sorted(seen) == [0.9, 1.4, 2.0] and "0.35 s" in how and "0.9 m" in how
    seen.clear()
    monkeypatch.setattr(models, "buildup_rate", lambda stats, kind: 0.1)
    monkeypatch.setattr(models, "immobilise_duration", lambda stats, kind: 1.0)
    # (MECH128: Frost Nexus makes its patch on its own skill's Freezes: the main skill here fills the whole bar)
    share, how = c.chilled_ground({"Speed": 1.0, "HitChance": 100.0, "FreezeBuildupAvg": 10.0}, ["On Freezing Enemies create Chilled Ground"],
                                  {c.FROST_NEXUS})
    assert sorted(seen) == [c.CHILLED_GROUND_RADIUS, 3.0] and "3 m" in how and share > 0


def test_hit_recently_from_your_own_hits_beside_a_totem_main():
    """(MECH126; the x1.21 MECH125 left open) PoB's melee box implies Hit Recently, and PoB sets Hit Recently itself only
    for a main skill you use that hits; beside a totem main your own hits of any type now set it (an UNDERCOUNT before:
    a non-melee hit of yours read no Hit Recently once the melee box went off for a totem's melee hits)."""
    cond = next(x for x in c.CONDITIONS if x.var == c.HIT_RECENTLY_VAR)
    assert cond.value_fn is c._you_hit_recently and not cond.main_types
    assert c._you_hit_recently([], {}) == (0.0, "")
    assert c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 0.0}]}) == (0.0, "")
    on, basis, up = c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 0.125, "how": "Spark 0.12 hits/s"}]})
    assert on and up == pytest.approx(0.5) and "Spark" in basis
    on, _, up = c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 3.0}]})
    assert on and up == 1.0


def test_your_main_skills_hits_count_for_the_minions_beside_it(monkeypatch):
    """(U860) Full DPS counts the minion as if your main skill weren't used: a minion beside it asks the box for your hits."""
    main = {"Speed": 0.2, "HitChance": 100.0, "_main_types": ["Spell", "Projectile"], "_minion_beside": True}
    on, basis, up = c._you_hit_recently([], main)
    assert on and up == pytest.approx(0.8) and "minions beside it" in basis
    assert c._you_hit_recently([], {**main, "_own_side_hits": [{"name": "Spark", "hits": 0.05}]})[2] == pytest.approx(1.0)
    assert c._you_hit_recently([], {**main, "_minion_beside": False}) == (0.0, "")  # (nobody asks: Path of Building's own rule)
    for other in (["SummonsTotem"], ["Trapped"], ["Minion"]):  # (none of them is your hit)
        assert c._you_hit_recently([], {**main, "_main_types": other}) == (0.0, "")
    monkeypatch.setattr(c, "MAIN_HIT_RECENTLY", False)
    assert c._you_hit_recently([], main) == (0.0, "")
