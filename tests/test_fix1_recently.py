"""FIX1, U324 and U332: how often your hits Ignite and Shock the boss, one reading for his state and for the "Recently" lines."""
import pytest

from builder.search import conditions as c
from builder.search import models, recovery
from builder.search.recovery import Income


def chain(chance: float, fresh: float, n: float) -> float:
    """The share without the ailment, walked hit by hit: the state is the hits since the last application."""
    k, frac = int(n), n - int(n)
    states = [1.0] + [0.0] * (k + 1)  # (0 .. k hits ago: he carries it when the next hit lands; k + 1: he doesn't)
    for _ in range(20000):
        new = [0.0] * (k + 2)
        for ago, share in enumerate(states):
            p = chance if ago + 1 <= k else fresh
            new[0] += share * p
            new[min(ago + 1, k + 1)] += share * (1 - p)
        states = new
    # between two hits: covered all the way up to k - 1 hits ago, for `frac` of the way at k hits ago
    return 1.0 - sum(states[:k]) - states[k] * frac


@pytest.mark.parametrize("n", [0.4, 1.0, 2.5, 8.0])
def test_the_share_without_the_ailment_is_what_a_walk_hit_by_hit_gives(n):
    assert c.periodic_absent(0.3, n) == pytest.approx(chain(0.3, 0.3, n), abs=1e-6)
    assert c.periodic_absent(0.3, n, 0.2) == pytest.approx(chain(0.3, 0.2, n), abs=1e-6)
    assert c.periodic_absent(0.3, n, 0.3) == c.periodic_absent(0.3, n)
    assert c.periodic_absent(0.3, n, 0.2) > c.periodic_absent(0.3, n)


def test_a_certain_hit_keeps_it_up_once_it_is_there():
    assert c.periodic_absent(1.0, 2.0, 0.1) == 0.0
    assert c.periodic_absent(1.0, 0.5, 0.5) == pytest.approx(0.75)  # (half of the hits, each lasting half the gap)


FIRE = {"Speed": 1.0, "HitChance": 100.0, "IgniteChancePerHit": 5.0, "IgniteDuration": 4.0}


def test_an_ignite_recently_counts_the_flammability_that_stands_on_the_boss():
    """U324: 8 s x 1 hit a second x 5% stand on him, so a hit Ignites at 45%, as his Ignited share reads it."""
    share, how = c.applied_recently(FIRE, "Ignite")
    assert share == pytest.approx(1 - 0.55 ** 4) and "45%" in how
    assert share == pytest.approx(c.ailment_uptime(FIRE, "Ignite"))  # (a 4 s Ignite and a 4 s window: one number)
    assert c.applied_recently(FIRE, "Ignite", 8.0)[0] == pytest.approx(1 - 0.55 ** 8)
    beside = {**FIRE, "_ailment_others": {"Ignite": [("Fireball", 1.0, 0.05, 4.0)]}}
    assert c.applied_recently(beside, "Ignite")[0] == pytest.approx(1 - 0.15 ** 8)  # (both at 5% + 80%)


def test_a_consumed_ignite_leaves_no_flammability_standing():
    for key in ("_consumes", "_side_consumes"):
        eaten = {**FIRE, key: {"Ignite": (0.1, "x")}}
        assert c.applied_recently(eaten, "Ignite")[0] == pytest.approx(1 - 0.95 ** 4)
        assert c.main_ignite_chance(eaten) == pytest.approx(0.05)


def test_hits_that_land_together_count_for_recently_too():
    shock = {"Speed": 1.0, "HitChance": 100.0, "ShockChancePerHit": 20.0, "ShockDuration": 8.0}
    assert c.applied_recently(shock, "Shock")[0] == pytest.approx(1 - 0.8 ** 4)
    assert c.applied_recently({**shock, "_hits_per_use": 2.0}, "Shock")[0] == pytest.approx(1 - 0.8 ** 8)


