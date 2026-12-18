"""GEMR25 row 3 (an UNDERCOUNT before): Blade Vortex's Spectral blades from a side Ethereal Knives used from Stealth
(its Stealth set: "Does not Hit, but Impales targets as though Hitting"; "Impales inflicted are Spectral"). The build's
Stealth entries a second, each spent on the knives' next use, at most all their uses; the share is those uses' Impales
over every Impale a second. Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import vortex
from builder.search import r10_gemr1

MALIGARO = "Impales inflicted are Spectral"


def _build(lines=()):
    return SimpleNamespace(call=lambda what, **kw: {"lines": [{"source": s, "text": t} for s, t in lines]},
                           equipped={})


@pytest.fixture
def flows(monkeypatch):
    def set_(rows, entries):
        monkeypatch.setattr(vortex, "impale_inflow_rows", lambda build: rows)
        monkeypatch.setattr(r10_gemr1, "stealth_entries_all",
                            lambda build, stats: (entries, [f"Shroud {entries:.3f}/s"] if entries else []))
    return set_


def test_entries_below_the_knives_uses(flows):
    flows([("Ethereal Knives", 0.5, 6.0), ("Dagger Stab", 0.5, 0.3)], 0.1)
    share, how = vortex.knives_stealth_share(_build(), {})
    assert share == pytest.approx(0.1 / 0.5 * 6.0 / 6.3)
    assert "Shroud" in how and "MEDIUM-LOW" in how


def test_entries_cap_at_every_use(flows):
    flows([("Ethereal Knives", 0.2, 2.4)], 1.0)
    assert vortex.knives_stealth_share(_build(), {})[0] == pytest.approx(1.0)


def test_no_entries_or_no_knives_is_zero(flows):
    flows([("Ethereal Knives", 0.5, 6.0)], 0.0)
    assert vortex.knives_stealth_share(_build(), {})[0] == 0.0
    flows([("Dagger Stab", 0.5, 0.3)], 0.5)
    assert vortex.knives_stealth_share(_build(), {})[0] == 0.0


def test_blade_types_takes_the_share_with_stats(flows):
    flows([("Ethereal Knives", 0.5, 6.0), ("Dagger Stab", 0.5, 0.3)], 0.1)
    e, s, how = vortex.blade_types(_build(), {})
    assert e == 0.0 and s == pytest.approx(0.1 / 0.5 * 6.0 / 6.3) and "Ethereal Knives from Stealth" in how
    assert vortex.blade_types(_build())[1] == 0.0  # (no stats: as before)


def test_a_spectral_line_already_makes_every_impale_spectral(flows):
    flows([("Ethereal Knives", 0.5, 6.0)], 0.1)
    e, s, how = vortex.blade_types(_build([("passive:Target: Maligaro's Workshop", MALIGARO)]), {})
    assert s == 1.0 and "Ethereal Knives" not in how


def test_the_chaos_gain_scales_with_the_share(flows):
    flows([("Ethereal Knives", 0.5, 6.0), ("Dagger Stab", 0.5, 6.0)], 0.5)
    mods, how = vortex.blade_type_mods(_build(), SimpleNamespace(name="Blade Vortex"), {})
    gain = next(m for m in mods if m["name"] == "DamageGainAsChaos")
    assert gain["value"] == pytest.approx(25.0)  # (50% x half the Impales)
