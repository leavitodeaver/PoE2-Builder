"""GEM72 (5 Dec 2026): pure tests (no PoB engine)."""
import math

import pytest

from builder.search import conditions, models
from builder.search.models import Skill


def _share(sd, r, d):
    return math.erf(math.degrees(math.asin(r / d)) / (sd * math.sqrt(2)))


def test_shotgun_fragments_count_at_the_builds_own_distance():
    """R95-21 (RESEARCH96): the fragments that land are counted at PoB's enemyDistance (the build's one distance), not a
    fixed 2 m: at the 5 m ranged stand only a third of Fragmentation Rounds' 10 reach a 0.4 m boss."""
    frag = Skill("Fragmentation Rounds", group=1, attack=True)
    radius = models.bosses.hit_radius({})[0]
    at5 = {"ProjectileCount": 10, "_config": {"enemyDistance": 50}}
    hits, why = models._shotgun_count(frag, at5, frag)
    assert hits == pytest.approx(10 * _share(8.0, radius, 5.0))
    assert hits < 6 and "from 5 m" in why and "enemyDistance" in why
    # rows: point-blank and close range named
    assert "from 1 m (point-blank" in why and "from 2 m (close range)" in why
    at2 = {"ProjectileCount": 10, "_config": {"enemyDistance": 20}}
    assert models._shotgun_count(frag, at2, frag)[0] == pytest.approx(10 * _share(8.0, radius, 2.0))
    # the search's choice when no config, else the main skill's natural stand (close range for a shotgun main)
    chosen = {"ProjectileCount": 10, "_distance_choice": (6.5, "just beyond a 'further than 6m' line")}
    assert models._shotgun_count(frag, chosen, frag)[0] == pytest.approx(10 * _share(8.0, radius, 6.5))
    plain = {"ProjectileCount": 10}
    assert models._shotgun_count(frag, plain, frag)[0] == pytest.approx(
        10 * _share(8.0, radius, conditions.natural_distance(set(), "Fragmentation Rounds")))


def test_shotgun_shares_read_the_config_distance_through_gem_stat_model():
    assert {"shotgun_fragments", "shotgun_fragment_count"} <= models.CONFIG_SHARES
    shards = Skill("Galvanic Shards", group=1, attack=True)
    far = {"ProjectileCount": 8, "_config": {"enemyDistance": 50}}
    near = {"ProjectileCount": 8, "_config": {"enemyDistance": 20}}
    assert models.shotgun_fragments_share(shards, far, shards)[0] < models.shotgun_fragments_share(shards, near, shards)[0]
    assert "from 5 m" in models.shotgun_fragment_count_share(shards, far, shards)[1]
