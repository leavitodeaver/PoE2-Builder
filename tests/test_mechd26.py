"""MECHD26: Skyfall's Verisium Infusions are shared with the elemental consumers their own element doesn't cover
(RESEARCH60 R60-7, MEDIUM: "only uncovered uses compete with Skyfall"); before, Skyfall had the whole Verisium supply
(a small OVERCOUNT where the build makes few of a consumer's element)."""
import pytest

from builder.search import conditions


class _Build:
    archon_losses = None

    def __init__(self, gems):
        self.gems = gems

    def call(self, name, **_):
        assert name == "groups"
        return {"groups": [{"index": 1, "gems": [{"name": n} for n in self.gems]}]}


def _cond(monkeypatch, gems, main, uses, supply):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = _Build(gems), main
    monkeypatch.setattr(c, "_group_uses", lambda groups, names: {n: uses[n] for n in names if n in uses})
    monkeypatch.setattr(c, "_chosen_use", lambda n: 0.0)
    monkeypatch.setattr(c, "_infusion_supply", lambda lines: ({"Fire": 0.0, "Cold": 0.0, "Lightning": 0.0, "Any": 1.0,
                                                               **supply}, []))
    return c


def test_uncovered_elemental_uses_compete_for_verisium(monkeypatch):
    # Fireball (main, 2 casts/s, 0.5 Fire Infusions/s) leaves 1.5/s uncovered; Arc at 1/s with 2 Lightning/s: covered
    c = _cond(monkeypatch, ["Fireball", "Arc", "Skyfall"], "Fireball", {"Arc": 1.0}, {"Fire": 0.5, "Lightning": 2.0})
    short, how = c.verisium_shortfall([], {"Speed": 2.0})
    assert short == pytest.approx(1.5) and "Fireball 1.50/s" in how and "Arc" not in how and "R60-7" in how
    # (its share of the fight: Speed x _main_share)
    assert c.verisium_shortfall([], {"Speed": 2.0, "_main_share": 0.5})[0] == pytest.approx(0.5)


def test_multi_element_consumers_take_what_the_single_ones_leave(monkeypatch):
    # Ice Nova takes 1 of the 1.5 Cold; Firestorm (any element) finds the 0.5 left and 0.25 Fire: 1 - 0.75 uncovered
    c = _cond(monkeypatch, ["Ice Nova", "Firestorm"], "Ice Nova", {"Firestorm": 1.0}, {"Cold": 1.5, "Fire": 0.25})
    assert c.verisium_shortfall([], {"Speed": 1.0})[0] == pytest.approx(0.25)


def test_no_elemental_consumer_no_competition(monkeypatch):
    c = _cond(monkeypatch, ["Skyfall"], "Skyfall", {}, {})
    assert c.verisium_shortfall([], {"Speed": 3.0}) == (0.0, "")
