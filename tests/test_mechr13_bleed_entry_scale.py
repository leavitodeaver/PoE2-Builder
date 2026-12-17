"""(MECHR13, AUDIT100 A67-392) full_dps_entry reads 'Best Bleed DPS' at the scale Full DPS counts it at, not RAW."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import full_dps_entry


def _build(press=None, entry=None):
    stats = {"SkillDPS": [{"name": "Best Bleed DPS", "dps": 100.0, "source": "Rapid Assault"},
                          {"name": "Sword Slash", "dps": 500.0}]}
    objective = SimpleNamespace(press_scales=press or {}, entry_scales=entry or {})
    return SimpleNamespace(stats=stats, objective=objective, call=lambda *a, **k: {})


def test_pressed_bleed_source_is_read_at_the_ledger_share():
    key = models.press_key("Best Bleed DPS", "Rapid Assault")
    assert key == "Best Bleed DPS from Rapid Assault"
    assert full_dps_entry(_build({key: 0.4}), "Best Bleed DPS") == pytest.approx(40.0)


def test_entry_scale_and_press_scale_multiply_as_objective_rescaled():
    key = models.press_key("Best Bleed DPS", "Rapid Assault")
    b = _build({key: 0.5}, {"Best Bleed DPS": 0.5})
    assert full_dps_entry(b, "Best Bleed DPS") == pytest.approx(25.0)


def test_no_scale_reads_the_entry_as_before():
    assert full_dps_entry(_build(), "Best Bleed DPS") == pytest.approx(100.0)
    # another source's key leaves this one alone
    assert full_dps_entry(_build({"Best Bleed DPS from Other": 0.1}), "Best Bleed DPS") == pytest.approx(100.0)
    assert full_dps_entry(SimpleNamespace(stats={"SkillDPS": [{"name": "Best Bleed DPS", "dps": 7.0}]}),
                          "Best Bleed DPS") == pytest.approx(7.0)
