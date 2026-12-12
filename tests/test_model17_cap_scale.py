"""R10 MODEL17 (AUDIT86 A67-178, pass 381): the Mana cost cap's paid share is ONE settle's answer, whatever cut the PoB
state holds, also where the build's scored DPS isn't a fixed share of PoB's Full DPS. d01bbf6d5 read the fight's pace
at the full pace but its scored-share scale (objective.dps / Full DPS) from the stats under the held cut, so with an
added DPS source, a side skill under the main-skill objective, or x0 held with no side skill, the share moved over 2-3
settles (up to 7% on one). Now the scale is read at the full pace too (flasks.FULL_PACE_SKIP's note). Pure: MODEL16's
stand-in PoB (tests/test_model16_cap_fixed_point.py) with an objective, AUDIT86's probe cases
(scratch/audit86/test_a86_cap_scale.py)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import flasks, models
from builder.search.assumptions import MANA_CAP_TAG, Assumptions
from tests.test_model16_cap_fixed_point import FakePob

MAIN, OTHER = 1.6e6, 4.0e5
BASE = {"ManaRegenRecovery": 50.0, "ManaPerSecondCost": 100.0, "Mana": 300.0, "Life": 1000.0}
OBJECTIVES = {
    "none": None,
    "full_x0.8": lambda s: 0.8 * s["FullDPS"],
    "full_added": lambda s: 0.8 * (s["FullDPS"] + 1.0e5),  # (an added DPS source the cut doesn't touch)
    "main": lambda s: s["CombinedDPS"],  # (the main-skill objective)
}


def _line(held):
    return [models.raw_mod("DPS", "MORE", 100 * (held - 1), "Spark", tag=MANA_CAP_TAG)] if held < 1 else []


def _settle(pob, held):
    pob.install(_line(held))
    owner = SimpleNamespace(build=pob, mods=_line(held))
    main = models.Skill("Spark", group=1, spell=True, triggered=True)
    out, _ = Assumptions.mana_cap(owner, main, {})
    line = next((m for m in out if m.get("tag") == MANA_CAP_TAG), None)
    return 1 + line["value"] / 100 if line else 1.0


@pytest.mark.parametrize("other", [0.0, OTHER])
@pytest.mark.parametrize("objective", list(OBJECTIVES))
def test_one_settle_gives_the_share_from_every_held_cut(other, objective):
    firsts = []
    for held in (1.0, 0.6, 0.3, 0.05, 0.0):
        pob = FakePob(other, MAIN, BASE)
        if OBJECTIVES[objective] is not None:
            pob.objective = SimpleNamespace(dps=OBJECTIVES[objective])
        s1 = _settle(pob, held)
        s2 = _settle(pob, s1)
        assert s2 == pytest.approx(s1, abs=1e-6), (held, s1, s2)  # (before: 0.7586 -> 0.7074 -> 0.7081 and the like)
        firsts.append(s1)
    assert max(firsts) - min(firsts) < 1e-6, firsts  # (and the same share from every held cut)
    assert 0 < firsts[0] < 1  # (the cap binds: a 300 Mana pool over a ~9 s fight)


def test_the_scale_reads_the_full_pace_stats():
    # an added source: 0.8 x (Full + 100K). At the full pace (2.0M) the scale is 0.8 x 2.1M / 2.0M = 0.84; under x0.5
    # held (1.2M) the old reading was 0.8 x 1.3M / 1.2M = 0.867
    pob = FakePob(OTHER, MAIN, {})
    pob.objective = SimpleNamespace(dps=OBJECTIVES["full_added"])
    full = flasks.fight_length(pob, None, stats=pob.stats)[0]
    pob.install(_line(0.5))
    half = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.5)[0]
    assert half == pytest.approx(full)
    pob.install(_line(0.0))
    zero = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.0,
                               uncut=lambda: {"FullDPS": 2.0e6, "CombinedDPS": 1.6e6,
                                              "stats": {"FullDPS": 2.0e6, "CombinedDPS": 1.6e6}})[0]
    assert zero == pytest.approx(full)


def test_full_pace_stats_divides_only_the_mains_dps():
    stats = {"FullDPS": 500.0, "CombinedDPS": 100.0, "TotalDPS": 80.0, "IgniteDPS": 20.0, "AverageDamage": 40.0,
             "LedgerAddedDPS": 7.0, "AlloyDPSScale": 1.1, "Minion.CombinedDPS": 9.0, "Speed": 2.0,
             "SkillDPS": [{"name": "Spark", "dps": 100.0}, {"name": "Storm", "dps": 400.0}]}
    out = flasks.full_pace_stats(stats, 0.25, "Spark")
    assert out["CombinedDPS"] == 400.0 and out["TotalDPS"] == 320.0 and out["IgniteDPS"] == 80.0
    assert out["FullDPS"] == 800.0  # (the other 400 + the main's 100 / 0.25)
    assert out["AverageDamage"] == 40.0 and out["Speed"] == 2.0  # (not multiplied by PoB's DpsMultiplier)
    assert out["LedgerAddedDPS"] == 7.0 and out["AlloyDPSScale"] == 1.1 and out["Minion.CombinedDPS"] == 9.0
    assert [e["dps"] for e in out["SkillDPS"]] == [400.0, 400.0]


def test_the_full_reading_is_in_the_bounded_cache():
    pob = FakePob(OTHER, MAIN, {})
    pob.install(_line(0.0))
    calls = []

    def uncut():
        calls.append(1)
        return {"FullDPS": 2.0e6, "CombinedDPS": 1.6e6}

    pob._stock_fights = {("old", i): {} for i in range(flasks.FIGHT_CACHE_SIZE)}
    flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.0, uncut=uncut)
    flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.0, uncut=uncut)
    assert len(calls) == 1  # (read once per PoB state)
    assert len(pob._stock_fights) <= flasks.FIGHT_CACHE_SIZE  # (A67-178's NIT 2: before, one more per uncut reading)


def test_the_row_says_the_full_pace_is_the_shortest_fight():
    pob = FakePob(OTHER, MAIN, BASE)
    owner = SimpleNamespace(build=pob, mods=[])
    main = models.Skill("Spark", group=1, spell=True, triggered=True)
    _, notes = Assumptions.mana_cap(owner, main, {})
    assert any("the shortest fight" in str(n.get("basis", "")) for n in notes), notes


class PerUsePob(FakePob):
    """(the manager 00:13) A ShowAverage main as PoB builds it: CombinedDPS = AverageDamage, per use, which the cap's
    DPS MORE doesn't multiply (CalcOffence 6265); Full DPS takes its TotalDPS = AverageDamage x Speed x the cut
    (Calcs.lua mergeFullDPSPass)."""

    def __init__(self, other, average, speed, base):
        self.average, self.speed = average, speed
        super().__init__(other, average * speed, base)

    def _stats(self):
        total = self.average * self.speed * self.cut
        return {**self.base, "ShowAverage": 1, "AverageDamage": self.average, "Speed": self.speed, "TotalDPS": total,
                "CombinedDPS": self.average, "FullDPS": self.other + total}


@pytest.mark.parametrize("objective", ["none", "full_x0.8"])
def test_a_per_use_main_reads_the_share_of_its_full_pace(objective):
    # a slow heavy skill: 2.0M a use at 0.5 uses a second (1.0M DPS at the full pace), a 400K side skill. Its per-use
    # CombinedDPS / the cut read the fight's pace far too high (before: an OVERCOUNT of the paid share)
    shares = []
    for held in (1.0, 0.6, 0.3, 0.05, 0.0):
        pob = PerUsePob(OTHER, 2.0e6, 0.5, BASE)
        if OBJECTIVES[objective] is not None:
            pob.objective = SimpleNamespace(dps=OBJECTIVES[objective])
        s1 = _settle(pob, held)
        assert _settle(pob, s1) == pytest.approx(s1, abs=1e-6)
        shares.append(s1)
    assert max(shares) - min(shares) < 1e-6, shares  # (held x1 is PoB's own full-pace reading: the ground truth)
    assert 0 < shares[0] < 1


def test_a_per_use_main_is_never_divided():
    pob = PerUsePob(OTHER, 2.0e6, 0.5, {})
    full = flasks.fight_length(pob, None, stats=pob.stats)[0]  # (1.4M DPS: the boss's pool / it)
    pob.install(_line(0.5))
    assert flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.5,
                               uncut=lambda: {"FullDPS": 1.4e6, "CombinedDPS": 2.0e6})[0] == pytest.approx(full)
    # without a full-pace reading: the reading under the cut (0.9M, the longer fight), never 0.4M + 2.0M / 0.5
    pob = PerUsePob(OTHER, 2.0e6, 0.5, {})  # (a fresh state: the one above keeps its full-pace reading cached)
    pob.install(_line(0.5))
    slow, how = flasks.fight_length(pob, None, stats=pob.stats, main_cut=0.5)
    assert slow > full and "per-use main" in how
