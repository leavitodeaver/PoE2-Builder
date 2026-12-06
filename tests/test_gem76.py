"""GEM76: pure tests (no PoB engine)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, models


def _cloud_self(held=None, radius=15):
    def call(name, **kw):
        return {"sets": [{"label": "Poison Cloud", "AreaOfEffectRadius": radius}]}
    build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=None)), call=call)
    if held is not None:
        build.boss_held = held
    return SimpleNamespace(build=build, skill_spot=lambda index, name: (1, 1))


# (GEM76, the one rule; MECH143 routed it) Gas Grenade's cloud is born when its 2 s fuse expires, where the boss WAS
def test_gas_grenade_cloud_is_born_after_its_fuse_where_the_boss_was():
    me = _cloud_self()
    born, how = assumptions.Assumptions.cloud_born(me, 1, "Gas Grenade", models.GAS_GRENADE_FUSE)
    boss = {"_boss": bosses.DEFAULT, bosses.HELD_INPUT: None}
    assert born == pytest.approx(bosses.still_there(boss, 1.5, 2.0)[0], rel=1e-9)
    assert 0 < born < 1 and "born 2.00 s after" in how and "standing still x1" in how
    # no fuse (Gas Arrow's cloud forms where the arrow lands): no cut
    assert assumptions.Assumptions.cloud_born(me, 1, "Gas Arrow", 0.0) == (1.0, "")
    # a longer fuse cuts deeper; a wider cloud less
    assert assumptions.Assumptions.cloud_born(me, 1, "Gas Grenade", 4.0)[0] < born
    assert assumptions.Assumptions.cloud_born(_cloud_self(radius=40), 1, "Gas Grenade", 2.0)[0] > born
    # a boss held in place never leaves: no cut
    assert assumptions.Assumptions.cloud_born(_cloud_self((1.0, "never moves")), 1, "Gas Grenade", 2.0)[0] == 1.0
    # the early-detonation row: Detonator uses set grenades off sooner, more clouds born on him
    _, row = assumptions.Assumptions.cloud_born(me, 1, "Gas Grenade", 2.0, det_rate=0.25)
    assert "set off early" in row


def test_gas_grenade_fuse_constant_matches_pob():
    assert models.GAS_GRENADE_FUSE == 2.0  # (PoB act_str.lua ToxicGrenadePlayer Impact: base_skill_detonation_time 2000)
