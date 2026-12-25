"""GEMR24 row 2 (the manager's DECISION 17 Dec 08:10, GEM13.txt): Echoing Strikes "Consume[s] all Frenzy Charges" (1.0
act_str.lua EchoingStrikesPlayer) and creates 1 afterimage + 1 per charge consumed; the charge model took it as one
charge a use, so it came to ~2 afterimages a use (an UNDERCOUNT). It is now a CONSUMES_ALL Frenzy consumer, and
echoing.echo_flow reads its consume-all spend. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import echoing
from builder.search import conditions


def test_echoing_strikes_consumes_all_frenzy_charges():
    assert "Echoing Strikes" in conditions.CONSUMES_ALL["Frenzy"]
    assert "Slicing Winds" in conditions.CONSUMES_ALL["Frenzy"]  # (the others kept)


def test_split_gives_it_what_the_others_leave_up_to_its_uses_x_the_maximum():
    # 2 Frenzy a second made, another (one-a-use) consumer spends 0.5 a second; Echoing Strikes used 1/12.8 a second, maximum 3
    # (GEMR32: the stand-in was "Eviscerate", which consumes ALL its Frenzy Charges since GEMR32: a placeholder name now)
    uses = 1 / 12.8
    split = conditions.consume_all_split({"One-a-use Spender": 0.5, "Echoing Strikes": uses}, "Frenzy", 2.0, 3.0)
    take, presses, _how = split["Echoing Strikes"]
    assert presses == pytest.approx(uses)
    assert take == pytest.approx(uses * 3.0)  # (capped by its uses x the maximum: 3 charges a use)
    # starved: the other consumer takes nearly all
    split = conditions.consume_all_split({"One-a-use Spender": 1.9, "Echoing Strikes": uses}, "Frenzy", 2.0, 3.0)
    assert split["Echoing Strikes"][0] == pytest.approx(0.1)


def test_echo_flow_reads_the_consume_all_spend_then_falls_back(monkeypatch):
    build = SimpleNamespace(consume_all={"Frenzy": {"Echoing Strikes": (0.234, 0.078, "spends all")}})
    assert echoing.echo_flow(build) == (pytest.approx(0.234), "spends all")
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.05, "one a use"))
    assert echoing.echo_flow(SimpleNamespace()) == (0.05, "one a use")


def test_three_charges_a_use_make_four_afterimages():
    uses = 1 / 12.8
    flow = uses * 3.0
    used = echoing.echo_uses(uses, 2.0, flow)
    frenzy = min(3.0, flow / used)
    assert frenzy == pytest.approx(3.0)
    # (MISSING10 U152: each an Echo, half the Strike's damage)
    assert echoing.echo_dps(used, 1000.0, frenzy, 1.0, 1.0, 0.0) == pytest.approx(uses * 4 * 500.0)
    # the old one-a-use reading: 1 + 1 afterimages
    assert echoing.echo_dps(uses, 1000.0, 1.0, 1.0, 1.0, 0.0) == pytest.approx(uses * 2 * 500.0)


class _EchoBuild:
    """A stand-in for echo_model: Echoing Strikes in group 2, the charge model's last round given."""

    def __init__(self, consume_all, total):
        self.consume_all = {"Frenzy": consume_all}
        self.charge_flow = {"Frenzy": (total, "the build's Frenzy sources")}

    def call(self, name, **kw):
        if name == "stats":
            return {"FrenzyChargesMax": 3.0}
        if name == "useRates":
            return {"rates": [{"name": "Echoing Strikes", "index": 2}]}
        if name == "activeSkills":
            return {"skills": [{"name": "Echoing Strikes", "levelStats": {
                echoing.STAT_BASE: 1.0, echoing.STAT_PER: 1.0, echoing.STAT_DAMAGE: 0.0}}]}
        raise AssertionError(name)


def _echo(monkeypatch, build):
    from builder.preview import duplicity
    from builder.search import models
    monkeypatch.setattr(duplicity, "_group", lambda b, name: {"index": 2})
    monkeypatch.setattr(echoing, "is_strike", lambda b, name: True)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices: (0.1, "its cooldown", False))
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    main = SimpleNamespace(name="Bloodied Blade")
    return echoing.echo_model(build, main, {"Speed": 1.0, "AverageHit": 1000.0, "HitChance": 100.0})


def test_the_other_press_order_is_a_labelled_row(monkeypatch):
    """(GEMR24 row 5) MECHC51's order (one-a-use spenders first) leaves Echoing Strikes 0 beside Bloodied Blade
    (POE2T31365); the 1.0 texts set no order, so the row gives Echoing Strikes pressed first: the whole 0.07/s flow."""
    build = _EchoBuild({"Echoing Strikes": (0.0, 0.1, "the others spend first")}, 0.07)
    mods, notes, dps = _echo(monkeypatch, build)
    assert dps == 0.0 and not mods
    basis = notes[0]["basis"]
    assert "the other press order" in basis and "0.070 Frenzy Charges a second, 0.070 uses" in basis
    assert "pressed AFTER" in basis  # (GEMR25: the order the search kept is said)
    # 0.07 uses a second (one charge needed a use), 1 charge each: 2 afterimages x 500 (MISSING10: Echoes) = 70 DPS
    assert "70 DPS" in basis


def test_no_row_when_it_already_takes_the_whole_flow(monkeypatch):
    build = _EchoBuild({"Echoing Strikes": (0.07, 0.1, "all of it")}, 0.07)
    _, notes, dps = _echo(monkeypatch, build)
    assert dps > 0 and "the other press order" not in notes[0]["basis"]
