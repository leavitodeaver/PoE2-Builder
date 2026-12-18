"""GEMR32 (GEMR31's named small OVERCOUNT): Soulrend with a 'Repeatable Spells have N% chance to Repeat (an additional
time)' line: one more Repeat at that chance ADDED to its 2 (3 + r projectiles in 1 + 0.05 (2 + r) the time), not its x3
times the ledger's x(1 + 0.95 r) more Spell Damage."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, r10_gemr1

SOUL = SimpleNamespace(name="Soulrend", triggered=False)
LINE_10 = "Repeatable Spells have 30% chance to Repeat an additional time"
LINE_05 = "Repeatable Spells have 30% chance to Repeat"


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(r10_gemr1.rules10, "on", lambda: True)


def _total(mods, ledger):
    dps = next(m for m in mods if m["name"] == "DPS")
    speed = next(m for m in mods if m["name"] == "Speed")
    return (1 + dps["value"] / 100) * ledger * (1 + speed["value"] / 100), dps


@pytest.mark.parametrize("line", [LINE_10, LINE_05])
def test_chance_adds_one_repeat_with_the_ledger(line):
    mods, notes = r10_gemr1.soulrend_repeats(SOUL, frozenset(), [line])
    total, dps = _total(mods, 1 + 0.95 * 0.3)  # (the ledger's more Spell Damage stays applied by PoB)
    assert total == pytest.approx(3.3 / (1 + 0.05 * 2.3), rel=1e-4)
    assert dps[models.HIT_CUT_PER_USE] == pytest.approx(3.3)
    assert total < 3 * (1 + 0.95 * 0.3) / 1.10  # (the old multiplied reading, the OVERCOUNT)
    assert "ADDED" in notes[0]["basis"]


def test_lines_sum_capped_and_forbidden_entry_reads_zero():
    assert r10_gemr1.soulrend_chance([LINE_10, LINE_10, LINE_10, LINE_10]) == 1.0
    assert r10_gemr1.soulrend_chance([LINE_10], frozenset({"tree10a-repeat-additional-spells"})) == 0.0
    assert r10_gemr1.soulrend_chance([LINE_05], frozenset({"tree10a-repeat-additional-spells"})) == pytest.approx(0.3)
    assert r10_gemr1.soulrend_chance(["Repeatable Attacks have 20% chance to Repeat an additional time"]) == 0.0


def test_no_line_unchanged():
    mods, _ = r10_gemr1.soulrend_repeats(SOUL, frozenset(), [])
    total, dps = _total(mods, 1.0)
    assert total == pytest.approx(3 / 1.10, rel=1e-4) and dps[models.HIT_CUT_PER_USE] == 3
