"""BANK3: bank.arrival_gap(name, kind) for RAMP3 (the manager's 30 Nov rulings 2 and 4): one reading of the per-boss
arrival gap, the worst case taking the LONGEST gap for a carried bank and the SHORTEST for a built one."""

import math

import pytest

from builder.search import bank, bosses


def _real_gaps():
    return {n: e[0] for n, e in bosses.ARRIVAL.items() if e[0] is not None}


def test_a_preset_reads_its_own_gap():
    s, why = bank.arrival_gap("Atziri, the Red Queen", "carry")
    assert s == pytest.approx(bank.load_seconds() + 43.0) and "Atziri" in why
    s, _ = bank.arrival_gap("Atziri, the Red Queen", "arrival")
    assert s == pytest.approx(43.0)  # (no load: nothing is pressed during a load screen)
    s, _ = bank.arrival_gap("Atziri, the Red Queen", "build")
    assert s == pytest.approx(43.0)  # (BANK4: usable, the manager's 10:40 reversal; R78-4's lean of 0 s a row)


def test_the_worst_case_takes_each_kinds_harshest_gap():
    real = _real_gaps()
    s, why = bank.arrival_gap(bosses.WORST, "carry")
    assert s == pytest.approx(bank.load_seconds() + max(real.values())) and "LONGEST" in why
    s, why = bank.arrival_gap(None, "arrival")
    assert s == pytest.approx(min(real.values())) and "SHORTEST" in why
    s, why = bank.arrival_gap(None, "built")  # (BANK4: the shortest USABLE part: the King's 2 s again, 10:40)
    assert s == pytest.approx(min(real.values())) and "SHORTEST" in why and "King" in why


def test_player_paced_and_phase_presets():
    s, _ = bank.arrival_gap("Olroth, Origin of the Fall", "carry")
    assert s == pytest.approx(bank.load_seconds())
    s, why = bank.arrival_gap("Vessel of Kulemak", "build")
    assert math.isinf(s) and "player-paced" in why
    assert bank.arrival_gap("Atziri, the Fell Serpent", "carry")[0] == 0.0
    assert bank.arrival_gap("Atziri, the Fell Serpent", "build")[0] == 0.0


def test_it_agrees_with_fight_start_s_gaps():
    for name in bosses.ARRIVAL:
        gaps = bank.arrival_gaps({"_boss": name})
        assert bank.arrival_gap(name, "carry")[0] == pytest.approx(max(g.load + g.walk for g in gaps))


def test_a_bad_kind_is_refused():
    with pytest.raises(ValueError):
        bank.arrival_gap(None, "both")
