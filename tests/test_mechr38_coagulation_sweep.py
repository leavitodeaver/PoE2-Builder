"""MECHR38 (MECHR20's named UNDER): Coagulation's "20% more Area of Effect of Ground Surfaces you create" also reaches
the ground readers outside conditions.ground_stay: you on your own Shocked / Chilled / Ignited Ground (radius vs your
distance) and the tamed beast's ground round you."""
import math

from builder.search import conditions as c

COAG = "20% more Area of Effect of Ground Surfaces you create"


def _stats(metres, texts=(), **extra):
    return {"enemyDistance": metres, "_texts": list(texts), **extra}


def test_own_ignited_ground_reaches_farther_with_coagulation(monkeypatch):
    monkeypatch.setattr(c, "_boss_metres", lambda stats: stats["enemyDistance"])
    own = c._on_own_ground("Ignited")
    line = ["Gain 15% of Damage as Extra Fire Damage while on Ignited Ground"]
    # just outside the 2 m ground; 2 x sqrt(1.2) = 2.19 m with the notable
    metres = c.IGNITED_GROUND_RADIUS * 1.05
    monkeypatch.setattr(c, "_beast_you_join", lambda kind, got, stats: got)
    monkeypatch.setattr(c, "_ground_lines_off", lambda kind, got, stats: got)
    off = own(line, _stats(metres, _ignited_ground=(0.5, "probe")))
    on = own(line, _stats(metres, [COAG], _ignited_ground=(0.5, "probe")))
    assert off[0] == 0.0 and "outside" in off[1]
    assert on[0] and abs(on[2] - 0.5) < 1e-9


def test_own_shocked_ground_radii_take_the_factor(monkeypatch):
    monkeypatch.setattr(c, "_boss_metres", lambda stats: stats["enemyDistance"])
    line = [t for t in ["Gain 15% of Damage as Extra Lightning Damage while on Shocked Ground"]]
    base = {"_shocked_ground": (0.6, "probe"), "_sg_radii": [(0.6, 2.0)]}
    off = c._on_own_shocked_ground(line, _stats(2.1, **base))
    on = c._on_own_shocked_ground(line, _stats(2.1, [COAG], **base))
    assert off[0] == 0.0 and on[0] and abs(on[2] - 0.6) < 1e-9


def test_beast_ground_round_you_widens(monkeypatch):
    monkeypatch.setattr(c, "_boss_metres", lambda stats: stats["enemyDistance"])
    monkeypatch.setattr(c, "beast_ground_share", lambda stats, grounds, kind: (1.0, "probe"))
    ground = [{"type": "Shocked", "radius": 2.0, "reach": None, "beast": "probe", "label": "ground"}]
    assert c.beast_ground_you(_stats(2.1), ground, "Shocked")[0] == 0.0
    assert c.beast_ground_you(_stats(2.1, [COAG]), ground, "Shocked")[0] == 1.0
    assert abs(c.ground_surface_scale({"_texts": [COAG]}) - math.sqrt(1.2)) < 1e-12
