"""(FIX5, U445) Powered by Verisium gives its Infusions at once, and Verisium Infusions have a counter of their own."""
import random

import pytest

from builder.search import assumptions as a


def played(own, single, casts, each, uses, keep, own_cap, cap, seconds=20.0, n=60000):
    """The same fight played out use by use, with random pickups."""
    rng = random.Random(7)
    held = {"own": 0, "any": 0}
    last = {"own": 0.0, "any": 0.0}
    nexts = {"own": rng.expovariate(own) if own else 1e18, "single": rng.expovariate(single) if single else 1e18,
             "cast": 0.013 if casts else 1e18}
    found = 0
    for k in range(1, n + 1):
        now = k / uses
        while (t := min(nexts.values())) <= now:
            what = min(nexts, key=nexts.get)
            pool, most, gives = ("own", own_cap, 1) if what == "own" else ("any", cap, each if what == "cast" else 1)
            if t - last[pool] > seconds:
                held[pool] = 0
            held[pool] = min(most, held[pool] + gives)
            last[pool] = t
            nexts[what] = t + (1 / casts if what == "cast" else rng.expovariate(own if what == "own" else single))
        for pool in held:
            if now - last[pool] > seconds:
                held[pool] = 0
        pool = "own" if held["own"] else "any"
        if held[pool]:
            found += 1
            held[pool] -= rng.random() >= keep
    return found / n


@pytest.mark.parametrize("case", [
    (0.0, 0.0, 0.198, 4, 1.44, 0.0, 3, 3),   # LOOP1's Spark: 41%, not 55%
    (0.0, 0.0, 0.198, 4, 1.44, 0.0, 3, 4),   # one more of the limit: nothing lost, 55%
    (0.3, 0.0, 0.198, 4, 1.44, 0.0, 3, 3),   # some of the element's own beside them
    (0.5, 0.2, 0.15, 3, 2.3, 0.25, 3, 3),    # single Verisium ones and a chance to keep
    (0.0, 0.0, 0.03, 4, 0.1, 0.0, 3, 3),     # a cast each 33 s: they run out after 20 s
])
def test_the_chain_says_what_the_played_fight_says(case):
    own, single, casts, each, uses, keep, own_cap, cap = case
    assert a.infusion_found_two(own, single, casts, each, uses, keep, own_cap, cap) == pytest.approx(played(*case), abs=0.012)


def test_loop1s_spark_finds_an_infusion_for_41_percent_of_its_casts():
    assert a.infusion_found_two(0, 0, 0.198, 4, 1.44, 0.0, 3, 3) == pytest.approx(3 * 0.198 / 1.44, abs=1e-6)  # 0.4125
    assert a.infusion_found_two(0, 0, 0.198, 4, 1.44, 0.0, 3, 4) == pytest.approx(4 * 0.198 / 1.44, abs=1e-6)  # 0.55
    assert a.infusion_found_two(0, 0, 0.198, 4, 0.5, 0.0, 3, 3) == pytest.approx(1.0)  # (2.5 casts between two uses of it)
    assert a.infusion_found_two(0, 0, 2.0, 4, 1.0) == 1.0 and a.infusion_found_two(0, 0, 0, 0, 1.0) == 0.0


def test_single_infusions_alone_read_as_one_pool_does():
    assert a.infusion_found_two(0.0, 1.0, 0, 0, 2.0, 0.0, 3, 3) == pytest.approx(a.infusion_found(1.0, 2.0, 0.0, 3), abs=1e-6)
    assert a.infusion_found_two(1.0, 0.0, 0, 0, 2.0, 0.5, 3, 3) == pytest.approx(a.infusion_found(1.0, 2.0, 0.5, 3), abs=1e-6)


def supply_of(lines=(), present=None, **own):
    supply, _ = a.infusion_supply({a.VERISIUM: {}, **(present or {})}, list(lines), set(),
                                  verisium=(4 * 0.198, "test", 0.0, (0.198, 4.0)))
    supply.update(own)
    return supply


def test_the_builds_supply_knows_the_bunch_and_the_limit_is_verisiums_own(monkeypatch):
    supply = supply_of()
    assert supply["Any"] == pytest.approx(0.792) and supply["_bunch"] == (0.198, 4.0)
    assert a.infusion_pool_found(supply, ["Lightning"], 1.44, 0.0, []) == pytest.approx(0.4125, abs=1e-6)
    more = ["+1 to maximum number of Elemental Infusions"]
    assert a.infusion_pool_found(supply, ["Lightning"], 1.44, 0.0, more) == pytest.approx(0.55, abs=1e-6)
    assert "3 Verisium held" in a.infusion_held_words(supply, "Lightning", []) and "1 of them lost" in a.infusion_held_words(
        supply, "Lightning", [])
    assert "lost at every cast" not in a.infusion_held_words(supply, "Lightning", more)
    assert a.verisium_usable(supply, []) == pytest.approx(3 * 0.198) and a.verisium_usable(supply, more) == pytest.approx(0.792)
    assert a.verisium_held(supply, 0.0, 0.0, []) == pytest.approx(1.0)  # (a cast each 5 s, 20 s long)
    monkeypatch.setattr(a, "INFUSION_BUNCH", False)
    assert a.infusion_pool_found(supply, ["Lightning"], 1.44, 0.0, []) > 0.54  # (as before: one by one, 6 held)
    assert "6 held" in a.infusion_held_words(supply, "Lightning", [])


def test_the_elements_own_infusions_are_used_first_and_fill_the_gap():
    without = a.infusion_pool_found(supply_of(), ["Lightning"], 1.44, 0.0, [])
    beside = a.infusion_pool_found(supply_of(Lightning=0.3), ["Lightning"], 1.44, 0.0, [])
    assert without + 0.15 < beside < without + 0.3 / 1.44 + 1e-9


def test_a_build_without_verisium_reads_as_before():
    supply = {"Fire": 0.4, "Cold": 0.0, "Lightning": 0.0, "Any": 0.0}
    assert a.infusion_pool_found(supply, ["Fire"], 1.0, 0.0, []) == a.infusion_found(0.4, 1.0, 0.0, 3, 20.0)
    assert a.infusion_pool_found(supply, [], 1.0, 0.0, []) == 0.0
