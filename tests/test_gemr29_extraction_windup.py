"""GEMR29 row 2 (MECHR26 row 30, an OVERCOUNT): a held Extraction channel (Blade Vortex, Maligaro's Extraction) pays its
1.0 channel_start wind-up (155% / 50% of the use time) at each restart after a dodge roll, at the speed WITHOUT the
dual-wield lines (channel_start_ignores_dual_wielding_attack_speed_modifiers). PoB runs the Extractions nonstop. Pure."""
from types import SimpleNamespace

import pytest

from builder.preview import vortex
from builder.search import assumptions as asm
from builder.search import r10_gemr1 as g


def test_kept_share_by_the_wind_up():
    # 2 uses/s -> 0.5 s a use; 155% -> 0.775 s a restart; 0.2 restarts/s -> 0.155 of the time
    assert g.extraction_kept("Blade Vortex", 2.0, 0.2, dual=False) == pytest.approx(1 - 0.155)
    # dual wielding: PoB's Speed holds the 30% more, the wind-up doesn't: 0.775 x 1.3
    assert g.extraction_kept("Blade Vortex", 2.0, 0.2, dual=True) == pytest.approx(1 - 0.2 * 0.775 * 1.3)
    assert g.extraction_kept("Blade Vortex", 2.0, 0.2, dual=True, ignore_dual=False) == pytest.approx(1 - 0.155)
    assert g.extraction_kept("Maligaro's Extraction", 2.0, 0.2, dual=True) == pytest.approx(1 - 0.2 * 0.25)
    assert g.extraction_kept("Cyclone", 2.0, 0.2, dual=True) == 1.0
    assert g.extraction_kept("Blade Vortex", 2.0, 0.0, dual=True) == 1.0


def _build(weapons):
    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"weapons": weapons}]}
        return {}
    return SimpleNamespace(call=call, main_group=lambda: {"index": 1})


@pytest.mark.parametrize("weapons, dual", [("alternate", True), ("both", True), ("main", False)])
def test_restarts_read_the_build_rolls_and_hands(monkeypatch, weapons, dual):
    monkeypatch.setattr(asm, "roll_rate", lambda b, t, **kw: {"rolls": 0.2, "how": "test rolls"})
    kept, how = g.extraction_restarts(_build(weapons), "Blade Vortex", 2.0)
    assert kept == pytest.approx(g.extraction_kept("Blade Vortex", 2.0, 0.2, dual))
    assert "test rolls" in how and (("a row" in how) is dual)


def test_no_rolls_no_cut(monkeypatch):
    monkeypatch.setattr(asm, "roll_rate", lambda b, t, **kw: {"rolls": 0.0, "how": ""})
    assert g.extraction_restarts(_build("alternate"), "Blade Vortex", 2.0) == (1.0, "")


@pytest.mark.parametrize("impales, cut", [(5.0, True), (0.5, False), (1.9, True)])
def test_vortex_cuts_only_where_uses_are_the_limit(monkeypatch, impales, cut):
    # 2 uses/s, kept 0.8 -> 1.6 Extractions/s: Impales 5/s (uses the limit) and 1.9/s lose blades; 0.5/s waits, no loss
    monkeypatch.setattr(vortex, "impale_inflow", lambda b: (impales, ["test"]))
    monkeypatch.setattr(vortex, "_level", lambda b: 20)
    monkeypatch.setattr(vortex, "blade_type_mods", lambda *a, **k: ([], ""))
    monkeypatch.setattr(vortex, "poisoned_blade_mods", lambda *a, **k: ([], ""))
    monkeypatch.setattr(g, "extraction_restarts", lambda b, n, s: (0.8, "test"))
    from builder.search import models
    monkeypatch.setattr(models, "at_main_share", lambda st, **kw: st)
    mods, notes = vortex.vortex_model(SimpleNamespace(), SimpleNamespace(name="Blade Vortex"), {"Speed": 2.0})
    hits = vortex.blade_hits(20)
    k = 1 + mods[0]["value"] / 100
    assert k == pytest.approx(hits * min(0.8, impales / 2.0))
    assert (k < hits * min(1.0, impales / 2.0) - 1e-9) is cut
    assert "Restarts: test" in notes[0]["basis"]
