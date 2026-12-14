"""R10 MAP4 pass 15 (the manager 13 Dec 08:13, the clear-score gaps ruled in scope): Objective.clear_damage reads the
added damage, uptime_factor and life_factor as dps() does, and a map monster's Low Life weight is its own, by the size
of the build's hits (packs.low_life_damage_share: a one-shot deals nothing on Low Life). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, objective, packs, recovery

MAPPING = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}


def test_small_hits_read_the_smooth_share_and_a_one_shot_reads_none():
    assert packs.low_life_damage_share(0.0) == pytest.approx(0.35)
    assert packs.low_life_damage_share(1e-4) == pytest.approx(0.35)
    assert packs.low_life_damage_share(0.01) == pytest.approx(0.35, abs=0.01)
    assert packs.low_life_damage_share(1.0) == 0.0 and packs.low_life_damage_share(5.0) == 0.0
    # (two hits of 60%: the first lands at full Life, the second at 40% (> 35%): none on Low Life)
    assert packs.low_life_damage_share(0.6) == 0.0
    # (hits of 30%: the third lands at 40%, the fourth at 10% and deals only the 10% left: 0.1 of 1.0)
    assert packs.low_life_damage_share(0.3) == pytest.approx(0.1)
    # (with a cull at 20%: the hit landing at 40% takes it to 10%, culled; nothing landed on Low Life)
    assert packs.low_life_damage_share(0.3, cull=0.2) == 0.0
    assert packs.low_life_damage_share(1e-4, cull=0.2) == pytest.approx(0.15 / 0.8)


def _build(stats, average):
    return SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=None)),
                           stats={"CullMultiplier": 1.0, "AverageDamage": average, "CombinedDPS": average},
                           boss_stats=dict(stats))


def test_a_map_monsters_low_life_is_read_by_the_hit_size(monkeypatch):
    monkeypatch.setattr(packs, "MAP_ENEMY", True)
    build = _build(MAPPING, 1.0)
    life = packs.monster_life(80, MAPPING)
    if life <= 0:
        pytest.skip("no PoB life table")
    small, how = inner.low_life_share(build)
    assert small == pytest.approx(0.35, abs=0.01) and "a map monster" in how and "lands on Low Life" in how
    one_shot, how = inner.low_life_share(_build(MAPPING, life * 2))
    assert one_shot == 0.0 and "kills from above 35%" in how
    # (a boss request is unchanged: the smooth share, no hit reading)
    boss, how = inner.low_life_share(SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=None)),
                                                     stats={"CullMultiplier": 1.0, "AverageDamage": 1e9},
                                                     boss_stats={}))
    assert boss > 0.2 and "lands on Low Life" not in how


def test_the_clear_reads_added_damage_uptime_and_the_low_life_weight():
    obj = objective.Objective.__new__(objective.Objective)
    obj.base_full, obj.extra, obj.whole_scales = False, False, {}
    obj.life_factor, obj.uptime_factor, obj.added_dps = 1.0, 1.0, 0.0
    obj.main_entry_scale = lambda: 1.0
    stats = {"CombinedDPS": 1000.0}
    base = obj.clear_damage(stats)
    assert base == pytest.approx(1000.0)
    obj.added_dps = 200.0
    assert obj.clear_damage(stats) == pytest.approx(1200.0)
    assert obj.clear_damage({**stats, objective.ADDED_FIELD: 50.0}) == pytest.approx(1050.0)
    obj.life_factor, obj.uptime_factor = 0.8, 0.5
    assert obj.clear_damage(stats) == pytest.approx(1200.0 * 0.4)
