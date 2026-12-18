"""MECHR19 (17 Dec 2026, AUDIT103 A67-411): models.archon_model gated every Elemental Archon line on the source's flag as
PoB's Condition:Ledger<flag>, which only a PASSIVE's `flag:` line sets. An item line's flag reaches inputs.item_flags only,
so an item-sourced Archon scored nothing while its note showed it. Now the gate is inputs.condition(flag, True): an item
source is always on (no var gate), a passive source keeps its var gate."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models

SPELL = SimpleNamespace(name="Spark", spell=True, attack=False)


def _sources(monkeypatch, *sources):
    monkeypatch.setattr(models, "archon_sources", lambda stats, gems: list(sources))


def _gates(mods):
    return [c for m in mods for c in m.get("when", [])]


def test_item_source_lines_carry_no_var_gate(monkeypatch):
    _sources(monkeypatch, models.ArchonSource("Ring", "ArchonMana", 5.0, "test"))
    mods, notes = models.archon_model(models.Inputs(item_flags={"ArchonMana"}), {}, SPELL, set())
    assert mods, "an item-sourced Archon must score"
    assert not any(c.get("var") == "ArchonMana" for c in _gates(mods))
    assert notes and notes[0]["value"] > 0


def test_passive_source_keeps_its_var_gate(monkeypatch):
    _sources(monkeypatch, models.ArchonSource("Node", "ArchonMana", 5.0, "test"))
    mods, _ = models.archon_model(models.Inputs(flags={"ArchonMana"}), {}, SPELL, set())
    assert mods
    assert all({"var": "ArchonMana"} in m["when"] for m in mods)


def test_item_source_and_passive_source_score_the_same(monkeypatch):
    _sources(monkeypatch, models.ArchonSource("X", "ArchonMana", 5.0, "test"))
    item, _ = models.archon_model(models.Inputs(item_flags={"ArchonMana"}), {}, SPELL, set())
    passive, _ = models.archon_model(models.Inputs(flags={"ArchonMana"}), {}, SPELL, set())
    assert [m["scale"] for m in item] == pytest.approx([m["scale"] for m in passive])


def test_worse_source_behind_an_item_source_never_decides(monkeypatch):
    _sources(monkeypatch, models.ArchonSource("Ring", "ArchonMana", 5.0, "test"),
             models.ArchonSource("Node", "ArchonES", 9.0, "test"))
    mods, _ = models.archon_model(models.Inputs(item_flags={"ArchonMana"}, flags={"ArchonES"}), {}, SPELL, set())
    assert not any(c.get("var") == "ArchonES" for c in _gates(mods))
