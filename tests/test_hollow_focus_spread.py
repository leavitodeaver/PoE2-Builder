"""U508 (AUD1, an OVERCOUNT): Hollow Focus's bells appear round YOU, within 3 m, and each one's shockwave is 2.3 m wide, yet all of them
counted on a boss 5 m away. Pure."""
from __future__ import annotations

import math
import random
from types import SimpleNamespace

import pytest

from builder.search import bosses, conditions, models
from builder.search.models import Skill

WIDE = bosses.hit_radius({"_boss": bosses.DEFAULT})[0]
LEVEL = {models.REPEAT_STAT: 2050}


def _bells(metres, main=True, speed=1.14, **stats):
    bells = Skill(name=models.HOLLOW_FOCUS, cast_time=1 / speed, level_stats=LEVEL)
    other = bells if main else Skill(name="Spark")
    mods, notes = models.repeat_interval_model([bells], other, {"Speed": speed, **stats}, {"enemyDistance": metres * 10} if metres else {})
    return 1 + mods[0]["value"] / 100, notes[0]["basis"]


@pytest.mark.parametrize("metres, wide", [(2.0, 0.3), (2.0, 1.0), (3.6, 0.6), (5.0, 0.3), (5.0, 1.0)])
def test_the_share_is_that_of_bells_thrown_at_random(metres, wide):
    rng, hit, n = random.Random(8), 0, 40000
    for _ in range(n):
        far, turn = 3.0 * math.sqrt(rng.random()), rng.random() * 2 * math.pi
        hit += math.hypot(metres - far * math.cos(turn), far * math.sin(turn)) <= 2.3 + wide
    assert models.bells_reaching(metres, wide) == pytest.approx(hit / n, abs=0.01)


def test_beside_the_boss_half_of_them_reach_him_and_from_afar_hardly_any():
    near, far = models.bells_reaching(2.0, 0.3), models.bells_reaching(5.0, 0.3)
    assert near == pytest.approx(0.48, abs=0.01) and far == pytest.approx(0.04, abs=0.01)
    assert models.bells_reaching(5.7, 0.3) == 0.0 and models.bells_reaching(0.0, 0.3) == pytest.approx((2.6 / 3) ** 2)
    assert models.bells_reaching(0.0, 3.0) == 1.0  # (never above all of them)


def test_the_headline_takes_the_share():
    every = 1 / 2.05 / 1.14
    factor, basis = _bells(5.0)
    assert factor == pytest.approx(every * models.bells_reaching(5.0, WIDE), abs=1e-4) and f"every shockwave reaching him x{every:.3f}" in basis
    assert _bells(2.0)[0] == pytest.approx(every * models.bells_reaching(2.0, WIDE), abs=1e-4)
    # the main skill's own area: the wave and the circle the bells fall in widen alike
    wider = _bells(5.0, AreaOfEffectRadius=46.0)[0]
    assert wider == pytest.approx(every * models.bells_reaching(5.0, WIDE, 4.6), abs=1e-4) and wider > 3 * factor


def test_it_stands_at_the_boss_as_the_main_skill_and_the_search_tries_that_beside_another(monkeypatch):
    assert conditions.natural_distance(set(), models.HOLLOW_FOCUS) == conditions.MELEE_DISTANCE
    assert _bells(None)[0] == pytest.approx(_bells(2.0)[0]) and _bells(None, main=False)[0] == pytest.approx(_bells(5.0, main=False)[0])
    units, how = conditions._boss_distance([], {"_main_types": set(), "_main_skill": models.HOLLOW_FOCUS})
    assert units == 20 and "bells appear round you" in how

    def build(name):
        return SimpleNamespace(groups=lambda: [{"index": 1, "enabled": True, "gems": [], "skills": [{"name": name}]}],
                               call=lambda what, **_: {"passives": []})
    places = conditions.around_places(build(models.HOLLOW_FOCUS), 5.0)
    assert list(places) == [conditions.MELEE_DISTANCE] and models.HOLLOW_FOCUS in places[conditions.MELEE_DISTANCE]
    assert conditions.around_places(build("Spark"), 5.0) == {} == conditions.around_places(build(models.HOLLOW_FOCUS), 2.0)
    monkeypatch.setattr(models, "BELLS_SPREAD", False)
    assert conditions.natural_distance(set(), models.HOLLOW_FOCUS) == conditions.RANGED_DISTANCE
    assert conditions.around_places(build(models.HOLLOW_FOCUS), 5.0) == {}


def test_its_crushing_blows_take_the_same_share(monkeypatch):
    rate, how = models.bell_crush_rate(LEVEL, 1.0, 3.0, 50.0, 0.3)
    assert rate == pytest.approx(models.bells_reaching(5.0, 0.3) / 2.05) and "4% of its bells from 5 m" in how
    monkeypatch.setattr(models, "BELLS_SPREAD", False)
    assert models.bell_crush_rate(LEVEL, 1.0, 3.0, 50.0, 0.3)[0] == pytest.approx(1 / 2.05)
    assert _bells(5.0)[0] == pytest.approx(1 / 2.05 / 1.14, abs=1e-4)
