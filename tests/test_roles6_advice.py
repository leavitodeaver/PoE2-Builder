"""ROLES6 row 2 (the manager 17 Dec: the charm advice took 868 s on run1 against its 180 s window): every (slot, candidate)
pair ranked by PoB's what-if, full tries for the best few overall."""
from __future__ import annotations

from builder.search import charm_feed
from builder.search.gear import OWNED
from tests.test_roles3_charm_feed import opt, stubs  # noqa: F401 (the fixture)
from tests.test_roles5_charm_advice import Scored


def _own(search):
    for slot in ("Charm 1", "Charm 2"):
        search.build.equipped[slot].confidence = OWNED
    search.gems.charm_advice_rows = None


def _counting(search):
    settle = Scored(search)
    calls = []

    def run():
        calls.append(1)
        settle()
    search.gear.settle = run
    return calls


def test_the_advice_tries_only_the_best_pairs_overall(stubs, monkeypatch):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze")])
    _own(search)
    calls = _counting(search)
    monkeypatch.setattr(charm_feed, "CHARM_ADVICE_TRIES", 1)
    rows = charm_feed.charm_advice_round(search, deadline=1e18)
    # (the stub's what-if likes Charm 2 by 0.01, so its best pair is the one tried; one settle, not 3 per slot)
    assert len(calls) == 1 and search.charm_advice_timing["tried"] == 1
    assert [r.get("charm") for r in rows if r.get("charm")] == ["Freeze Charm"] and rows[0]["slot"] == "Charm 2"
    assert search.build.equipped["Charm 2"].name == "Topaz Charm"  # (restored)


def test_an_untried_slot_with_a_whatif_gain_is_named(stubs, monkeypatch):
    search = stubs([opt("Stun Charm", "stun", "Stun"), opt("Freeze Charm", "freeze", "Freeze")])
    _own(search)
    _counting(search)
    monkeypatch.setattr(charm_feed, "CHARM_ADVICE_TRIES", 1)
    monkeypatch.setattr(search.gear, "deltas", lambda slot, raws: [(search.build.score + 1.0, {}) for _ in raws])
    rows = charm_feed.charm_advice_round(search, deadline=1e18)
    assert rows[-1]["slot"] == "Charm 2" and rows[-1]["why"].startswith("not tried")
    assert any("not tried" in n for n in charm_feed.advice_notes(rows))
