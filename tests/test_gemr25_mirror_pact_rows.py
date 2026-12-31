"""GEMR25 row 5: Mirror of Refraction keeps the patch note's 0 copies with the 1.0 files' 7 as a row; Dark Pact's own-Life
branch gets a current-Life row (its texts take the share of the Life you have). Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import models
from builder.search import r10_gemr1 as g
from tests.test_gemr22_pact_life import _Build, _run
from tests.test_r10_mechbc1 import _mirror_case


def test_mirror_files_row_under_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    if not rules10.on():
        pytest.skip("1.0 rules off")
    skills, spark, stats = _mirror_case()
    mods, notes = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50}, loop="test")
    assert mods == [] and notes[0]["value"] == "x1"
    basis = notes[0]["basis"]
    assert "1.0.0" in basis and "base_number_of_projectiles 7" in basis
    files_mods, files_notes = models.mirror_of_refraction_model(skills, spark, stats, {"enemyDistance": 50}, loop="test",
                                                                files=True)
    assert files_mods and files_notes[0]["value"] in basis  # the row carries the files' reading


@pytest.mark.parametrize("maximum, share, rate, recovery, want", [
    (5000.0, 0.13, 1.0, 1300.0, 5000.0),   # recovery pays each cast back: full Life
    (5000.0, 0.13, 1.0, 130.0, 1000.0),    # 130 / (1 x 0.13)
    (5000.0, 0.13, 1.0, 0.0, 0.0),         # no recovery: drained
    (5000.0, 0.13, 0.0, 0.0, 5000.0),      # no casts: untouched
])
def test_pact_current_life(maximum, share, rate, recovery, want):
    assert g.pact_current_life(maximum, share, rate, recovery) == pytest.approx(want)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_pact_self_branch_has_current_life_row(monkeypatch):
    monkeypatch.setattr(g, "PACT_LIFE", False)  # (the reading before U413; since then the row is the headline: test_fix3_pact_life.py)
    build = _Build([], pct=13.0)
    main = SimpleNamespace(name="Dark Pact", group=1)
    group = {"index": 1, "gems": [{"name": "Dark Pact", "quality": 0}]}
    mods, notes = g.pact_for(SimpleNamespace(build=build), main, group,
                             {"Life": 5000.0, "LifeRegen": 65.0, "Speed": 1.0}, minions=[])
    basis = notes[0]["basis"]
    assert "Row (current Life" in basis and "settles at 500 of your 5,000 Life" in basis
    by = {(m["name"], m["type"]): m["value"] for m in mods}
    assert by[("ChaosMin", "BASE")] == pytest.approx(650.0)  # the headline stays maximum Life


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_pact_minion_only_no_current_row():
    _, notes = _run(_Build([2000.0], pct=13.0))
    assert "Row (current Life" not in notes[0]["basis"]  # every cast on a minion (f = 1)
    assert "The Life you cast at" not in notes[0]["basis"]
