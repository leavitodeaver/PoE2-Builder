"""GEMR25 R2 row 2 (an UNDERCOUNT): a SIDE Ethereal Knives / Whirling Blades group's useRates row is PoB's one projectile
a use; knives.side_knives gives the knives of one use reaching the boss (knife_model's reading, from the side row), and
the Impale readers scale its hits by it. Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import knives, vortex
from builder.search import models

ROW = {"name": "Ethereal Knives", "projectileCount": 12, "HitChance": 100, "LedgerImpaleChance": 100,
       "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1, "LedgerImpaleEffect": 1, "LedgerImpaleExtract": 0,
       "LedgerImpaleExtractEach": 1, "speed": 1.0, "index": 2}


def _build(distance_units=10, rows=(ROW,)):
    groups = [{"index": 1, "enabled": True}, {"index": 2, "enabled": True, "source": None, "fullDPS": False}]

    def call(what, **kw):
        if what == "getConfig":
            return {"input": {"enemyDistance": distance_units}}
        if what == "groups":
            return {"groups": groups}
        if what == "useRates":
            return {"rates": [dict(r) for r in rows]}
        raise KeyError(what)
    return SimpleNamespace(call=call, main_group=lambda: groups[0],
                           objective=SimpleNamespace(**{models.PRESS_CHOICES: {"Ethereal Knives": 0.5}}))


@pytest.fixture
def fan(monkeypatch):
    monkeypatch.setattr(knives, "fan_angles", lambda name: {"Standard": 60.0, "Stealth": 20.0})


def test_point_blank_every_knife_lands(fan):
    k, how = knives.side_knives(_build(distance_units=1), ROW)  # (0.1 m: inside any boss's radius)
    assert k == 12.0 and "12 knives" in how


def test_far_away_fewer_land_but_never_under_one(fan):
    near = knives.side_knives(_build(distance_units=20), ROW)[0]
    far = knives.side_knives(_build(distance_units=400), ROW)[0]
    assert 1.0 <= far < near <= 12.0


def test_dual_wielding_adds_35_percent(fan):
    k = knives.side_knives(_build(distance_units=1), {**ROW, "OffHand.AverageHit": 50})[0]
    assert k == 16.0  # (floor(12 x 1.35))


def test_a_non_knife_skill_is_one():
    assert knives.side_knives(_build(), {**ROW, "name": "Dagger Stab"}) == (1.0, "")


def test_the_inflow_counts_every_knife(fan):
    rows = vortex.impale_inflow_rows(_build(distance_units=1))
    (name, uses, impales), = rows
    assert name == "Ethereal Knives" and uses == pytest.approx(0.5)
    assert impales == pytest.approx(0.5 * 12)  # (was 0.5: one knife a throw)
