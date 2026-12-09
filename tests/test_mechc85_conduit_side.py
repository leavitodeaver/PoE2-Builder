"""MECHC85 (GEM57's route): a side Lightning Conduit's row carries 1 + bolts x the boss's Shocked share hits a use, for the
charge / Glory / ailment readers. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

CONDUIT = {"name": models.LIGHTNING_CONDUIT}


def _assumptions(rows, groups, share=0.5):
    build = SimpleNamespace(groups=lambda: groups, call=lambda what, **kw: {"skills": rows}, conduit_side={})
    return SimpleNamespace(build=build, shock_set_share=lambda index, name, consumes: (share, "Shocked Ground"))


def test_side_lightning_conduit_publishes_each_groups_own_bolts(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's numbers; 1.0's: tests/test_gemb1.py, R10 GEMB1)
    groups = [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "fullDPS": True, "gems": [CONDUIT]},
              {"index": 3, "gems": [CONDUIT]}]
    rows = [{"name": models.LIGHTNING_CONDUIT, "group": 2, "levelStats": {models.CONDUIT_BOLTS_STAT: 2}},
            {"name": models.LIGHTNING_CONDUIT, "group": 3, "levelStats": {models.CONDUIT_BOLTS_STAT: 6}}]
    me = _assumptions(rows, groups)
    assumptions.Assumptions.side_lightning_conduit(me, 1, set())
    assert me.build.conduit_side[2][0] == pytest.approx(2.0) and me.build.conduit_side[3][0] == pytest.approx(4.0)
    off = _assumptions(rows, groups)
    assumptions.Assumptions.side_lightning_conduit(off, 1, {models.CONDUIT_ENTRY})
    assert off.build.conduit_side == {}


def test_the_rows_hits_a_use_take_the_bolts():
    row = {"name": models.LIGHTNING_CONDUIT, "speed": 1.0, "repeats": 2, "triggered": True}
    groups = [{"index": 2, "gems": [CONDUIT]}]

    def hits(published):
        mine = dict(row)
        me = SimpleNamespace(build=SimpleNamespace(conduit_side=published, ctx=None))
        conditions.Conditions._side_hits_a_use(me, {2: mine}, groups, {models.LIGHTNING_CONDUIT}, [], {}, 1)
        return mine
    plain, more = hits({}), hits({2: (2.0, "2 more bolts on the 50% of casts finding the boss Shocked")})
    assert plain["hitsPerUse"] == pytest.approx(2.0)
    assert more["hitsPerUse"] == pytest.approx(4.0) and "2 more bolts" in more["hitsPerUseHow"]
    assert "Repeats" in more["hitsPerUseHow"]
    assert conditions._per_use(conditions.side_hit_rows({2: more}, groups, {models.LIGHTNING_CONDUIT}, 1)[0]) == 4.0
