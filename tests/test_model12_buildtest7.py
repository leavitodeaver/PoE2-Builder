"""MODEL12 (BUILDTEST7 F7 / F8b, the manager 11 Dec 08:30): one use rate per skill for the Mana cap, and the charge
consumers recorded before the charge model's early return. Pure (stand-in builds)."""
import types

from builder.search import conditions, models
from builder.search.assumptions import side_mana_spend


def _build(rows, presses=None):
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Comet", "enabled": True}]}]
    groups += [{"index": r["index"], "enabled": True, "gems": [{"name": r["name"], "enabled": True}]} for r in rows]
    b = types.SimpleNamespace(
        groups=lambda: groups, main_group=lambda: groups[0],
        call=lambda what, **kw: {"rates": [dict(r) for r in rows]})
    if presses is not None:
        setattr(b, models.ITEM_PRESSES, presses)
    return b


AGONY = {"index": 2, "name": models.INEVITABLE_AGONY, "manaCost": 54.0, "cooldown": 2.67, "speed": 1 / 2.67}


def test_agony_charged_at_its_own_models_rate_not_its_cooldown():
    rate = 1 / 12.0  # (models.inevitable_agony_model: once a 12 s duration)
    spend, how = side_mana_spend(_build([AGONY], {models.INEVITABLE_AGONY: (rate, "press it as Agony ends")}))
    assert abs(spend - 54.0 * rate) < 1e-6, (spend, how)
    assert "its own model" in how


def test_agony_with_no_model_record_costs_nothing():
    # (its model pressed it 0 times this round: never the cooldown's 54 / 2.67 = 20.2 Mana a second)
    spend, _how = side_mana_spend(_build([AGONY], {}))
    assert spend == 0.0


def test_before_the_fix_agony_was_charged_at_its_cooldown_rate():
    # (the overcount BUILDTEST7 F7 found: skill_use_rate on the row alone gives the cooldown's rate)
    each, _why, _low = conditions.skill_use_rate(dict(AGONY), None)
    assert each > 0.3  # (~0.37 / s at most, vs 1 / 12 = 0.083 / s)


def test_other_rows_keep_skill_use_rate():
    wall = {"index": 3, "name": "Frost Wall", "manaCost": 10.0, "cooldown": 4.0, "speed": 0.25}
    spend, how = side_mana_spend(_build([wall], {models.INEVITABLE_AGONY: (1 / 12.0, "")}))
    expect, _why, _low = conditions.skill_use_rate(dict(wall), None)
    assert abs(spend - 10.0 * expect) < 1e-6 and "Frost Wall" in how


def test_consumers_recorded_without_a_charge_source():
    stats = {"_consumers": {"Power": {"Raise Zombie": 0.5}}, "PowerChargesMax": 3}
    conditions._charges_held("Power")([], stats)
    assert stats["_charge_wanted"]["Power"] == {"Raise Zombie": 0.5}
    build = types.SimpleNamespace(charge_wanted=stats["_charge_wanted"], charge_flow={})
    rate, how = conditions.charges_reaching(build, "Power", "Raise Zombie")
    assert rate == 0.0 and "no Power Charge source" in how and "not a consumer" not in how
