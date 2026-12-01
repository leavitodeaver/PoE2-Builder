"""RAMP6: the real fight's readers after TRAIN 164 (BANK's 5-field Gap; the held rulings). Pure: no PoB."""
import math
import sys
import types
from dataclasses import dataclass

import pytest

from builder.search import fight_ramp as fr


@dataclass(frozen=True)
class _Gap5:  # (BANK4's Gap: the fifth field `usable`, read by name)
    load: float
    walk: float
    who: str
    how: str
    usable: float | None = None


def _fake_bank(monkeypatch, table, every):
    fake = types.ModuleType("builder.search.bank")
    fake.arrival_gaps = lambda stats: table.get(stats["_boss"], every)
    fake.gap_text = lambda g: f"{g.who} {g.load:g}+{g.walk:g}"
    monkeypatch.setitem(sys.modules, "builder.search.bank", fake)
    import builder.search as pkg
    monkeypatch.setattr(pkg, "bank", fake, raising=False)


def test_bank_gap_reads_the_usable_field_by_name(monkeypatch):
    # the Arbiter of Divinity: 20 s in the arena, ~5 s with skills usable (R78-4): a built state takes the 5 s
    table = {"Arbiter of Divinity": (_Gap5(5.0, 20.0, "Arbiter of Divinity", "a", 5.0),)}
    every = (_Gap5(5.0, 2.0, "K", "k", 2.0), _Gap5(5.0, 20.0, "A", "a", 5.0), _Gap5(5.0, 44.0, "R", "r", 44.0))
    _fake_bank(monkeypatch, table, every)
    assert fr.build_gap("Arbiter of Divinity")[0] == 5.0
    assert fr.carry_gap("Arbiter of Divinity")[0] == 25.0  # (a carried state decays over the whole gap)
    assert fr.build_gap("Pinnacle worst case")[0] == 2.0
    assert fr.carry_gap("Pinnacle worst case")[0] == 49.0
    # a 4-field Gap (no `usable`): its walk, as before
    every4 = (_Gap5(5.0, 3.0, "K", "k"),)
    _fake_bank(monkeypatch, {}, every4)
    assert fr.build_gap("Pinnacle worst case")[0] == 3.0
