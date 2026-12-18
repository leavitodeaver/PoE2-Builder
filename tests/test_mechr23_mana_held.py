"""MECHR23: a cooldown-paced side skill the Mana can't pay is held on its uses too, not only on its Full DPS entry
(models.PRESS_MANA_HELD folded into press_choices' fits, which conditions.skill_use_rate applies)."""
from types import SimpleNamespace

from builder.search import conditions, models


def _build(scales=None, held=None):
    b = SimpleNamespace(objective=SimpleNamespace(press_choices={}, press_scales=scales or {}))
    if held is not None:
        setattr(b, models.PRESS_MANA_HELD, held)
    return b


ROW = {"name": "Infernal Cry", "cooldown": 4.0, "speed": 2.0}


def test_cooldown_row_held_by_mana():
    choices = models.press_choices(_build(held={"Infernal Cry": 0.5}))
    each, why, low = conditions.skill_use_rate(ROW, choices)
    assert abs(each - 0.125) < 1e-9 and not low  # 0.25 a second x 0.5


def test_lower_of_ledger_and_mana():
    b = _build(scales={models.PRESS_FIT + "Infernal Cry": 0.8}, held={"Infernal Cry": 0.5})
    assert abs(models.press_fit_of(ROW, models.press_choices(b)) - 0.5) < 1e-9
    b = _build(scales={models.PRESS_FIT + "Infernal Cry": 0.4}, held={"Infernal Cry": 0.5})
    assert abs(models.press_fit_of(ROW, models.press_choices(b)) - 0.4) < 1e-9


def test_absent_or_full_no_change():
    for b in (_build(), _build(held={"Infernal Cry": 1.0}), _build(held={})):
        each, _, _ = conditions.skill_use_rate(ROW, models.press_choices(b))
        assert abs(each - 0.25) < 1e-9
