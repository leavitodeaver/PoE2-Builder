"""(FIXUP4 row 1) readers for the 1.0 stats of Rending Apex (final_strike_apply_X_armour_break_on_hit: "Final Strikes of
Supported Skills Break {0} Armour on Hit") and Shattering Parry (apply_X_armour_break_to_targets_when_applying_parry_
with_supported_skills: "Supported skills Break {0} Armour when inflicting Parried"). Before, nothing read either (an
UNDERCOUNT); the bridge now reads them at the supported skill's level (c5a3cbe37). Pure: no PoB."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from builder.search import conditions as c


def _sets(**speeds):
    return [{"label": k.replace("_", " "), "Speed": v, "TotalDPS": 100.0} for k, v in speeds.items()]


def test_rending_apex_flat_break_a_final_strike_hit_once_a_combo():
    # Ice Strike: Normal, Normal, Third (one hit); 2 uses/s each step -> a combo of 1.5 s
    rate, how = c.final_strike_flat_break("Ice Strike", 2459, _sets(Normal_Strikes=2.0, Third_Strike=2.0))
    assert abs(rate - 2459 / 1.5) < 1e-6 and "2,459 Armour a hit" in how
    # Shred's Final Strike lands 2 hits (COMBO_STRIKES)
    shred = _sets(Normal_Strikes=2.0, Fast_Strikes=4.0, Final_Strike=2.0)
    rate, _ = c.final_strike_flat_break("Shred", 100, shred)
    assert abs(rate - 100 * 2 / (0.5 + 0.5 + 0.75 + 0.5)) < 1e-6
    assert c.final_strike_flat_break("Boneshatter", 100, shred) == (0.0, "")  # (not a combo skill)
    assert c.final_strike_flat_break("Ice Strike", 0, shred) == (0.0, "")


def test_shattering_parry_line_is_rated_at_the_parry_plans_parries():
    line = c.PARRY_BREAK_LINE_10.format("5361")
    assert c.PARRIED_BREAK.search(line.lower())
    stats = {"_parry_plan": SimpleNamespace(parries=0.25), "Speed": 1.0}
    got = c._armour_break_source(line, stats)
    assert got is not None and abs(got[0] - 5361 * 0.25) < 1e-6
    no_parry = c._armour_break_source(line, {"Speed": 1.0})
    assert no_parry is not None and no_parry[0] == 0.0


def test_armour_broken_adds_the_parry_break():
    stats = {"_parry_break": (1000.0, "Shattering Parry: x"), "_enemy_armour": 1000.0}
    up, how = c._armour_broken([], stats)
    assert "Shattering Parry" in how


def test_the_evidence_asks_for_both_stats_and_guards_a_text_line():
    src = Path(c.__file__).read_text(encoding="utf-8")
    assert "FINAL_BREAK_FLAT_10, PARRY_BREAK_10,  # (FIXUP4)" in src
    assert 'or stats.get("_parry_break")  # (FIXUP4' in src
    assert 'if not str(line.get("source") or "").startswith("gem:")' in src
