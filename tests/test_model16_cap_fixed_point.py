"""R10 MODEL16 (the manager 23:12; FINALIZE4's POE2T20726 flip, MODEL16's POE2T21258 trace): the Mana cost cap's paid
share is a FIXED POINT: it no longer depends on the cut the PoB state holds, so two settles in a row give the same
share. Before, the fight length read under the held cut was divided by that cut (flasks.FULL_PACE's note): with an
uncapped side skill in Full DPS and the cut held at x0, a 1,800 s fight / 1e-6 read as 1.8 ms and the starting pool
paid everything (x1); at x1 held, x0: x0 / x1 on every settle. Pure (a stand-in PoB whose DPS moves with the cut)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import flasks, models
from builder.search.assumptions import MANA_CAP_TAG, Assumptions


class FakePob(SimpleNamespace):
    """PoB's DPS under the installed cap line: the main's CombinedDPS x the cut, + an uncapped side skill."""

    def __init__(self, other: float, main_full: float, base: dict):
        super().__init__(cut=1.0, other=other, main_full=main_full, base=base, ctx=None, calls=[])
        self.stats = self._stats()

    def _stats(self):
        comb = self.main_full * self.cut
        return {**self.base, "FullDPS": self.other + comb, "CombinedDPS": comb}

    def install(self, mods):
        line = next((m for m in mods or [] if m.get("tag") == MANA_CAP_TAG), None)
        self.cut = 1 + line["value"] / 100 if line else 1.0
        self.stats = self._stats()

    def call(self, method, **kw):
        self.calls.append(method)
        if method == "setAssumptions":
            self.install(kw.get("mods"))
            return {"stats": self.stats}
        if method == "noFlaskDps":
            return {k: self.stats[k] for k in ("FullDPS", "CombinedDPS")}
        if method == "stats":
            return dict(self.stats)
        return {"lines": [], "skills": [], "input": {}}


def _cap(pob, held_mods):
    pob.install(held_mods)
    owner = SimpleNamespace(build=pob, mods=list(held_mods))
    main = models.Skill("Spark", group=1, spell=True, triggered=True)
    mods, notes = Assumptions.mana_cap(owner, main, {})
    line = next((m for m in mods if m.get("tag") == MANA_CAP_TAG), None)
    return (1 + line["value"] / 100 if line else 1.0), mods, notes


# FINALIZE4's build (POE2T21258's cap inputs): Mana income -978/s (Mind over Matter's drain past 36 regeneration),
# Spark 79.8 Mana/s, a 528 starting pool; Elemental Storm 65.7 DPS uncapped, Spark 154.5 at the full pace
REPRO = {"ManaRegenRecovery": -978.0, "ManaPerSecondCost": 79.8, "Mana": 528.0, "Life": 1386.0, "EnergyShield": 0.0}


@pytest.mark.parametrize("held", [0.0, 1.0])
def test_the_repro_reads_one_share_from_either_held_cut(held):
    pob = FakePob(65.7, 154.5, REPRO)
    held_mods = [models.raw_mod("DPS", "MORE", 100 * (held - 1), "Spark", tag=MANA_CAP_TAG)] if held < 1 else []
    first, mods, _ = _cap(pob, held_mods)
    second, _, _ = _cap(pob, mods)
    assert first == pytest.approx(second, abs=1e-6)  # (before: x1 from x0 held, then x0: a two-state cycle)
    assert first == pytest.approx(0.0, abs=1e-6)  # (the income is negative and the 1,800 s fight drains the pool)


def test_an_interior_share_is_a_fixed_point_too():
    # income below the spend, a starting pool that pays part of the rest: settle twice from the full pace and from x0
    base = {"ManaRegenRecovery": 50.0, "ManaPerSecondCost": 100.0, "Mana": 45_000.0, "Life": 1000.0}
    shares = []
    for held in (1.0, 0.0):
        pob = FakePob(40.0, 160.0, base)
        held_mods = [models.raw_mod("DPS", "MORE", 100 * (held - 1), "Spark", tag=MANA_CAP_TAG)] if held < 1 else []
        first, mods, _ = _cap(pob, held_mods)
        second, _, _ = _cap(pob, mods)
        assert first == pytest.approx(second, abs=1e-6)
        shares.append(first)
    assert 0 < shares[0] < 1
    assert shares[0] == pytest.approx(shares[1], abs=1e-6)


def test_the_fight_at_the_full_pace_whatever_the_cut():
    pob = FakePob(40.0, 160.0, {})
    full = flasks.fight_length(pob, None, stats=pob.stats)[0]
    pob.install([models.raw_mod("DPS", "MORE", -50.0, "Spark", tag=MANA_CAP_TAG)])
    half = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.5)[0]
    assert half == pytest.approx(full)  # (the main's 80 / 0.5 + the other 40: the full 200)
    pob.install([models.raw_mod("DPS", "MORE", -100.0, "Spark", tag=MANA_CAP_TAG)])
    unread = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.0)[0]
    assert unread >= full  # (no uncut reading: the other skills alone, the longer fight)
    read = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.0,
                               uncut=lambda: {"FullDPS": 200.0, "CombinedDPS": 160.0})[0]
    assert read == pytest.approx(full)
