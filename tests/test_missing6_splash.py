"""(MISSING6, U166) Splash: a Strike's additional Hit on the monsters round its target, on map packs."""

import math
import random
from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import boss_hits, missing6, objective, packs

LINE = "Strikes deal Splash Damage"
RECKONING = "Gain 1 Reckoning when Hit by an Enemy"
MAIN = SimpleNamespace(name="Boneshatter", group=1)


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)


class _Build:
    def __init__(self, goal=Goal.MAPPING, damage=100_000.0, area=1.0, supports=(), minion=False, speed=2.0):
        self.objective = SimpleNamespace(goal=goal)
        self.ctx = SimpleNamespace(gems={"Boneshatter": {"skillTypes": ["Attack", "Melee", "Strike"]},
                                         "Raise Zombie": {"skillTypes": ["CreatesMinion", "Strike"]},
                                         "Earthquake": {"skillTypes": ["Attack", "Melee", "Slam"]}}, any_gems={}, request=None)
        self.supports = supports
        p = "Minion." if minion else ""
        self.seen = {p + "TotalDPS": damage, p + "CombinedDPS": damage, p + "Speed": speed, p + "AreaOfEffectMod": area,
                     "EffectiveMovementSpeedMod": 1.0}

    def groups(self):
        return [{"index": 1, "gems": [{"name": "Boneshatter"}, *({"name": n} for n in self.supports)]}]

    def call(self, what, **kw):
        return {"stats": dict(self.seen)}[what]


def _targets(build, chains=0.0):
    stats = {**build.seen, "LedgerCondChains": chains}
    return objective.clear_estimate(stats, objective.main_dps(stats))["targets"]


def test_a_splash_of_a_metre_and_a_half_reaches_about_one_more():
    assert missing6.splash_others(1.5) == pytest.approx(7 * (1.5 / 4) ** 2)
    assert missing6.splash_others(0.0) == 0.0 and missing6.splash_others(50.0) == 7.0
    others, share = missing6.splash_a_use(1.0, 1.0)
    assert (others, share) == (pytest.approx(0.984, abs=1e-3), 1.0)
    assert missing6.splash_a_use(0.25, 1.0)[0] == pytest.approx(others / 4)
    assert missing6.splash_a_use(1.0, 1.44)[0] == pytest.approx(others * 1.44)


@pytest.mark.parametrize("always,stacks", [(0.0, 0.3), (0.0, 2.5), (1.0, 1.0), (0.4, 12.0)])
def test_reckoning_against_strikes_played_one_by_one(always, stacks):
    rng, total, had = random.Random(3), 0.0, 0
    for _ in range(40_000):
        t, n = rng.expovariate(1.0), 0
        while t < stacks:
            t, n = t + rng.expovariate(1.0), n + 1
        n = min(n, 10)
        if n or rng.random() < always:
            had += 1
            total += 7 * min(1.5 * math.sqrt(1 + 0.2 * n) / 4, 1.0) ** 2
    others, share = missing6.splash_a_use(always, 1.0, stacks)
    assert others == pytest.approx(total / 40_000, rel=0.02) and share == pytest.approx(had / 40_000, abs=0.01)


def test_the_clear_score_reaches_what_the_note_says():
    build = _Build()
    chains, notes = missing6.splash_on_packs(build, MAIN, [LINE])
    before, after = _targets(build), _targets(build, chains)
    assert before == 1.0
    assert after == pytest.approx(missing6.reached_with(1.0, 0.984375))
    assert notes[0]["value"] == "+0.98 monsters a Strike" and f"{after:.1f} monsters a use" in notes[0]["basis"]
    assert "without the Splash" in notes[0]["play"]


def test_more_on_top_of_chains_the_other_models_gave():
    build = _Build()
    chains, _ = missing6.splash_on_packs(build, MAIN, [LINE], 2.0)
    assert _targets(build, 2.0 + chains) == pytest.approx(missing6.reached_with(_targets(build, 2.0), 0.984375))


def test_nothing_without_a_source_a_strike_or_a_pack():
    assert missing6.splash_on_packs(_Build(), MAIN, ["10% increased Damage"]) == (0.0, [])
    assert missing6.splash_on_packs(_Build(goal=Goal.BOSS), MAIN, [LINE]) == (0.0, [])
    assert missing6.splash_on_packs(_Build(), MAIN, [LINE], 0.0, {missing6.SPLASH_ENTRY}) == (0.0, [])
    chains, notes = missing6.splash_on_packs(_Build(), SimpleNamespace(name="Earthquake", group=1), [LINE])
    assert chains == 0.0 and notes[0]["value"] == "0"
    # a line for Minions does nothing for your own Strikes
    assert missing6.splash_on_packs(_Build(), MAIN, ["Minions' Strikes have Melee Splash"]) == (0.0, [])


def test_reckoning_follows_the_hits_you_take(monkeypatch):
    monkeypatch.setattr(boss_hits, "gain_hits", lambda stats: (1.0, "1.00 landed hits/s"))
    slow, notes = missing6.splash_on_packs(_Build(speed=1.0), MAIN, [RECKONING])
    fast, _ = missing6.splash_on_packs(_Build(speed=4.0), MAIN, [RECKONING])
    assert 0 < fast < slow and "1.00 between two Strikes" in notes[0]["basis"]
    monkeypatch.setattr(boss_hits, "gain_hits", lambda stats: (0.0, "none"))
    chains, notes = missing6.splash_on_packs(_Build(), MAIN, [RECKONING])
    assert chains == 0.0 and notes[0]["value"] == "0"


def test_divine_strikes_for_their_share_of_the_time():
    build = _Build()
    full = missing6.splash_on_packs(build, MAIN, [LINE])[0]
    build.divine_splash = 0.5
    assert missing6.splash_on_packs(build, MAIN, [])[0] == pytest.approx(full / 2)
    assert missing6.splash_on_packs(build, MAIN, [LINE])[0] == pytest.approx(full)


@pytest.mark.parametrize("supports,texts", [(("Minion Splash II",), []), ((), ["Minions' Strikes have Melee Splash"])])
def test_minions_get_it_as_damage_a_target(supports, texts):
    build = _Build(supports=supports, minion=True)
    chains, notes = missing6.splash_on_packs(build, SimpleNamespace(name="Raise Zombie", group=1), texts)
    more = notes[0][objective.CLEAR_ADDED_NOTE]
    assert chains == 0.0 and more > 0

    def seconds(damage, targets):
        return 8 / targets * (objective.MONSTER_LIFE / damage + 1 / 2.0)
    assert seconds(100_000 + more, 1.0) == pytest.approx(seconds(100_000, missing6.reached_with(1.0, 0.984375)))
    # your own Strikes' line does nothing for them
    assert missing6.splash_on_packs(_Build(minion=True), SimpleNamespace(name="Raise Zombie", group=1), [LINE]) == (0.0, [])
