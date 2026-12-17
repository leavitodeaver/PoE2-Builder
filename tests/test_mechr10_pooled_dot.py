"""MECHR10 (the manager 19:55 item 1; real PoB POE2T30186): under Full DPS the player-time ledger scaled the main skill by
its NAME, but PoB pools every skill's plain DoT in an unnamed "Full DoT DPS" entry, so the main's own DoT kept its whole
rate while pressed side groups took its time; and Incinerate's fuel read its time left as 1 - busy (0 in Full DPS).
Fireball pressed at 2/s took the whole fight by the ledger, yet Incinerate kept 12.4 DPS. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, models, objective
from builder.search.objective import Objective

ENTRIES = [{"name": "Full DoT DPS", "dps": 110.8}, {"name": "Fireball", "dps": 105.31}]


def _obj(scales, main="Incinerate"):
    ns = SimpleNamespace(entry_scales={}, press_scales=dict(scales), cull_scale=1.0, main_entry=main)
    ns.pooled_main_dot = lambda stats, entry: Objective.pooled_main_dot(ns, stats, entry)
    return ns


def test_the_mains_pooled_dot_takes_the_ledgers_main_scale():
    ns = _obj({"Incinerate": 0.071, "Fireball": 0.929})
    got = Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDot": 110.8})
    assert got == pytest.approx(110.8 * (0.071 - 1) + 105.31 * (0.929 - 1))
    zero = Objective.rescaled(_obj({"Incinerate": 0.0, "Fireball": 1.0}), {"SkillDPS": ENTRIES, "TotalDot": 110.8})
    assert zero == pytest.approx(-110.8)  # (no time left: none of its DoT)


def test_only_the_mains_own_dot_and_never_past_the_entry():
    ns = _obj({"Incinerate": 0.5})
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDot": 40.0}) == pytest.approx(-20.0)  # (a side's DoT kept)
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDot": 500.0}) == pytest.approx(-55.4)  # (capped)


def test_a_dot_with_a_duration_stays_up_while_its_uses_still_cover_it():
    """Essence Drain-like: Duration x uses = 3.8 at PoB's rate. At half the time it is still up all fight (1.9 >= 1): no
    cut; at 0.2 of the time it is up 0.76 of the fight (owndot added nothing: up 1 at the full rate)."""
    stats = {"SkillDPS": [{"name": "Full DoT DPS", "dps": 1000.0}], "TotalDot": 1000.0}
    ns = _obj({"Incinerate": 0.5, models.MAIN_SHARE: 0.5})
    ns.main_dot_reach = 3.8
    assert Objective.rescaled(ns, stats) == pytest.approx(0.0)
    ns = _obj({"Incinerate": 0.2, models.MAIN_SHARE: 0.2})
    ns.main_dot_reach = 3.8
    assert Objective.rescaled(ns, stats) == pytest.approx(1000.0 * (0.76 - 1.0))
    ns = _obj({"Incinerate": 0.5, models.MAIN_SHARE: 0.5})  # (short: 0.5 at the full rate (owndot's), 0.25 at half)
    ns.main_dot_reach = 0.5
    assert Objective.rescaled(ns, stats) == pytest.approx(1000.0 * (0.25 - 0.5))


def test_a_main_never_used_loses_nothing_more_here():
    """reach 0 (cost cap x0 / LedgerNoUse): DERIVED.owndot already took the whole DoT off; no second cut (POE2T30189's
    held Essence Drain); None: no duration, linear."""
    stats = {"SkillDPS": [{"name": "Full DoT DPS", "dps": 1000.0}], "TotalDot": 1000.0}
    ns = _obj({"Incinerate": 0.5, models.MAIN_SHARE: 0.5})
    ns.main_dot_reach = 0.0
    assert Objective.rescaled(ns, stats) == pytest.approx(0.0)
    ns.main_dot_reach = None
    assert Objective.rescaled(ns, stats) == pytest.approx(-500.0)


def test_the_busy_give_back_and_ailments_stay_out():
    # (scale 0.6 = the ledger's 0.5 + 0.1 of the objective's busy given back, which dps() takes off main_dps)
    ns = _obj({"Incinerate": 0.6, models.MAIN_SHARE: 0.5})
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDot": 100.0}) == pytest.approx(100.0 * (0.5 + 0.1 - 1))
    # (TotalDotDPS holds the main's Ignite too: not read, only the plain TotalDot)
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDotDPS": 900.0}) == 0.0


def test_no_main_entry_no_scale_or_the_switch_off_leave_it(monkeypatch):
    stats = {"SkillDPS": ENTRIES, "TotalDot": 110.8}
    assert Objective.rescaled(_obj({"Fireball": 1.0}, main=None), stats) == 0.0
    assert Objective.rescaled(_obj({"Fireball": 1.0}), stats) == 0.0  # (the ledger set no main scale)
    monkeypatch.setattr(objective, "POOLED_DOT_MAIN", False)
    assert Objective.rescaled(_obj({"Incinerate": 0.0}), stats) == 0.0


class FuelBuild:
    """Incinerate main (group 1) + Fireball (group 2, 104 Mana) at a chosen press rate."""

    def __init__(self, full, scales, busy=0.0, rate=0.5):
        self.objective = SimpleNamespace(full=full, press_scales=dict(scales), busy=lambda: busy,
                                         **{models.PRESS_CHOICES: {"Fireball": rate}})

    def call(self, what, **_):
        if what == "activeSkills":
            return {"skills": [{"name": conditions.INCINERATE, "levelStats": {
                conditions.INCINERATE_FUEL_STAT: 2, conditions.INCINERATE_MAX_FUEL_STAT: 5000,
                conditions.INCINERATE_MIN_FUEL_STAT: 1000}}]}
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": [{"index": 1}, {"index": 2}]}
        if what == "useRates":
            return {"rates": [{"index": 2, "name": "Fireball", "manaCost": 104, "speed": 0.5382}]}
        raise KeyError(what)


def _fuel(build):
    return conditions.Conditions._incinerate_fuel(SimpleNamespace(build=build))


def test_full_dps_fuel_is_a_share_of_the_time_the_ledger_leaves_the_main():
    # (0.5/s: the ledger leaves Incinerate 7.1%; its 0.104 s of fuel a second fill all of it)
    share, _, how = _fuel(FuelBuild(True, {models.MAIN_SHARE: 0.071}))
    assert share == pytest.approx(1.0) and "7% left" in how
    share, _, how = _fuel(FuelBuild(True, {models.MAIN_SHARE: 0.0}, rate=2.0))
    assert share == 0.0 and "no time left" in how
    # (MECHR13, A67-394: outside Full DPS too the ledger's MAIN_SHARE, since busy no longer holds the press there;
    # no ledger key: busy, as before)
    share, _, how = _fuel(FuelBuild(False, {models.MAIN_SHARE: 0.071}, busy=0.0))
    assert share == pytest.approx(1.0) and "7% left" in how
    share, _, _ = _fuel(FuelBuild(False, {}, busy=0.929))
    assert share == pytest.approx(1.0)
    share, _, _ = _fuel(FuelBuild(True, {}, busy=0.0))
    assert share == pytest.approx(0.104)
