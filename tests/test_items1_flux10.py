"""R10 ITEMS1: Fluxes in 1.0 (1.0.0 line 1392): one random modifier, never two modifiers of the converted type."""
from __future__ import annotations

from builder.search.rares import Affix, fluxed, void_fluxed

FIRE = Affix("FireResist8", "a", "Suffix", 1, ("+44% to Fire Resistance",))
COLD = Affix("ColdResist8", "b", "Suffix", 1, ("+43% to Cold Resistance",))
LIGHT = Affix("LightningResist8", "c", "Suffix", 1, ("+40% to Lightning Resistance",))
CHAOS = Affix("ChaosResist5", "d", "Suffix", 1, ("+20% to Chaos Resistance",))
LIFE = Affix("IncreasedLife8", "e", "Prefix", 1, ("+120 to maximum Life",))


def test_one_changeable_line_is_converted(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    out = void_fluxed([FIRE, LIFE])
    assert [a.lines for a in out] == [("+26% to Chaos Resistance",), LIFE.lines]
    out = fluxed([COLD, LIFE], "Fire")
    assert out[0].lines == ("+43% to Fire Resistance",)


def test_two_changeable_lines_are_a_random_pick_and_not_offered(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert void_fluxed([FIRE, COLD]) is None
    assert fluxed([COLD, LIGHT], "Fire") is None


def test_no_second_modifier_of_the_converted_type(monkeypatch):
    """Cold -> Fire next to an existing Fire resistance line; Fire -> Chaos next to a chaos resistance line."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert fluxed([FIRE, COLD], "Fire") is None
    assert void_fluxed([FIRE, CHAOS]) is None


def test_05_converts_every_line(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert [a.lines for a in void_fluxed([FIRE, COLD])] == [("+26% to Chaos Resistance",), ("+26% to Chaos Resistance",)]
    assert fluxed([FIRE, COLD], "Fire") is not None


def test_same_type_is_the_resistance_family(monkeypatch):
    """(RESEARCH101 R101-62) a +maximum resistance line is the same type; a two-element 'X and Chaos' line is not."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    max_chaos = Affix("MaxChaos1", "f", "Suffix", 1, ("+2% to Maximum Chaos Resistance",))
    assert void_fluxed([FIRE, max_chaos]) is None
    from builder.search.rares import _flux_family_10

    assert _flux_family_10("+2% to Maximum Chaos Resistance") == _flux_family_10("+26% to Chaos Resistance")
    assert _flux_family_10("+15% to Fire and Chaos Resistances") != _flux_family_10("+26% to Chaos Resistance")
