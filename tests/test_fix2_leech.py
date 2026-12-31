"""FIX2, U356: the Leech that the boss resists is taken off the Leech there is, not off the Leech of an earlier state."""
from types import SimpleNamespace

import pytest

from builder.search import models, recovery
from builder.search.assumptions import MANA_CAP_TAG, Assumptions
from builder.search.objective import Objective

LEVEL = 85
RESIST = recovery.leech_resistance(LEVEL)
# Leech of 80 Mana a second at the full pace, each hit's own (2 hits a second, one a second long)
FULL = {"Mana": 1000.0, "ManaLeechInstanceRate": 40.0, "ManaLeechDuration": 1.0, "ManaLeechInstances": 2.0, "MaxManaLeechRate": 1e6,
        "ManaRecoveryRateMod": 1.0, "ManaLeechInstantRate": 0.0, "ManaLeechRate": 80.0, "MaxManaLeechInstance": 1e6}


def shares(stats):
    income = recovery.Income()
    recovery.leech_income(income, stats, LEVEL)
    return income


def test_the_loss_follows_the_leech_there_is():
    income = shares(FULL)
    share = income.leech["ManaLeechLostShare"]
    assert 0 < share < 1 and income.rates["ManaLeechResisted"] == pytest.approx(-80 * share)
    added = {**income.rates, **income.leech}
    for rate in (80.0, 40.0, 17.0, 160.0, 0.0):  # (before: 80 x the share off each of them)
        got = recovery.with_leech_now({**added, "ManaLeechRate": rate})
        assert got["ManaLeechResisted"] == pytest.approx(-rate * share) and -got["ManaLeechResisted"] <= rate
        assert recovery.with_leech_now(dict(got)) == got  # (twice is once)


def test_a_comparison_that_brings_leech_loses_what_the_boss_resists():
    income = shares({"Mana": 1000.0, "ManaLeechRate": 0.0})
    assert income.rates["ManaLeechResisted"] == 0 and income.leech["ManaLeechLostShare"] == pytest.approx(RESIST)
    got = Objective.prepare({**income.rates, **income.leech, "ManaLeechRate": 50.0})
    assert got["ManaLeechResisted"] == pytest.approx(-50 * RESIST)  # (before: nothing taken off)


def test_numbers_without_shares_or_without_leech_stay():
    old = {"ManaLeechRate": 10.0, "ManaLeechResisted": -4.0}
    assert recovery.with_leech_now(dict(old)) == old
    unread = {"ManaLeechResisted": -4.0, "ManaLeechLostShare": 0.4}
    assert recovery.with_leech_now(dict(unread)) == unread


def test_soul_tethers_energy_shield_follows_too():
    got = recovery.with_leech_now({"LifeLeechRate": 30.0, recovery.LEECH_EXCESS_SHARE: 0.1, "EnergyShieldLeechExcess": 12.0})
    assert got["EnergyShieldLeechExcess"] == pytest.approx(3.0)


class Pob(SimpleNamespace):
    """A main skill whose hits, and so its Leech, follow the installed cut; the added recovery is the last pass's."""

    def __init__(self, base, cut, sources):
        super().__init__(base=base, cut=cut, sources=sources, ctx=None, objective=SimpleNamespace(fields=[], prepare=Objective.prepare))

    def added_stats(self):
        return dict(self.sources)

    def call(self, method, **kw):
        now = {**self.base, "ManaLeechRate": 80.0 * self.cut, "ManaLeechInstances": 2.0 * self.cut}
        if method == "stats":
            return now
        if method == "noFlaskDps":
            return {k: 0.0 for k in ("FullDPS", "CombinedDPS")}
        return {"lines": [], "skills": [], "input": {}}


@pytest.mark.parametrize("cut", [0.0, 0.25, 1.0])
def test_a_skill_that_ran_dry_once_comes_up_again(cut):
    """90 Mana regenerated a second pay a skill of 60 a second. Its Leech was read at the full pace; then the cut came. Before, at a
    cut of 0 the loss of a Leech that wasn't there any more left 90 - 67 or less of the income, and the skill stayed cut."""
    income = shares(FULL)
    pob = Pob({**FULL, "ManaRegenRecovery": 90.0, "ManaPerSecondCost": 60.0, "Life": 1000.0}, cut, {**income.rates, **income.leech})
    mods = [{"name": "DPS", "type": "MORE", "value": 100 * (cut - 1), "skill": "Detonating Arrow", "tag": MANA_CAP_TAG}] if cut < 1 else []
    owner = SimpleNamespace(build=pob, mods=mods)
    out, _ = Assumptions.mana_cap(owner, models.Skill("Detonating Arrow", group=1, attack=True, triggered=True), {})
    assert not [m for m in out if m.get("tag") == MANA_CAP_TAG]
