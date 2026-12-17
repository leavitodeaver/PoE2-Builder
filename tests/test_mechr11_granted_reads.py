"""MECHR11 row 3 (MECHR10's UNVERIFIED point, an OVERCOUNT where 2+ pressed groups ask more than the fight): the effect
readers took a pressed group's uses from conditions.skill_use_rate at the ASKED rate; the ledger's granted share
(PRESS_FIT) now reaches them through models.press_choices. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, models


def _build(choices, scales):
    return SimpleNamespace(objective=SimpleNamespace(**{models.PRESS_CHOICES: dict(choices), "press_scales": scales}))


def test_skill_use_rate_reads_the_granted_share():
    build = _build({"Spark": 2.0}, {models.PRESS_FIT + "Spark": 0.4, models.PRESS_FIT + "Other": 1.0})
    choices = models.press_choices(build)
    assert dict(choices) == {"Spark": 2.0} and choices.fits == {"Spark": 0.4}
    row = {"name": "Spark", "speed": 5.0}
    each, why, low = conditions.skill_use_rate(row, choices)
    assert each == pytest.approx(0.8) and "ledger" in why and not low
    # (a stat set's label after the name matches too; another skill, the plain dict or the switch off: the asked rate)
    assert conditions.skill_use_rate({"name": "Spark: Arc", "speed": 5.0}, choices)[0] == pytest.approx(0.8)
    assert conditions.skill_use_rate(row, dict(choices))[0] == pytest.approx(2.0)


def test_cooldown_rows_take_it_too_and_no_fit_changes_nothing(monkeypatch):
    build = _build({}, {models.PRESS_FIT + "Frost Bomb": 0.5})
    row = {"name": "Frost Bomb", "speed": 0.2, "cooldown": 5.0}
    full = conditions.skill_use_rate(row, {})[0]
    assert conditions.skill_use_rate(row, models.press_choices(build))[0] == pytest.approx(full * 0.5)
    assert models.press_choices(_build({"Spark": 1.0}, {})).fits == {}
    monkeypatch.setattr(models, "LEDGER_GRANTED_READS", False)
    assert type(models.press_choices(build)) is dict
