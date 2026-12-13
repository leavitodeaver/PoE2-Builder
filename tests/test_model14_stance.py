"""R10 MODEL14: the 1.0 Sand / Blood Stance buffs (Champion of Sarn / Theopolis, Master of the Arena; r10_models10's
STANCE note), from the entering skills' Frenzy-Charge uses. Pure."""
from __future__ import annotations

import pytest

from builder.search import r10_models10 as r

SARN = "Gain Champion of Sarn for 8 seconds when you enter a Sand Stance"
THEO = "Gain Champion of Theopolis for 8 seconds when you enter a Blood Stance"
MASTER = ("When you have both Champion of Sarn and Champion of Theopolis become a Master of the Arena for 20 seconds "
          "instead")


def _vals(mods):
    return {(m.get("line") or m.get("name")): (m.get("scale") or m.get("value")) for m in mods}


def test_entries_come_from_frenzy_uses_only():
    sand, blood, how = r.stance_entries({"Sand Scour": (1.0, 0.25, "x"), "Bloodied Blade": (2.0, 5.0, "y"),
                                         "Gladiator's Prowess": (0.5, 0.1, "z"), "Boneshatter": (3.0, 3.0, "")})
    assert sand == pytest.approx(0.35) and blood == pytest.approx(2.1)
    assert "undercount" in how
    assert r.stance_entries({})[:2] == (0.0, 0.0)


def test_a_champion_buff_alone_is_up_8_s_an_entry():
    mods, notes = r.stance_mods([SARN], 0.05, 0.0, "how")
    v = _vals(mods)
    assert v["1% increased Skill Speed"] == pytest.approx(10 * 0.4)
    assert v["1% increased Evasion Rating"] == pytest.approx(30 * 0.4)
    assert "1% increased Armour" not in v
    assert r.stance_mods([SARN, THEO], 0.0, 0.0, "none")[0] == []  # (no entries: +0, no flat rate)
    assert r.stance_mods(["Some other line"], 1.0, 1.0, "")[0] == []


def test_master_of_the_arena_cycles():
    us, ub, um, how = r.stance_uptimes(0.5, 0.25, 8.0, 8.0, 20.0)
    wait = 4.0 / 2 + 2.0 * 2.0 / (6 * 4.0)  # (E[max] of U(0, 2) and U(0, 4))
    assert um == pytest.approx(20 / (20 + wait))
    assert 0 < us < 1 - um and 0 < ub < 1 - um and us > ub
    mods = _vals(r.stance_mods([SARN, THEO, MASTER], 0.5, 0.25, "")[0])
    assert mods["BleedFaster"] == pytest.approx(10 * ub + 15 * um, rel=1e-4)
    assert mods["1% increased Armour"] == pytest.approx(30 * (ub + um), rel=1e-4)
