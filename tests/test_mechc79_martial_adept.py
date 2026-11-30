"""MECHC79: Martial Adept's "-0.2 seconds to current Energy Shield Recharge delay per Combo expended when using Skills"
(models.COMBO_ES_DELAY's note): the delay counts down 1 + 0.2 E s a second, E the Combo expended a second."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.assumptions import Assumptions

LINE = "-0.2 seconds to current Energy Shield Recharge delay per Combo expended when using Skills"


def test_the_line_gives_faster_start_from_the_combo_spent():
    mods, notes = models.combo_es_delay([LINE], 2.5, "Ice Strike")
    assert mods == [models.raw_mod("EnergyShieldRechargeFaster", "INC", 50.0)]
    assert notes[0]["entry"] == models.COMBO_ES_ENTRY and "1.50 s a second" in notes[0]["basis"]


def test_no_combo_spent_no_line_or_forbidden():
    assert models.combo_es_delay([LINE], 0.0, "")[0] == []
    assert models.combo_es_delay(["+0.2 seconds to something"], 3.0, "") == ([], [])
    assert models.combo_es_delay([LINE], 3.0, "", forbidden={models.COMBO_ES_ENTRY})[1][0]["value"] == "not counted"


def test_the_product_row_with_the_builds_own_faster_start():
    note = models.combo_es_delay([LINE], 2.5, "x", faster=100.0)[1][0]
    assert "product: 100%" in note["basis"]  # (1 + 1.0) x (1 + 0.5) - 1 - 1.0 = 1.0


def test_the_assumption_reads_combo_spends_outside_finality(monkeypatch):
    monkeypatch.setattr(assumptions, "combo_spends", lambda build: ([(0.5, 10.0, "Falling Thunder")], ["FT"]))
    monkeypatch.setattr(assumptions, "finality_share_of", lambda build: (0.2, "Finality"))
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[])))
    mods, notes = a.combo_es_delay([LINE])
    assert mods[0]["value"] == pytest.approx(100 * 0.2 * 5.0 * 0.8)
