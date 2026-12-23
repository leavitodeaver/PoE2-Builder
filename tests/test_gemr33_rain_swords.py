"""GEMR33 (MECHPLAN1 row 3, the blade-count stats): Rain of Steel's swords a use are PoB's own projectile count (1.0:
base_number_of_projectiles 15, +0.2 a quality, the ProjectileNumber type), not the preview's 18; its Blades' limit is
+5 (1.0 TriggeredBladePillarPlayerHighLimit: 15), not +10."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import buried, rain
from builder.search import bosses, live_stats, models


def test_sword_count_reads_pobs_projectile_count_else_the_1_0_base():
    assert rain.SWORDS == 15
    assert rain.sword_count({"ProjectileCount": 19}) == 19  # (quality 20: 15 + 4)
    assert rain.sword_count({"projectileCount": 21.0}) == 21  # (a useRates row)
    assert rain.sword_count({}) == 15 and rain.sword_count(None) == 15 and rain.sword_count({"ProjectileCount": 0}) == 15
    # the swords on the boss scale with the count (the same disc of the storm)
    assert rain.swords_on_boss(0.5, 19) == pytest.approx(rain.swords_on_boss(0.5, 18) * 19 / 18)
    assert rain.in_storm(10.0, 19) == 19  # (a boss wider than the storm: every sword)


def test_main_rain_of_steel_scales_with_its_own_projectile_count(monkeypatch):
    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.5, ""))
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.5 * s["Speed"], "test"))  # (its own swords' stuns)
    main = SimpleNamespace(name="Rain of Steel")
    base = {"_boss_power": (20, ""), "Speed": 0.6, "AverageHit": 1000.0, "HitChance": 100.0}
    mods15, notes15, _ = rain.rain_model(SimpleNamespace(), main, base)
    mods19, notes19, _ = rain.rain_model(SimpleNamespace(), main, {**base, "ProjectileCount": 19})
    f15, f19 = 1 + mods15[0]["value"] / 100, 1 + mods19[0]["value"] / 100
    assert f15 == pytest.approx(rain.swords_on_boss(0.5, 15), rel=1e-3) and f19 == pytest.approx(rain.swords_on_boss(0.5, 19), rel=1e-3)
    assert f19 / f15 == pytest.approx(19 / 15, rel=1e-3) and "of its 19 swords" in notes19[0]["basis"]
    # the preview's 18 at quality 0 was x1.2 over the 1.0 base
    assert rain.swords_on_boss(0.5, 18) / f15 == pytest.approx(1.2, rel=1e-3)


def test_side_rain_of_steel_reads_its_groups_projectile_count(monkeypatch):
    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.5, ""))
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.1, "test"))
    import builder.preview.duplicity as dup

    monkeypatch.setattr(dup, "_group", lambda build, name: {"index": 3} if name == "Rain of Steel" else None)
    row = {"name": "Rain of Steel", "speed": 0.6, "AverageHit": 500.0, "HitChance": 100.0, "projectileCount": 17}
    build = SimpleNamespace(call=lambda *a, **k: {"rates": [row]})
    stats = {"_boss_power": (20, ""), "AverageHit": 1000.0, "HitChance": 100.0}
    _, notes, dps = rain.rain_model(build, SimpleNamespace(name="Boneshatter"), stats)
    uses = rain.gated_uses(0.1, 20, 0.6)
    assert dps == pytest.approx(uses * rain.swords_on_boss(0.5, 17) * 500.0)
    # the Blades it leaves: a Blade a sword, from the same count (buried._rain_swords)
    assert buried._rain_swords(build, SimpleNamespace(name="Boneshatter"), stats) == 17
    assert buried._rain_swords(None, SimpleNamespace(name="Boneshatter"), stats) == 15
    assert buried._rain_swords(None, SimpleNamespace(name="Rain of Steel"), {"ProjectileCount": 19}) == 19


def test_rain_blades_raise_the_limit_by_5_not_10(monkeypatch):
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (0.0, "", {}))
    monkeypatch.setattr(buried, "_rain_uses", lambda build, main, stats: (0.1, "test"))
    monkeypatch.setattr(buried, "_boss_radius", lambda stats: 0.4)
    out = buried.blade_supply(None, SimpleNamespace(name="Boneshatter"), {})
    base = live_stats.blade_limit()  # (REL11: the live build's: 10 in 1.0.0, 12 from 1.0.1)
    assert out.limit == base + 5 and (base == buried.BLADE_LIMIT == 10 or live_stats.since_1_0_1())
    assert out.rate == pytest.approx(0.1 * rain.in_storm(0.4 + buried.NEAR_YOU, 15))


def test_main_rain_glory_from_its_own_and_other_skills_heavy_stuns():
    """(GEMR33 item 3) Every Heavy Stun of the boss feeds Glory: the uses are the largest u <= speed with
    u = H(u) x 200% Power / 40, H(u) its own swords' stuns at u x swords on the boss + the other skills'."""
    stats = {"Speed": 0.6}
    # own 0.1 Heavy Stuns a sword hit, 2 swords on the boss: 0.2 u own; others 0.15 a second; 20 Power: 1 use a stun
    h = lambda s: 0.1 * s["Speed"] + 0.15  # (Speed: PoB's one sword a use, scaled to u x 2)
    u, stuns = rain.main_uses(stats, 0.6, 2.0, 20.0, rate=h)
    assert u == pytest.approx(0.15 / (1 - 0.2), rel=1e-6) and stuns == pytest.approx(u)  # (u = 0.2 u + 0.15)
    # its own alone can't keep it going (0.2 < 1): with no other source the Glory runs out
    assert rain.main_uses(stats, 0.6, 2.0, 20.0, rate=lambda s: 0.1 * s["Speed"])[0] == pytest.approx(0.0, abs=1e-6)
    # enough Heavy Stuns: capped at its own speed
    assert rain.main_uses(stats, 0.6, 2.0, 20.0, rate=lambda s: 5.0)[0] == pytest.approx(0.6)
    assert rain.main_uses(stats, 0.6, 2.0, 0.0, rate=lambda s: 5.0) == (0.0, 0.0)
