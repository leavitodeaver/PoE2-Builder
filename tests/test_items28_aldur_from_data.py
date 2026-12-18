"""ITEMS28 (the manager 18 Dec, FIXUP11's two-hand Aldur row): an Aldur rune's added-damage rows read their Fire / Cold /
Lightning cells from the mod data in use (the element's own same-tier LocalAdded<E>Damage[TwoHand]<N>); only the Chaos
cell is poe2db's, kept where the data's triple equals one of poe2db's rows, else that tier isn't offered under Betrayal."""
from __future__ import annotations

import json

import pytest

from builder.search import rares
from builder.search.rares import (
    ALDUR_ADDS, ALDUR_ADDS_TWO_HAND_10, _aldur_adds_from_data, aldur_adds_rows, aldur_line,
)


@pytest.mark.parametrize("rules", ["0.5", "1.0"])
def test_the_data_rows_equal_poe2dbs_rows_under_both_versions(monkeypatch, rules):
    """A tripwire: every Fire / Cold / Lightning cell poe2db gives is the data's same-tier range, and every data tier
    found its poe2db row (so its Chaos cell). If a data change breaks this, re-read poe2db's table for the Chaos cells."""
    from builder.data import data_dir

    monkeypatch.setenv("POE2_RULES", rules)
    rows = _aldur_adds_from_data(str(data_dir()))
    if not rows:
        pytest.skip("no game-data dump")
    expected = (ALDUR_ADDS_TWO_HAND_10 + ALDUR_ADDS[:10]) if rules == "1.0" else (ALDUR_ADDS[10:] + ALDUR_ADDS[:10])
    assert rows == expected
    for col in range(3):  # each source cell meets one row
        cells = [r[col] for r in rows]
        assert len(cells) == len(set(cells)), col
    monkeypatch.setenv("POE2_RULES", rules)
    assert aldur_adds_rows()[:20] == rows


def _dump(tmp_path, mods):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "mods.json").write_text(json.dumps({"pools": {"Item": mods}}), encoding="utf-8")
    return str(tmp_path)


def test_a_changed_tier_converts_between_elements_but_not_to_chaos(tmp_path, monkeypatch):
    """A tier whose data no longer equals a poe2db row: Fire / Cold / Lightning follow the data; no Chaos cell (no
    guess); an unchanged tier keeps poe2db's Chaos cell."""
    mods = [
        {"id": "LocalAddedFireDamageTwoHand10", "1": "Adds (200-210) to (300-310) Fire Damage"},
        {"id": "LocalAddedColdDamageTwoHand10", "1": "Adds (150-160) to (250-260) Cold Damage"},
        {"id": "LocalAddedLightningDamageTwoHand10", "1": "Adds (1-20) to (400-450) Lightning Damage"},
        {"id": "LocalAddedFireDamage1", "1": "Adds (1-2) to (3-5) Fire Damage"},
        {"id": "LocalAddedColdDamage1", "1": "Adds (1-2) to (3-4) Cold Damage"},
        {"id": "LocalAddedLightningDamage1_", "1": "Adds 1 to (4-6) Lightning Damage"},
        {"id": "LocalAddedFireDamageTwoHand9", "1": "Adds (90-99) to (140-150) Fire Damage"},  # (no Cold / Lightning)
    ]
    rows = _aldur_adds_from_data(_dump(tmp_path, mods))
    assert rows == (
        (((200, 210), (300, 310)), ((150, 160), (250, 260)), ((1, 20), (400, 450)), None),
        (((1, 2), (3, 5)), ((1, 2), (3, 4)), ((1, 1), (4, 6)), ((1, 3), (3, 5))),
    )
    monkeypatch.setattr(rares, "aldur_adds_rows", lambda: rows)
    assert aldur_line("Adds (200-210) to (300-310) Fire Damage", "Cold") == "Adds (150-160) to (250-260) Cold Damage"
    assert aldur_line("Adds (200-210) to (300-310) Fire Damage", "Chaos") is None
    assert aldur_line("Adds (1-2) to (3-5) Fire Damage", "Chaos") == "Adds (1-3) to (3-5) Chaos Damage"
    assert aldur_line("Adds (90-99) to (140-150) Fire Damage", "Cold") is None  # (an incomplete tier: no row)


def test_no_dump_falls_back_to_the_hand_typed_rows(tmp_path):
    assert _aldur_adds_from_data(str(tmp_path / "none")) == ()
