"""ROLES5 (THE USER 17 Dec, Q-17-1): a better charm for a slot holding the player's own is offered as advice (with it /
without it), tried for real, the build restored; nothing replaced."""

import pytest

from builder.search import charm_feed
from builder.search.gear import OWNED
from tests.test_roles3_charm_feed import opt, stubs  # noqa: F401 (the fixture)


def _own(search):
    for slot in ("Charm 1", "Charm 2"):
        search.build.equipped[slot].confidence = OWNED
    search.gems.charm_advice_rows = None


class Scored:
    """Gear.settle stand-in: the score follows the charms worn (a Stun Charm worth +2, a Freeze Charm +1)."""
    WORTH = {"stun": 2.0, "freeze": 1.0}

    def __init__(self, search):
        self.search = search

    def __call__(self):
        build = self.search.build
        build.score = 10.0 + sum(self.WORTH.get(getattr(o, "raw", ""), 0.0) for o in build.equipped.values() if o)
        build.trigger_rates = {"Lightning Warp": 9.9}  # (a try's rates: must not survive the advice)


def test_a_better_charm_for_your_own_slot_is_advice_only(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze")])
    _own(search)
    search.gear.settle = Scored(search)
    search.build.trigger_rates = {"Dominate": 0.1}
    rows = charm_feed.charm_advice_round(search, deadline=1e18)
    assert [r["charm"] for r in rows] == ["Stun Charm", "Freeze Charm"]  # (one of each base)
    assert rows[0]["score"] == pytest.approx(12.0) and rows[0]["before"] == pytest.approx(10.0)
    assert search.build.equipped["Charm 1"].name == "Ruby Charm" and search.build.equipped["Charm 2"].name == "Topaz Charm"
    assert search.build.score == 10.0 and search.build.trigger_rates == {"Dominate": 0.1}
    notes = charm_feed.advice_notes(rows)
    assert any("in place of your Ruby Charm" in n and "+20.0%" in n and "without it" in n for n in notes)


def test_no_row_when_your_charm_is_best_or_the_switch_is_off(stubs, monkeypatch):
    search = stubs([opt("Dud Charm", "dud", "Dud")])
    _own(search)
    search.gear.settle = Scored(search)
    rows = charm_feed.charm_advice_round(search, deadline=1e18)  # (ROLES7: no charm row, the trace's why row)
    assert [r.get("charm") for r in rows] == [None] and "charms on offer beats yours" in rows[0]["why"]  # (ROLES10 wording)
    assert "Dud Charm" in rows[0]["why"] and "charges a second in a boss fight" in rows[0]["why"]
    monkeypatch.setenv("POE2_CHARM_ADVICE", "0")
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    _own(search)
    search.gear.settle = Scored(search)
    assert charm_feed.charm_advice_round(search, deadline=1e18) == []


def test_free_slots_are_the_fills_not_the_advices(stubs):
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    search.gear.settle = Scored(search)
    assert charm_feed.charm_advice_round(search, deadline=1e18) == []  # (no slot of yours: the fill chooses there)


def test_the_step_restores_and_traces(stubs, monkeypatch):
    from builder.search import inner

    monkeypatch.setenv("POE2_CHARGE_SOURCES", "0")  # (ROLES8's source round: its own stand-ins, test_roles8)
    monkeypatch.setenv("POE2_CHARM_WEAKNESS", "0")  # (ROLES8's weakness round: its own stand-ins, test_roles8)
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    _own(search)
    search.gear.settle = Scored(search)
    trace = []
    inner.charm_advice_step(search, inner.FinalizeClock(None), trace)  # (PERF189: the real clock, no hard end; the stub had only clamp)
    assert trace and trace[0][0].startswith("charm advice (1 slot(s)")  # (one Stun Charm: one slot)
    assert search.build.equipped["Charm 1"].name == "Ruby Charm"


def test_one_base_is_advised_once_and_noise_is_not_advice(stubs, monkeypatch):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze")])
    _own(search)
    search.gear.settle = Scored(search)
    rows = charm_feed.charm_advice_round(search, deadline=1e18)
    assert [r["charm"] for r in rows] == ["Stun Charm", "Freeze Charm"]  # (POE2T31956: not Stun twice)
    monkeypatch.setattr(charm_feed, "CHARM_ADVICE_MIN_GAIN", 0.5)  # (+20% / +10%: under it, no row)
    search = stubs([opt("Stun Charm", "stun", "Stun")])
    _own(search)
    search.gear.settle = Scored(search)
    noise = charm_feed.charm_advice_round(search, deadline=1e18)  # (ROLES7: no charm row, the trace's why row)
    assert [r.get("charm") for r in noise] == [None] and "+20.0%: under the 50.0% shown" in noise[0]["why"]
