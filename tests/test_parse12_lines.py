"""PARSE12 (16 Dec 2026): 1.0 item lines PoB can't read (pure tests, no PoB)."""
from __future__ import annotations

import pytest

ATSAK = "Ambushing Hits inflict Poison"


def test_atsaks_ambushing_poison_is_full_poison_chance_at_the_ambush_share():
    """Atsak's Sight (hotfix 1.0.0c, poison_on_ambushing_hit): 100% Poison chance on the main skill's Ambushing uses."""
    from builder.preview import stealth

    shares = {"ambush": 0.25, "alert": 0.0, "stealth": 0.0}
    mods, notes = stealth.stealth_side_lines([ATSAK], shares, "Shadow Assault")
    assert len(mods) == 1 and mods[0]["line"] == "1% chance to Poison on Hit"
    assert mods[0]["scale"] == pytest.approx(25.0) and mods[0]["skill"] == "Shadow Assault"
    assert notes and "ambush" in notes[0]["label"]
    # two copies of the line are still one 100% chance (a fixed row)
    mods2, _ = stealth.stealth_side_lines([ATSAK, ATSAK], shares, "Shadow Assault")
    assert mods2[0]["scale"] == pytest.approx(25.0)
    # no Stealth source: no Ambush, nothing
    none, _ = stealth.stealth_side_lines([ATSAK], stealth.stealth_side_shares(0.0, 2.0, 1.5), "Shadow Assault")
    assert none == []


def test_the_old_crit_line_is_not_read_as_ambush():
    from builder.preview import stealth

    mods, _ = stealth.stealth_side_lines(["Critical Hits Poison the enemy"], {"ambush": 1.0}, "x")
    assert mods == []
