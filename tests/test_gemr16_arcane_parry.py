"""GEMR16: Arcane Parry's Arcane Wave at the build's parries (r10_gemr1.arcane_wave_model)."""
from builder.search import r10_gemr1 as g


def test_wave_rate_first_parry_after_full_imbue():
    # a parry every 5 s, imbue 4 s: every parry sends a wave
    assert abs(g.arcane_wave_rate(0.2)[0] - 0.2) < 1e-9
    # a parry every 3 s, imbue 4 s: a wave every 6 s
    assert abs(g.arcane_wave_rate(1 / 3)[0] - 1 / 6) < 1e-9
    # +100% Cooldown Recovery halves the imbue: a parry every 3 s sends a wave each time
    waves, imbue = g.arcane_wave_rate(1 / 3, 2.0)
    assert abs(imbue - 2.0) < 1e-9 and abs(waves - 1 / 3) < 1e-9
    assert g.arcane_wave_rate(0.0)[0] == 0.0


def test_no_parry_cuts_the_whole_entry_and_says_so():
    cuts, mods, notes = g.arcane_wave_model(0.0, 1.0, 1.0, 339.3, 11.0, 4.0, "")
    assert abs(cuts[g.ARCANE_WAVE] - 339.3) < 1e-9 and mods == []
    assert "no Parry skill" in notes[0]["basis"] and "never fires" in notes[0]["play"]


def test_parries_keep_their_share_and_leech_uptime():
    cuts, mods, notes = g.arcane_wave_model(0.2, 1.0, 1.0, 300.0, 11.0, 4.0, "plan")
    assert abs(cuts[g.ARCANE_WAVE] - 240.0) < 1e-9  # 0.2 waves/s of PoB's 1/s kept
    assert len(mods) == 1 and abs(mods[0]["scale"] - 11.0 * 0.8) < 1e-6  # 4 s x 0.2/s = 80% up
    assert "PhysicalDamageManaLeech" not in mods[0]["line"] and "Mana" in mods[0]["line"]
