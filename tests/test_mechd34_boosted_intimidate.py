"""(MECHD34; TREAD3's routed OVERCOUNT, the 1.0 tree) "Boosted Skills have a N% chance to Intimidate on hit" rolls only on
the main skill's Boosted uses (conditions.BOOSTED_SUBJECT's note); "Attacks have N% chance to Maim" was already gated
to an Attack main skill (qualifies)."""
import math

import pytest

from builder.search import conditions

BOOSTED = "Boosted Skills have a 25% chance to Intimidate on hit"
STATS = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack", "Melee", "Slam"}}


def _up(stats, lines=(BOOSTED,)):
    return conditions.debuff_uptime("conditionEnemyIntimidated")(list(lines), stats)


def test_no_boosted_use_no_intimidate():
    assert _up(STATS)[0] == 0.0  # (before: every hit rolled it, ~100% up)
    assert _up({**STATS, "_boosted_share": conditions.boosted_share({}, None, "Boneshatter")})[0] == 0.0


def test_the_boosted_share_of_the_hits_rolls_it():
    full = conditions._debuff_source("Your Skills have a 25% chance to Intimidate on hit", "conditionEnemyIntimidated",
                                     [BOOSTED], STATS)[0]
    share = conditions.boosted_share({"FistOfWarUptimeRatio": 20.0}, {"Boneshatter": 0.1}, "Boneshatter")
    assert share[0] == pytest.approx(0.2) and "FistOfWar" in share[1]
    got, how = conditions._debuff_source(BOOSTED, "conditionEnemyIntimidated", [BOOSTED], {**STATS, "_boosted_share": share})
    assert got == pytest.approx(1 - math.exp(math.log(1 - full) * 0.2)) and got < full and "Boosted" in how


def test_attacks_maim_lines_still_need_an_attack_main():
    for line in ("Attacks have 25% chance to Maim on Hit", "10% chance for Attacks to Maim on Hit against Bleeding Enemies"):
        assert not conditions.qualifies(line, {"Spell", "Damage"})
        assert conditions.qualifies(line, {"Attack", "Melee"})
