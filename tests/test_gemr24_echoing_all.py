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
    # 2 Frenzy a second made, another consumer spends 0.5 a second; Echoing Strikes used 1/12.8 a second, maximum 3
    uses = 1 / 12.8
    split = conditions.consume_all_split({"Eviscerate": 0.5, "Echoing Strikes": uses}, "Frenzy", 2.0, 3.0)
    take, presses, _how = split["Echoing Strikes"]
    assert presses == pytest.approx(uses)
    assert take == pytest.approx(uses * 3.0)  # (capped by its uses x the maximum: 3 charges a use)
    # starved: the other consumer takes nearly all
    split = conditions.consume_all_split({"Eviscerate": 1.9, "Echoing Strikes": uses}, "Frenzy", 2.0, 3.0)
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
    assert echoing.echo_dps(used, 1000.0, frenzy, 1.0, 1.0, 0.0) == pytest.approx(uses * 4 * 1000.0)
    # the old one-a-use reading: 1 + 1 afterimages
    assert echoing.echo_dps(uses, 1000.0, 1.0, 1.0, 1.0, 0.0) == pytest.approx(uses * 2 * 1000.0)
