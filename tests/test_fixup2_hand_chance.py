"""(FIXUP2, an UNDERCOUNT on every Attack) PoB fills an Attack's ailment chances only per hand; Glory's Ignite / Shock
events read them (models.hand_chance). Pure: no PoB."""

from __future__ import annotations

from builder.search.models import MODEL_FIELDS, hand_chance


def test_plain_field_first_then_the_hands():
    assert hand_chance({"IgniteChanceOnHit": 40.0}, "IgniteChanceOnHit") == 40.0
    attack = {"MainHand.IgniteChanceOnHit": 93.2}  # (POE2T30310: the plain field empty)
    assert hand_chance(attack, "IgniteChanceOnHit") == 93.2
    assert hand_chance({"IgniteChanceOnHit": 0, **attack}, "IgniteChanceOnHit") == 93.2
    dual = {"MainHand.ShockChanceOnHit": 10.0, "OffHand.ShockChanceOnHit": 30.0}
    assert hand_chance(dual, "ShockChanceOnHit") == 20.0
    assert hand_chance({}, "PoisonChanceOnCrit") == 0.0


def test_the_hand_fields_are_read():
    assert {"MainHand.IgniteChanceOnHit", "OffHand.ShockChanceOnCrit", "MainHand.PoisonChanceOnHit"} <= set(MODEL_FIELDS)


def test_glory_reads_an_attacks_ignites():
    from types import SimpleNamespace

    from builder.search.models import glory_events

    stats = {"Speed": 1.0, "HitChance": 100.0, "CritChance": 0.0, "MainHand.FireHitAverage": 100.0,
             "MainHand.IgniteChanceOnHit": 50.0}
    events = glory_events(stats, SimpleNamespace(attack=True, name="Perfect Strike"))
    assert events["ignite"] > 0  # (before: 0 on every Attack)
