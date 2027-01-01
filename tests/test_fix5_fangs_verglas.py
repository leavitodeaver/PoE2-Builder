"""(FIX5, U446) The Ice Crystals that Fangs of Agnar's own Slam destroys feed Verglas."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search import r10_gemr1 as g
from builder.search.models import Skill

SETS = [{"label": "Slam", "AreaOfEffectRadius": 50}, {"label": "Crystal", "AreaOfEffectRadius": 50}, {"label": "Swing", "AreaOfEffectRadius": 25}]


def test_the_slams_crystals_of_the_past_six_seconds_count():
    got = g.fangs_shatter(0.5, SETS, 0.0, 0.3, 12714.0, "its own uses")
    name, rate, life, how, wall, broken = got
    assert name == "Fangs of Agnar" and life == 12714.0 and not wall
    assert broken == 2 * g.fangs_crystals(10, 5.0, 1e9, 1.9) and 10 <= broken <= 20
    assert rate == pytest.approx((0.5 * 6 - 0.5) / 6)  # 3 uses in 6 s, the one under way not
    mods, notes = models.verglas_model(Skill("Fangs of Agnar", 1), ["Verglas"], 0.0, 0.0, "", "", 0.0, 0.0, "", others=(got,))
    assert mods[0]["value"] == pytest.approx(2.5 * broken * 12714 / 2000, rel=0.02)
    assert "half as many crystals a wall" in notes[0]["basis"]


def test_no_use_no_life_or_the_switch_off_gives_nothing(monkeypatch):
    assert g.fangs_shatter(0.0, SETS, 0.0, 0.3, 12714.0, "") is None
    assert g.fangs_shatter(0.5, SETS, 0.0, 0.3, 0.0, "") is None
    assert g.fangs_shatter(1 / 20, SETS, 0.0, 0.3, 12714.0, "")[1] == 0.0  # a use every 20 s finds no earlier one
    assert g.fangs_shatter(1 / 20, SETS, 0.0, 0.3, 12714.0, "", own=False)[1] == pytest.approx(0.05)  # a side skill's: random in time
    monkeypatch.setattr(g, "FANGS_VERGLAS", False)
    assert g.fangs_shatter(0.5, SETS, 0.0, 0.3, 12714.0, "") is None


def test_the_reader_asks_the_main_skill_and_the_side_groups(monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions, bosses

    monkeypatch.setenv("POE2_RULES", "1.0")
    answers = {"useRates": {"rates": [{"index": 1, "name": "Fangs of Agnar", "iceCrystalLife": 25428.0}]}, "stats": {"Speed": 0.5},
               "setRates": {"sets": SETS}, "activeSkills": {"skills": [{"name": "Fangs of Agnar", "group": 1, "supportStats": {}}]}}
    build = SimpleNamespace(call=lambda what, **_: answers[what], main_group=lambda: {"index": 1, "mainActiveSkill": 1})
    monkeypatch.setattr(assumptions, "main_time_share", lambda *a, **k: 1.0)
    monkeypatch.setattr(bosses, "hit_radius", lambda *a, **k: (0.3, "test"))
    reader = assumptions.Assumptions.__new__(assumptions.Assumptions)
    reader.build = build
    monkeypatch.setattr(assumptions.Assumptions, "_side_rows", lambda self, at, pick, fired: [])
    got = reader.fangs_crystals(Skill("Fangs of Agnar", 1), 1, {})
    assert len(got) == 1 and got[0][2] == 25428.0  # (Glacier's doubled Life comes with Path of Building's number)
    side = [({"index": 2, "name": "Fangs of Agnar", "iceCrystalLife": 12714.0}, 0.1, "pressed")]
    monkeypatch.setattr(assumptions.Assumptions, "_side_rows", lambda self, at, pick, fired: side)
    got = reader.fangs_crystals(Skill("Cyclone", 1), 1, {})
    assert [x[1] for x in got] == [pytest.approx(0.1)]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert reader.fangs_crystals(Skill("Fangs of Agnar", 1), 1, {}) == []
