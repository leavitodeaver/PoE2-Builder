"""(MISSING6, U156) An ailment the main skill Consumes, as the damage between its hits finds it: half as often where another skill or a
ground puts it there."""

import random
from types import SimpleNamespace

import pytest

from builder.search import conditions, missing6

MAIN = "Siphoning Strike"


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)


def _played(hits, chance, extra, seconds=200_000.0):
    """(the share of the hits that find it, the share of the time it is there), hit by hit: a consumption, then 1 s immune."""
    rng, step = random.Random(5), 1 / hits
    t, on_since, immune, found, up, count = 0.0, None, 0.0, 0, 0.0, 0
    coming = rng.expovariate(extra) if extra > 0 else float("inf")
    while t < seconds:
        t += step
        while coming < t:  # (the other skill's applications)
            if on_since is None and coming >= immune:
                on_since = coming
            coming += rng.expovariate(extra)
        count += 1
        if on_since is not None:
            found, up, on_since, immune = found + 1, up + t - on_since, None, t + 1.0
        elif t >= immune and rng.random() < chance:
            on_since = t
    return found / count, up / t


@pytest.mark.parametrize("hits, chance, extra", [(2.0, 0.0, 0.2), (3.0, 0.3, 0.0), (2.0, 0.1, 0.2)])
def test_the_time_against_the_hits_as_played(hits, chance, extra):
    found, up = _played(hits, chance, extra)
    assert missing6.time_for_hits(hits * chance, extra) == pytest.approx(up / found, rel=0.06)


def test_the_edges():
    assert missing6.time_for_hits(1.0, 0.0) == 1.0 and missing6.time_for_hits(0.0, 1.0) == 0.5
    assert missing6.time_for_hits(0.0, 0.0) == 1.0 and missing6.time_for_hits(1.0, 0.0, ground=1.0) == 0.5
    assert missing6.time_for_hits(0.0, 1.0, kept=0.5) == 0.75  # (half the consumptions leave it there)


def _build(rest=300.0, full=True):
    objective = SimpleNamespace(full=full, main_entry=MAIN, entry_scales={"Minion": 2.0}, press_scales={})
    return SimpleNamespace(objective=objective, stats={"SkillDPS": [
        {"name": MAIN, "dps": 400.0, "count": 1}, {"name": "Minion", "dps": rest, "count": 1}]})


STATS = {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 0.0, "_consumes": {"Shock": MAIN},
         "_ailment_others": {"Shock": [("Orb of Storms", 0.5, 1.0, 4.0)]}}


def test_only_the_other_skills_part_reads_the_time():
    got = missing6.between_consumptions(_build(), STATS, {})
    assert got["conditionEnemyShocked"][0] == pytest.approx(1 - 0.6 * 0.5) and set(got) == {"conditionEnemyShocked"}
    # the main skill's own Shocks: one number for both; no other skill's damage; no consuming
    assert missing6.between_consumptions(_build(), {**STATS, "ShockChancePerHit": 100.0, "_ailment_others": {}}, {}) == {}
    assert missing6.between_consumptions(_build(rest=0.0), STATS, {}) == {}
    assert missing6.between_consumptions(_build(full=False), STATS, {}) == {}
    assert missing6.between_consumptions(_build(), {**STATS, "_consumes": {}}, {}) == {}
    reapplied = missing6.between_consumptions(_build(), {**STATS, "_consume_reapply": {"Shock": 0.5}}, {}, conditions.consume_reapply)
    assert reapplied["conditionEnemyShocked"][0] == pytest.approx(1 - 0.6 * 0.25)


def test_the_search_weighs_that_share_and_says_why():
    build = SimpleNamespace(between_consumed={"conditionEnemyShocked": (0.7, "why")})
    got = missing6.weighed_between(build, {"conditionEnemyShocked": (0.2, {"label": "Shocked", "value": True}), "other": (0.5, {"label": "x"})})
    assert got["conditionEnemyShocked"] == (pytest.approx(0.14), {"label": "Shocked (why)", "value": True}) and got["other"] == (0.5, {"label": "x"})
    assert missing6.weighed_between(None, {"a": (1.0, {})}) == {"a": (1.0, {})}
