"""U452 (LOOP1, an UNDERCOUNT): Cradle of Blood "Requires no charge to use / Cannot be used more than once per second", and its 0 charges a
use read as "never drunk", so each line that a Mana Flask sets off got nothing from it. Pure: stand-in builds."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import assumptions, flasks, inner

CRADLE = {"kind": "Flask", "pool": "Mana", "chargesUsed": 10, "chargesMax": 200, "gainInc": 0, "gainMod": 1, "duration": 3.0,
          "manaTotal": 0, "noChargeNeeded": True}
PLAIN = {**CRADLE, "manaTotal": 333, "noChargeNeeded": False}
TEXTS = ["Gains 4 Charges when you use a skill per 1% of maximum Life in that Skill's Upfront Cost",
         "Consumes all charges when used to grant Bloodwell for 10 seconds"]


def _gain(**more):
    """A build that spends Mana `main_rate` times a second."""
    return replace(flasks.Charges(), **{"mana_cost": 50.0, "main_rate": 2.0, **more})


def test_it_is_drunk_each_second_below_full_mana():
    assert flasks.uses_per_second(CRADLE, _gain(), "", "Mana")[0] == pytest.approx(1.0)
    assert "needs no charge" in flasks.uses_per_second(CRADLE, _gain(), "", "Mana")[1]
    # no more often than your Mana dips below full, and never where it stays full
    assert flasks.uses_per_second(CRADLE, _gain(main_rate=0.4), "", "Mana")[0] == pytest.approx(0.4)
    uses, how = flasks.uses_per_second(CRADLE, _gain(mana_cost=0.0), "", "Mana")
    assert uses == 0.0 and "never below full Mana" in how
    # an ordinary flask without a charge source is as it was
    assert flasks.uses_per_second(PLAIN, _gain(), "", "Mana")[0] == 0.0


def test_a_held_bloodwell_is_drunk_as_it_ends():
    held = _gain(free_every=10.0)
    assert flasks.uses_per_second(CRADLE, held, "", "Mana")[0] == pytest.approx(0.1)
    assert flasks.uptime(CRADLE, held, "Mana") == pytest.approx(0.3) and flasks.uptime(CRADLE, _gain(), "Mana") == 1.0


def test_a_charm_or_the_switch_off_reads_as_before(monkeypatch):
    assert not flasks.free_flask({**CRADLE, "kind": "Charm"}) and flasks.free_flask(CRADLE)
    monkeypatch.setattr(flasks, "FREE_FLASK", False)
    assert flasks.uses_per_second(CRADLE, _gain(), "", "Mana") == (0.0, "no charges per use read")
    assert flasks.uptime(CRADLE, _gain(free_every=10.0), "Mana") == 1.0


def test_the_seconds_between_drinks_follow_the_bloodwell_and_the_choice():
    def every(seconds, chosen):
        return flasks.free_drink_every(SimpleNamespace(bloodwell_seconds=seconds, objective=SimpleNamespace(free_drink=chosen)))
    assert every(0.0, False) == every(0.0, True) == every(10.0, True) == 1.0 and every(10.0, False) == 10.0
    assert flasks.free_drink_every(SimpleNamespace()) == 1.0


def _cradle(life_cost, chosen=False):
    flask = SimpleNamespace(raw="Cradle of Blood\nAnemic Flask\n" + "\n".join(TEXTS))
    build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[])), equipped={"Flask 2": flask},
                            groups=lambda: [], objective=SimpleNamespace(free_drink=chosen))
    build.call = lambda what, **_: {"flaskData": {"results": [CRADLE]},
                                    "stats": {"Life": 5000.0, "LifeCost": life_cost, "LifePerSecondCost": 0.5 * life_cost}}[what]
    return build, *assumptions.cradle_of_blood(build, SimpleNamespace(name="Bone Cage", group=1), TEXTS)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_bloodwell_has_two_plays():
    # 0.5 uses a second x 300 Life (6% of 5,000) x 4 = 12 charges a second: 120 as each 10 s Bloodwell ends, 12 a drink each second
    build, mods, notes = _cradle(300.0)
    assert mods[0]["value"] == pytest.approx(12.0) and build.bloodwell_seconds == 10.0
    assert "as each Bloodwell ends 12.0%, every 1 s" in notes[0]["basis"] and "1.2%." in notes[0]["basis"]
    assert notes[0]["play"].startswith("Drink Cradle of Blood each time Bloodwell ends")
    build, mods, notes = _cradle(300.0, chosen=True)
    assert mods[0]["value"] == pytest.approx(1.2) and build.bloodwell_seconds == 10.0
    assert notes[0]["play"].startswith("Drink Cradle of Blood every second") and "the newest Bloodwell counted" in notes[0]["basis"]
    # no Life cost: no Bloodwell to hold, so nothing keeps you from drinking each second
    build, mods, _ = _cradle(0.0)
    assert mods == [] and build.bloodwell_seconds == 0.0


@pytest.mark.parametrize("held, often, chosen", [(100.0, 140.0, True), (100.0, 80.0, False), (100.0, 100.0, False)])
def test_the_search_drinks_the_way_that_scores_more(monkeypatch, held, often, chosen):
    objective = SimpleNamespace(free_drink=False, dps=lambda stats: 0.0)
    search = inner.Search.__new__(inner.Search)
    search.build, search.play_notes = SimpleNamespace(objective=objective, bloodwell_seconds=10.0, stats={}), {}
    monkeypatch.setattr(search, "_guarded_rest", lambda *_: (often, often) if objective.free_drink else (held, held), raising=False)
    assert search.choose_free_drink() is chosen and objective.free_drink is chosen
    note = search.play_notes["free_drink"]
    assert note["value"] == f"{max(held, often):,.0f} DPS" and f"every second, for the lines that a drink sets off: {often:,.0f} DPS" in note["basis"]
    # the Bloodwell gone: back to the plain way, which is every second
    search.build.bloodwell_seconds, search.settle = 0.0, lambda: True
    assert search.choose_free_drink() is chosen and objective.free_drink is False and search.play_notes == {}
