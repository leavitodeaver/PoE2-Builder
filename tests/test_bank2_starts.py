"""BANK2 (the manager's 30 Nov rulings 1-4): start values read against each boss's own arrival gap: Spell Totem's
totems from banked charges (AUDIT47 A47-4), Behead's 20 s row (AUDIT45 A45-42), Demon Form entered in the gap (A47-15)."""
import pytest

from builder.search import models as M, recovery as R

KING = {"_boss": "The King in the Mists"}


def totem_stats(**more):
    return {"_fight_on": 10.0, "PowerCharges": 3.0, "PowerChargesMax": 3.0, "PowerChargesDuration": 15.0, **more}


def test_spell_totem_start_places_totems_from_banked_charges():
    add, how = M.spell_totem_start(totem_stats(**KING), 2, 0.5, 8.0)
    assert add == pytest.approx(1 * 8.0 / 10.0) and "1 totem(s)" in how  # 3 Power kept over the King's 7 s
    # the worst case's harshest gap (the Raven's 49 s) is past the 15 s duration: nothing left, no totem
    assert M.spell_totem_start(totem_stats(), 2, 0.5, 8.0)[0] == 0.0
    # already at the allowed count, or no fight length: nothing added
    assert M.spell_totem_start(totem_stats(**KING), 1, 1.0, 8.0)[0] == 0.0
    assert M.spell_totem_start(totem_stats(_fight_on=0.0, **KING), 2, 0.5, 8.0)[0] == 0.0
    # 6 banked charges place 2 (at most the allowed - the steady count is added)
    six = totem_stats(EnduranceCharges=3.0, EnduranceChargesMax=3.0, EnduranceChargesDuration=15.0, **KING)
    assert M.spell_totem_start(six, 3, 0.5, 8.0)[0] == pytest.approx(2 * 8.0 / 10.0)


def test_behead_row_reads_the_per_boss_gaps():
    row = M.behead_carried_row()
    assert "The King in the Mists 13 s" in row and "The Raven Trickster" in row.split("gone before")[1]


def test_demon_form_start():
    assert R.demon_form_start(5000, 100, 30, 10, 2.0)[0] == 2.0
    assert R.demon_form_start(5000, 100, 30, 10, 17.0)[0] == 10.0  # capped at 10
    assert R.demon_form_start(300, 0, 30, 10, 17.0)[0] == 0.0  # reverts at 1 Life before the boss
    assert R.demon_form_start(5000, 100, 30, 10, 0.0)[0] == 0.0


def test_ancestral_warrior_totem_start_reads_its_banked_endurance_charges():
    # (MECHBB4) 3 Endurance Charges a totem: the Power Charges banked beside them don't raise one
    both = totem_stats(EnduranceCharges=3.0, EnduranceChargesMax=3.0, EnduranceChargesDuration=15.0, **KING)
    add, how = M.spell_totem_start(both, 10, 0.0, 10.0, ("Endurance",), 3)
    assert add == pytest.approx(1 * 10.0 / 10.0) and "Endurance" in how and "Power" not in how
    assert M.spell_totem_start(totem_stats(**KING), 10, 0.0, 10.0, ("Endurance",), 3)[0] == 0.0  # (no Endurance held)
