"""MECHR63 row 4: Void Illusion's explosion on the 1.0 data (its own unnamed skill), and its twin Shadow Illusion (Gloomform)."""

from __future__ import annotations

import math

import pytest

from builder.search import assumptions, models


class Build:
    """A stand-in: one group per (name, spawn id, blast id, ticked), PoB's rows as the 1.0 data gives them."""

    def __init__(self, *groups):
        self.rows = {i: g for i, g in enumerate(groups, 1)}

    def groups(self):
        return [{"index": i, "enabled": True, "fullDPS": ticked, "gems": [{"name": name}],
                 "skills": [{"name": name, "id": name.replace(" ", "") + "Player"}, {"name": copy_name, "id": copy_id}]
                 + ([{"name": "", "id": blast_id}] if blast_id else [])}
                for i, (name, copy_name, copy_id, blast_id, ticked) in self.rows.items()]

    def call(self, method, **kw):
        if method == "useRates":
            one, active = self.rows[kw["indices"][0]], kw["actives"][0]
            if active == 1:
                return {"rates": [{"cooldown": 0, "speed": 0}]}
            if active == 2:  # (0.5: the copy's row holds the explosion's damage)
                return {"rates": [{"cooldown": 4.0, "speed": 0.25, "TotalDPS": 0.0 if one[3] else 100.0, "duration": 2.0}]}
            return {"rates": [{"cooldown": 0, "speed": 1.0, "TotalDPS": 400.0, "AverageHit": 420.0}]}
        return {}


VOID = ("Void Illusion", "Void Illusion", "VoidIllusionSpawnPlayer", "ExplodeVoidIllusionPlayer")
SHADOW = ("Shadow Illusion", "", "ShadowIllusionSpawnPlayer", "ExplodeShadowIllusionPlayer")


@pytest.fixture(autouse=True)
def fight(monkeypatch):
    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {})
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(models, "roll_cadence", lambda stats=None, reliant=False: (4.0, "a roll every 4 s"))
    monkeypatch.setattr(models, "boss_use_every", lambda stats=None: (2.0, "a use every 2 s"))
    monkeypatch.setattr(assumptions.mechr1, "void_shade_seconds", lambda build, row: (2.0, ""))
    monkeypatch.setattr(assumptions.rules10, "on", lambda value=None: True)


@pytest.mark.parametrize("skill", [VOID, SHADOW])
def test_the_1_0_explosion_counts_at_the_destroyed_copies_and_pobs_row_goes(skill):
    ticked, _, notes = assumptions.void_illusion(Build((*skill, True)), {})
    outside, _, plain = assumptions.void_illusion(Build((*skill, False)), {})
    rate = models.copies_destroyed(4.0, 2.0, 2.0, 4.0, dodge_gap=4.0)
    assert ticked == outside == pytest.approx(400.0 * rate) and 0 < rate < 0.25
    assert notes[-1]["entry_cut"] == {"": 400.0} and plain[-1]["entry_cut"] == {}  # (PoB's row has no name; POE2T37135)
    assert notes[-1]["label"].startswith(skill[0])


def test_the_0_5_data_reads_the_copys_own_row_as_before():
    dps, _, notes = assumptions.void_illusion(Build(("Void Illusion", "Void Illusion", "VoidIllusionSpawnPlayer", None, True)), {})
    assert dps == pytest.approx(400.0 * models.copies_destroyed(4.0, 2.0, 2.0, 4.0, dodge_gap=4.0))
    assert notes[-1]["entry_cut"] == {"Void Illusion": 100.0}


def test_both_illusions_add_and_the_rolls_are_paid_once(monkeypatch):
    monkeypatch.setattr(models, "roll_cadence", lambda stats=None, reliant=False: (0.0, "no rolls"))
    main = models.Skill(name="Boneshatter")
    one, mods, _ = assumptions.void_illusion(Build((*VOID, False)), {}, main)
    both, paid, _ = assumptions.void_illusion(Build((*VOID, False), (*SHADOW, False)), {}, main)
    assert one > 0 and len(mods) == len(paid) == 1
    # (A67-616: both Shades stand the same 2 s, a boss use every 2 s: the first use takes one, a second one the other)
    assert both == pytest.approx(one * ((1 - math.exp(-1)) + (1 - 2 * math.exp(-1))) / (1 - math.exp(-1)), rel=1e-3)


def test_no_illusion_adds_nothing():
    assert assumptions.void_illusion(Build(), {}) == (0.0, [], [])
