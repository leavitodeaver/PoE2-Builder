"""GEMR21 (17 Dec): Calculated Traps' traps go off only when a Detonator goes off (r10_gemr1.calculated_traps_for), pure."""
from types import SimpleNamespace

import pytest

from tests.test_gemr20_chain_reaction import _build


def test_calculated_traps_factor():
    from builder.search import r10_gemr1 as g
    assert g.calculated_traps_factor(0.5, 0.0, 5) == 0.0  # (no Detonator: never set off; no flat rate)
    assert g.calculated_traps_factor(0.5, 0.2, 5) == 1.0  # (a detonation every 5 s sets off up to 5 lying traps)
    assert g.calculated_traps_factor(2.0, 0.2, 5) == pytest.approx(0.5)  # (5 a detonation at 0.2/s: 1 of 2 throws)
    assert g.calculated_traps_factor(0.0, 0.0, 5) == 1.0


def test_calculated_traps_for(monkeypatch):
    from builder import rules10
    from builder.preview import infiltrator
    from builder.search import models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "at_main_share", lambda st: st)
    main = SimpleNamespace(name="Fire Trap", group=1)
    trap = {"index": 1, "enabled": True, "skills": [{"name": "Fire Trap"}],
            "gems": [{"name": "Fire Trap"}, {"name": g.CALCULATED_TRAPS, "enabled": True}]}
    build = _build([trap], [], ["ThrowsTrap", "Attack"])
    asm = SimpleNamespace(build=build)
    stats = {"Speed": 0.5}
    # no Detonator: x0
    monkeypatch.setattr(infiltrator, "_detonators", lambda b, m: (0.0, 0.0, []))
    mods, notes = g.calculated_traps_for(asm, main, trap, stats)
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(-100.0) and mods[0]["hit_cut"] == 0.0
    assert notes[0]["value"] == "x0.000" and "(none)" in notes[0]["basis"] and "Without a Detonator x0" in notes[0]["play"]
    # Detonate at 0.05/s sets off 5 x 0.05 = 0.25 of 0.5 throws a second: x0.5; at 0.2/s every throw: no mod
    monkeypatch.setattr(infiltrator, "_detonators", lambda b, m: (0.05, 0.3, ["Detonate 0.05/s (a Detonator)",
                                                                           "Fireball 0.30/s (a Detonator by Leave No Trace)"]))
    mods, notes = g.calculated_traps_for(asm, main, trap, stats)
    assert mods[0]["value"] == pytest.approx(-50.0) and notes[0]["value"] == "x0.500"
    assert "Detonate 0.05/s" in notes[0]["basis"] and "Fireball" not in notes[0]["basis"]
    monkeypatch.setattr(infiltrator, "_detonators", lambda b, m: (0.2, 0.0, ["Detonate 0.20/s (a Detonator)"]))
    mods, notes = g.calculated_traps_for(asm, main, trap, stats)
    assert mods == [] and notes[0]["value"] == "x1.000"
    # no support, forbidden, rules off, not a trap: nothing
    assert g.calculated_traps_for(asm, main, {**trap, "gems": [{"name": "Fire Trap"}]}, stats) == ([], [])
    assert g.calculated_traps_for(asm, main, trap, stats, forbidden={g.CALCULATED_TRAPS_ENTRY}) == ([], [])
    other = SimpleNamespace(build=SimpleNamespace(**{**vars(build), "ctx": SimpleNamespace(
        gems={"Viper Strike": {"skillTypes": ["Attack"]}})}))
    assert g.calculated_traps_for(other, SimpleNamespace(name="Viper Strike", group=1), trap, stats) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.calculated_traps_for(asm, main, trap, stats) == ([], [])
