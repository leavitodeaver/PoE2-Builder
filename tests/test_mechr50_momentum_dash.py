"""MECHR50 row 2 (REFBUILD3 row 30, an UNDERCOUNT): Momentum on Tear Through Reality read x1 ("can't be used while
moving") though its use dashes up to 10.7 m to the target. models.momentum_model now counts the dash on the uses that
dash (not the Readied ones, which slash a tear). Pure."""
from __future__ import annotations

import pytest

from builder.search import models

TTR = models.Skill("Tear Through Reality", 4)
TYPES = {"Attack", "Hit", "Area", "Melee", "Cooldown", "Chaos", "Fire", "Duration"}
STATS = {"Speed": 0.32, "MovementSpeedMod": 1.1}


def _more(mods):
    return sum(m["value"] for m in mods) if mods else 0.0


def test_a_dash_counts_on_its_dashing_uses():
    mods, notes = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0, dash=(10.7, 0.05, "5% Readied"))
    assert _more(mods) == pytest.approx(40.0 * 0.95)
    assert "Readied" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM-LOW"


def test_no_dash_standing_or_switch_off_reads_as_before():
    mods, notes = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0)
    assert mods == [] and "can't be used while moving" in notes[0]["basis"]
    mods, _ = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0, standing=True, dash=(10.7, 0.0, ""))
    assert mods == []
    mods, _ = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0, dash=(1.5, 0.0, ""))  # (under 2 m)
    assert mods == []


def test_switch_off(monkeypatch):
    monkeypatch.setattr(models, "MOMENTUM_DASH", False)
    mods, _ = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0, dash=(10.7, 0.0, ""))
    assert mods == []


def test_all_readied_gets_nothing():
    mods, notes = models.momentum_model(TTR, TYPES, ["Momentum"], STATS, 0.0, dash=(10.7, 1.0, "all Readied"))
    assert mods == [] and notes[0]["value"] == "x1.000"
