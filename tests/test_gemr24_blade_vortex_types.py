"""GEMR24 row 4 (RESEARCH122 Y7, an UNDERCOUNT): Blade Vortex's Electrified / Spectral blades gain 50% of their damage as
Lightning / Chaos (the 1.0 Blades set's blade_vortex_electified_blades_gain_damage_%_as_lightning /
blade_vortex_spectral_blades_gain_damage_%_as_chaos), a blade taking the Extracted Impale's type: Electrified from the
dagger implicit ("with this Weapon"), Spectral from Target: Maligaro's Workshop. Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import vortex

WEAPON = "Impales inflicted with this Weapon are Electrified"
MALIGARO = "• Impales inflicted are Spectral"


def _build(lines, off_hand=None):
    return SimpleNamespace(call=lambda what, **kw: {"lines": [{"source": s, "text": t} for s, t in lines]},
                           equipped={"Weapon 2": off_hand} if off_hand is not None else {})


DAGGER = SimpleNamespace(category="Weapon", type="Dagger")


@pytest.mark.parametrize("lines, off, e, s", [
    ([], None, 0.0, 0.0),
    ([("item:Weapon 1", WEAPON), ("item:Weapon 2", WEAPON)], DAGGER, 1.0, 0.0),
    ([("item:Weapon 1", WEAPON)], DAGGER, 0.5, 0.0),           # (dual wielding alternates hands, LOW)
    ([("item:Weapon 1", WEAPON)], None, 1.0, 0.0),             # (no weapon in the other hand)
    ([("item:Weapon 2", WEAPON)], None, 0.5, 0.0),
    ([("passive:Target: Maligaro's Workshop", MALIGARO)], None, 0.0, 1.0),
    ([("passive:Target: Maligaro's Workshop", MALIGARO), ("item:Weapon 1", WEAPON)], None, 0.0, 1.0),  # (once)
    ([("item:Weapon 1 Swap", WEAPON)], None, 0.0, 0.0),        # (a swap weapon isn't the hitting one)
])
def test_the_shares_of_each_impale_type(lines, off, e, s):
    got_e, got_s, how = vortex.blade_types(_build(lines, off))
    assert (got_e, got_s) == (pytest.approx(e), pytest.approx(s))


def test_the_gains_go_on_the_main_skill():
    main = SimpleNamespace(name="Blade Vortex")
    mods, how = vortex.blade_type_mods(_build([("item:Weapon 1", WEAPON), ("item:Weapon 2", WEAPON)], DAGGER), main)
    assert [(m["name"], m["type"], m["value"], m.get("skill")) for m in mods] == [
        ("DamageGainAsLightning", "BASE", 50.0, "Blade Vortex")]
    assert "PoB maps neither" in how
    mods, how = vortex.blade_type_mods(_build([]), main)
    assert mods == [] and "none" in how