def test_the_hit_that_brings_the_shock_has_the_chance_against_an_unshocked_boss():
    """U332: a build with "more against Shocked enemies" Shocks him less often than it keeps him Shocked."""
    shock = {"Speed": 0.1, "HitChance": 100.0, "ShockChancePerHit": 10.0, "ShockDuration": 8.0}
    lower = {**shock, c.FRESH_CHANCE: {"Shock": 0.8}}
    assert c.shock_share(shock) == pytest.approx(0.08)
    assert c.shock_share(lower) == pytest.approx(0.064)  # (8 s in 10 s, one hit each: every hit finds him without it)
    fast, slower = {**shock, "Speed": 1.0}, {**lower, "Speed": 1.0}
    assert c.shock_share(slower) == pytest.approx(1 - c.periodic_absent(0.10, 8.0, 0.08))
    assert c.shock_share(slower) < c.shock_share(fast)
    # a consumed Shock always comes back on a boss without it
    eaten = {**slower, "_consumes": {"Shock": "x"}}
    assert c.shock_share(eaten) == pytest.approx(c.consumed_share(1.0, 0.08))
    beside = {**slower, "_side_consumes": {"Shock": (0.2, "x")}}
    assert c.shock_share(beside) < c.shock_share({**beside, c.FRESH_CHANCE: None})
    # and "Recently" lies between the two chances
    got = c.applied_recently(slower, "Shock")[0]
    assert 1 - 0.92 ** 4 < got < 1 - 0.90 ** 4


class Boxes:
    """A build whose Shock chance is 10% with the box on and 8% with it off."""

    def __init__(self, on=True):
        self.config, self.calls = {"conditionEnemyShocked": on}, []

    def call(self, name, **kw):
        self.calls.append((name, kw))
        if name == "getConfig":
            return {"input": dict(self.config)}
        self.config.update(kw["vars"])
        return {"stats": {"ShockChancePerHit": 10.0 if self.config["conditionEnemyShocked"] else 8.0}}


def reader(build):
    made = c.Conditions.__new__(c.Conditions)
    made.build = build
    return made


LINE = [{"text": "30% increased Damage with Hits against Shocked Enemies", "source": "item:Gloves"}]


def test_the_chance_is_read_again_only_where_a_line_names_the_state():
    build = Boxes()
    read = reader(build)
    assert read._fresh_chances([{"text": "20% increased Magnitude of Shock you inflict", "source": "x"}],
                               {"ShockChancePerHit": 10.0}) == {} and build.calls == []
    assert read._fresh_chances(LINE, {"ShockChancePerHit": 10.0}) == {"Shock": pytest.approx(0.8)}
    assert build.config["conditionEnemyShocked"] is True  # (switched on again)
    asked = [name for name, _ in build.calls].count("setConfig")
    assert read._fresh_chances(LINE, {"ShockChancePerHit": 10.0})["Shock"] == pytest.approx(0.8)
    assert [name for name, _ in build.calls].count("setConfig") == asked == 2  # (kept while nothing moved)
    assert reader(Boxes(on=False))._fresh_chances(LINE, {"ShockChancePerHit": 8.0}) == {}


def test_a_gain_on_ignite_counts_the_same_chance():
    assert c.main_ignite_chance(FIRE) == pytest.approx(0.45)
    assert c.main_ignite_chance({**FIRE, "_main_skill": c.INCINERATE}) == pytest.approx(0.05)
    assert c.main_ignite_chance({**FIRE, "_hits_per_use": 2.0}) == pytest.approx(0.45)
    assert c._exposure_events("ignite", FIRE)[0] == pytest.approx(0.45)
    income, texts = Income(), ["Recover 25 Life when you Ignite an Enemy"]
    recovery.event_income(income, {"Life": 2000, "Mana": 1000, "IgniteChancePerHit": 5.0}, texts, hits=2.0,
                          ignite_chance=c.main_ignite_chance(FIRE))
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(25 * 2.0 * 0.45)
    assert models.number(c.ailment_hits(FIRE, "Ignite").chance) == pytest.approx(0.45)
