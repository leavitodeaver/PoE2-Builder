"""POBAFIX1: PoB-audit fixes in parked lanes' code (pure tests, no PoB)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.search import flasks

ROOT = Path(__file__).resolve().parents[1]


def _flask_data_body() -> str:
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("function bridge.flaskData(args)")
    return text[start:text.index("\nend\n", start)]


def test_flask_data_reads_the_flasks_own_recovery_more():
    """Rank 689 (Blood of the Warrior's 90% less Life Recovered): bridge.flaskData scales lifeTotal / manaTotal by the
    flask's local FlaskRecovery MORE, which PoB's Item.lua leaves unread."""
    body = _flask_data_body()
    assert re.search(r'mod\.name == "FlaskRecovery" and mod\.type == "MORE"', body)
    assert "entry.lifeTotal = data.lifeTotal and data.lifeTotal * more" in body
    assert "entry.manaTotal = data.manaTotal and data.manaTotal * more" in body


def test_flask_readers_take_the_scaled_amount():
    """Every Life flask reader takes lifeTotal as the bridge sends it: a tenth in, a tenth out (no second scaling)."""
    gain = flasks.Charges()
    full = {"kind": "Flask", "lifeTotal": 1000.0, "duration": 3.0, "chargesUsed": 10}
    tenth = dict(full, lifeTotal=100.0, recoveryMore=0.1)
    assert flasks.use_amount(tenth, gain, "Life") == pytest.approx(flasks.use_amount(full, gain, "Life") * 0.1)
