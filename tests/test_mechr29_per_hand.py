"""MECHR29 row 1: readers of a top-level <Type>HitAverage / CritAverage that read 0 for an ATTACK (PoB keeps an Attack's
per-type averages per hand only, CalcOffence 2543-2600 / 4720-4760: combineStat never lifts them). Each now reads the
hands (models.typed_averages) where the top level is empty; a spell's top level stands. Pure: no engine."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, models


def _hands(stats: dict, hand: str = "MainHand") -> dict:
    """`stats` as PoB gives them for an Attack: the per-type averages moved to the hand."""
    out = {}
    for k, v in stats.items():
        out[f"{hand}.{k}" if k.endswith(("HitAverage", "CritAverage")) else k] = v
    return out


def test_unbound_fury_reads_an_attacks_hands(monkeypatch):
    # (an OVERCOUNT before: total 0, so each chance came out by the 1.5 lift alone)
    monkeypatch.delenv("POE2_RULES", raising=False)
    on = {"Speed": 4.0, "HitChance": 100.0, "ShockChancePerHit": 75.0, "ChillChanceOnHit": 0.0,
          "LightningHitAverage": 150.0, "PhysicalHitAverage": 50.0}
    spell = models.unbound_uptime(on, 9.9, True)[0]
    attack = models.unbound_uptime(_hands(on), 9.9, True)[0]
    assert attack == pytest.approx(spell)
    fury = 4.0 * 0.75 * (150 / 1.5) / 200
    assert attack == pytest.approx(9.9 / (9.9 + 100 / fury))
    # no Lightning in the hit (hands): no Shock once the buff is down
    assert models.unbound_uptime(_hands({**on, "LightningHitAverage": 0.0}), 9.9, True)[0] == 0
    # the condition's what-if fields carry the hands
    unbound = next(c for c in conditions.CONDITIONS if c.var == "Unbound")
    assert "MainHand.LightningHitAverage" in unbound.fields


def test_bloodhound_fill_without_the_bar_field_reads_an_attacks_hands():
    # (an UNDERCOUNT before on its old path: weight 0, "not counted")
    s = {"BleedDPS": 10_000.0, "HeavyStunBuildupAvg": 2.0, "CritChance": 0.0, "PhysicalHitAverage": 1_000.0,
         "HeavyStunHitMult": 1.0, "Speed": 2.0, "HitChance": 100.0}
    spell = models.bloodhound_fill(s)[0]
    assert spell > 0 and models.bloodhound_fill(_hands(s))[0] == pytest.approx(spell)


def test_font_of_blood_reads_an_attack_totems_hands():
    # (an UNDERCOUNT before: the totem's Physical hit read 0, no Leech)
    row = {"speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 5000.0}
    assert models.font_leech(_hands(row), 12.0, 0.5)[0] == pytest.approx(models.font_leech(row, 12.0, 0.5)[0])
    assert models.font_leech(_hands(row), 12.0, 0.5)[0] == pytest.approx(300.0)


def test_haemorrhage_rupture_keeps_its_limit_on_the_hands():
    # (an OVERCOUNT before: Physical 0 dropped the strikes' limit, so the headline was uncapped)
    from builder.preview.rupture import LIMIT, rupture_model

    got = {"Speed": 2.0, "HitChance": 100.0, "BleedDPS": 10.0, "BleedDuration": 5.0, "BleedChancePerHit": 100.0,
           "MainHand.PhysicalHitAverage": 1.0}
    build = SimpleNamespace(call=lambda name, **kw: got)
    mods, notes = rupture_model(build, SimpleNamespace(name="Haemorrhage"))
    capped = 2 * LIMIT  # (hits x limit x the hand's Physical 1.0, under 10 x (2 x 5 - 1) = 90)
    assert mods and mods[0]["scale"] == pytest.approx(100 * capped / 10.0, rel=1e-3)


def test_chill_effect_fallback_reads_an_attacks_hands():
    s = {"EnemyAilmentThreshold": 1000.0, "ChillEffectMod": 1.0, "ColdHitAverage": 300.0, "ColdCritAverage": 600.0}
    assert conditions.chill_effect(_hands(s)) == conditions.chill_effect(s)
    assert conditions.chill_effect(_hands(s))[0] == pytest.approx(30.0)
