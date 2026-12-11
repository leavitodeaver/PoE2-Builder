"""TRAIN177: Charges.from_bridge fills its first 16 fields BY POSITION. model10 854c07fec declared mana_low_charges /
mana_low_below after charm_limit, so every later positional value moved two on (boss_types got perfectMainRate, a float:
test_recovery's charm triggers raised TypeError, test_models' charm charges read 0). Pin the positional run. Pure."""
import dataclasses
import inspect

from builder.search import flasks

POSITIONAL = ["flask", "life_flask", "mana_flask", "flask_gain_inc", "charm", "charm_gain_inc", "flask_duration_inc",
              "charm_duration_inc", "life_recovery_inc", "mana_recovery_inc", "charm_limit", "life_flask_blocked",
              "boss_hits", "boss_types", "perfect_skills", "perfect_main_rate"]


def test_from_bridges_positional_fields_keep_their_order():
    names = [f.name for f in dataclasses.fields(flasks.Charges)]
    assert names[:len(POSITIONAL)] == POSITIONAL
    src = inspect.getsource(flasks.Charges.from_bridge)
    call = src[src.index("return cls("):src.index("main_skill=")]  # (16 positional arguments, then keywords)
    assert 'float(data.get("perfectMainRate") or 0.0)' in call and "land, types" in call


def test_the_mana_low_charge_fields_are_keyword_only_in_practice():
    names = [f.name for f in dataclasses.fields(flasks.Charges)]
    assert names.index("mana_low_charges") >= len(POSITIONAL) and names.index("mana_low_below") >= len(POSITIONAL)
