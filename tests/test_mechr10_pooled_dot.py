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
    got = Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDotDPS": 110.8})
    assert got == pytest.approx(110.8 * (0.071 - 1) + 105.31 * (0.929 - 1))
    zero = Objective.rescaled(_obj({"Incinerate": 0.0, "Fireball": 1.0}), {"SkillDPS": ENTRIES, "TotalDotDPS": 110.8})
    assert zero == pytest.approx(-110.8)  # (no time left: none of its DoT)


def test_only_the_mains_own_dot_and_never_past_the_entry():
    ns = _obj({"Incinerate": 0.5})
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDotDPS": 40.0}) == pytest.approx(-20.0)  # (a side's DoT kept)
    assert Objective.rescaled(ns, {"SkillDPS": ENTRIES, "TotalDotDPS": 500.0}) == pytest.approx(-55.4)  # (capped)


def test_no_main_entry_no_scale_or_the_switch_off_leave_it(monkeypatch):
    stats = {"SkillDPS": ENTRIES, "TotalDotDPS": 110.8}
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
    # (outside Full DPS, or no ledger key: busy, as before)
    share, _, _ = _fuel(FuelBuild(False, {models.MAIN_SHARE: 0.0}, busy=0.929))
    assert share == pytest.approx(1.0)
    share, _, _ = _fuel(FuelBuild(True, {}, busy=0.0))
    assert share == pytest.approx(0.104)
