"""MECHR45 row 3 (ROLES11's note, POE2T34250): the map packs' hits taken read the pack fight at the main's FULL pace, the
cost caps' own cut divided out (packs.FULL_PACE_HITS), so a Mind over Matter cap can't feed itself; kills keep the
capped clear. Pure."""
from __future__ import annotations

import pytest

from builder.search import objective, packs, recovery

TYPES = objective.RECOVERY_DAMAGE_TYPES
BASE = {recovery.MAPPING_KEY: 80.0, "enemySkillTime": 0.51, "AreaOfEffectRadius": 25, "Speed": 2.0,
        "EffectiveMovementSpeedMod": 1.3, "Life": 3000, **{f"{t}TakenHit": 1500.0 for t in TYPES}}
FULL = {**BASE, "CombinedDPS": 20_000.0}
CAPPED = {**BASE, "CombinedDPS": 2_000.0, packs.USE_SHARE: 0.1, packs.COST_SHARE: 0.1}  # (the Mana cap at x0.1)


def test_the_hits_taken_do_not_move_with_the_cost_cap_held():
    full, capped = packs.with_map_packs(FULL), packs.with_map_packs(CAPPED)
    assert full[packs.APPLIED]["fight"] == pytest.approx(capped[packs.APPLIED]["fight"])
    assert full["enemySkillTime"] == pytest.approx(capped["enemySkillTime"])
    assert capped[packs.APPLIED]["pace"] == pytest.approx(10.0)


def test_the_kills_keep_the_capped_clear():
    assert packs.kill_rate(CAPPED)[0] < packs.kill_rate(FULL)[0]  # (how fast the build really clears)
    assert packs.clear_cycle(CAPPED)["fight"] > packs.clear_cycle(CAPPED, full_pace=True)["fight"]


def test_the_combo_or_walking_share_stays_in_the_fight():
    walk = {**BASE, "CombinedDPS": 10_000.0, packs.USE_SHARE: 0.5}  # (no cost cap: time the player really spends)
    assert packs.clear_cycle(walk, full_pace=True)["fight"] == pytest.approx(packs.clear_cycle(walk)["fight"])


def test_a_cut_at_x0_or_a_minion_main_is_left_as_pob_gives_it():
    zero = {**BASE, "CombinedDPS": 5.0, packs.COST_SHARE: 0.0}
    assert packs.clear_cycle(zero, full_pace=True)["pace"] == 1.0
    minion = {**BASE, "Minion.CombinedDPS": 9_000.0, "CombinedDPS": 10.0, packs.COST_SHARE: 0.2}
    assert packs.clear_cycle(minion, full_pace=True)["pace"] == 1.0


def test_the_switch_reads_the_capped_fight(monkeypatch):
    monkeypatch.setattr(packs, "FULL_PACE_HITS", False)
    full, capped = packs.with_map_packs(FULL), packs.with_map_packs(CAPPED)
    assert capped[packs.APPLIED]["fight"] > full[packs.APPLIED]["fight"]
