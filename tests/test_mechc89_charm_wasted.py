"""MECHC89: a charm's trigger events during its own effect are wasted (flasks.WASTED's note; MECHC88's find, RESEARCH87
R87-2 (a): a charm in effect is not used again or refreshed), and charms of the same kind share their trigger (R87-2 (b),
a row: flasks.same_kind_note)."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from builder.search import flasks

RUBY = chr(10).join(["Rarity: Normal", "Ruby Charm", "Item Level: 82", "Implicits: 1",
                     "Used when you take Fire damage from a Hit"])
CHARM = {"kind": "Charm", "duration": 4, "chargesUsed": 20, "chargesMax": 40}
FLASK = {"kind": "Flask", "duration": 4, "chargesUsed": 20, "chargesMax": 40}


def gain(**kw):
    return replace(flasks.Charges(), boss_types=("Fire",), **kw)


def test_random_events_during_the_effect_are_wasted():
    g = gain(charm=100.0, boss_hits=0.75)  # (r d = 3: charges plenty)
    assert flasks.trigger_rate(RUBY, g)[0] == pytest.approx(0.75)
    uses, how = flasks.trigger_uses(CHARM, RUBY, g)
    assert uses == pytest.approx(0.75 / 4) and "R87-2" in how
    assert flasks.uptime(CHARM, g, None, RUBY) == pytest.approx(0.75)  # (was 100%: min(1, 0.75 x 4))
    assert flasks.uses_per_second(CHARM, g, RUBY, None)[0] == pytest.approx(0.1875)
    assert flasks.charm_charges_used([(CHARM, RUBY)], g)[0] == pytest.approx(0.1875 * 20)


def test_charges_still_cap_the_uses():
    g = gain(charm=1.0, boss_hits=0.75)  # (1 charge/s: a use every 20 s, below the trigger's 0.1875/s)
    assert flasks.uptime(CHARM, g, None, RUBY) == pytest.approx(4 / 20)


def test_the_old_reading_with_the_switch_off(monkeypatch):
    monkeypatch.setattr(flasks, "WASTED", False)
    assert flasks.uptime(CHARM, gain(charm=100.0, boss_hits=0.75), None, RUBY) == pytest.approx(1.0)


def test_flasks_and_steady_paced_triggers_are_untouched():
    g = gain(charm=100.0, boss_hits=0.75)
    assert flasks.trigger_uses(FLASK, RUBY, g) == flasks.trigger_rate(RUBY, g)  # (flask uses queue, A5-6)
    perfect = RUBY.replace("Used when you take Fire damage from a Hit", "Used when you release a skill with Perfect Timing")
    p = replace(g, perfect_main_rate=2.0)
    # (MECHC90, A58-3: the same number, labelled scheduled)
    uses, how = flasks.trigger_uses(CHARM, perfect, p)
    assert uses == flasks.trigger_rate(perfect, p)[0] and "scheduled events" in how and "A58-3" in how


def test_each_charm_trigger_says_random_or_scheduled_with_the_beat_row():
    """MECHC90 (AUDIT58 A58-3): r / (1 + r d) is exact for random events; the boss-driven triggers say so, with the fixed-
    beat reading min(r, 1 / d) as a row."""
    uses, how = flasks.trigger_uses(CHARM, RUBY, gain(charm=100.0, boss_hits=0.75))
    assert uses == pytest.approx(0.1875) and "events at random times" in how and "A58-3" in how
    assert "on a fixed beat, min(r, 1 / d) = 0.250" in how


def test_erlang_loss():
    assert flasks.erlang_loss(1, 3.0) == pytest.approx(0.75)  # (one charm: r d / (1 + r d) of events lost)
    assert flasks.erlang_loss(2, 1.0) == pytest.approx(0.2)  # (a^2/2 / (1 + a + a^2/2))


class Fake:
    def __init__(self, raws):
        self.equipped = {f"Charm {i + 1}": SimpleNamespace(name=f"Ruby {i + 1}", raw=r) for i, r in enumerate(raws)}

    def call(self, method, **kw):
        assert method == "flaskData"
        return {"results": [dict(CHARM) for _ in kw["raws"]]}


def test_same_kind_charms_share_their_trigger_in_a_row():
    g = gain(charm=100.0, boss_hits=0.25, charm_limit=2)  # (r d = 1 for each)
    rows = flasks.same_kind_note(Fake([RUBY, RUBY]), g)
    assert len(rows) == 1 and "R87-2" in rows[0]["basis"]
    # (two servers at load 1: 20% of events lost, 0.2 used/s together, 0.1 each: 40% up each; alone 50% each)
    assert "Ruby 1 40.0%" in rows[0]["value"] and "Ruby 1 50.0%" in rows[0]["basis"]
    assert flasks.same_kind_note(Fake([RUBY]), g) == []
