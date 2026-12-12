"""(MECHD35; AUDIT78 A67-140, an UNDERCOUNT) a Strike boosted by Ancestral Call, and a combo's Final Strike (PoB's
BoostedAttackUptimeRatio), count as Boosted uses for "Boosted Skills have N% chance to Intimidate on hit"."""
import math

import pytest

from builder.search import conditions

BOOSTED = "Boosted Skills have a 25% chance to Intimidate on hit"
STATS = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack", "Melee", "Strike"}}


def test_ancestral_call_boosts_count():
    share = conditions.boosted_share({"AncestralCallUptimeRatio": 10.0}, None, "Boneshatter")
    assert share[0] == pytest.approx(0.1) and "AncestralCall" in share[1]  # (before: 0, "no Ancestral or Runic boost")
    full = conditions._debuff_source("Your Skills have a 25% chance to Intimidate on hit", "conditionEnemyIntimidated",
                                     [BOOSTED], STATS)[0]
    got = conditions._debuff_source(BOOSTED, "conditionEnemyIntimidated", [BOOSTED], {**STATS, "_boosted_share": share})[0]
    assert 0 < got < full and got == pytest.approx(1 - math.exp(math.log(1 - full) * 0.1))


def test_pobs_own_boosted_maximum_counts_a_final_strike():
    share = conditions.boosted_share({"BoostedAttackUptimeRatio": 100.0}, None, "Boneshatter")
    assert share[0] == pytest.approx(1.0) and "BoostedAttack" in share[1]
