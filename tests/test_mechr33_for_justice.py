"""MECHR33: For Justice's "N% increased effect of Intimidate inflicted by Boosted Skills" (mechr1.boosted_intimidate_mods)
at the share of the fight the boss carries a Boosted Skill's Intimidate (conditions.boosted_intimidate_up). Pure tests."""
from __future__ import annotations

import pytest

from builder.search import conditions, mechr1, r10_models10

EFFECT = "30% increased effect of Intimidate inflicted by Boosted Skills"
CHANCE = "Boosted Skills have a 50% chance to Intimidate on hit"
STATS = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack", "Melee", "Slam"}}


def test_the_effect_at_the_boosted_intimidate_share():
    mods, (note,) = mechr1.boosted_intimidate_mods([EFFECT, CHANCE], (0.5, "probe"))
    got = {m["name"]: m for m in mods}
    assert got["DamageTaken"]["value"] == pytest.approx(1.5) and got["Damage"]["value"] == pytest.approx(-1.5)
    assert all(m["enemy"] and not m.get("enemyCondition") and m["type"] == "INC" for m in mods)
    assert "50% of the fight" in note["basis"]


def test_no_boosted_intimidate_is_zero_and_said():
    for up in (None, (0.0, "none")):
        mods, (note,) = mechr1.boosted_intimidate_mods([EFFECT], up)
        assert mods == [] and note["value"] == "x1.000"
    assert mechr1.boosted_intimidate_mods([CHANCE], (1.0, "")) == ([], [])
    # (the plain line isn't this one, nor this one the plain line)
    assert mechr1.INTIMIDATE_EFFECT_LINE.match(EFFECT) is None
    assert mechr1.BOOSTED_INTIMIDATE_EFFECT.match("20% increased effect of Intimidate") is None


def test_the_boosted_uptime_is_the_boosted_lines_own():
    share = conditions.boosted_share({"FistOfWarUptimeRatio": 20.0}, None, "Boneshatter")
    stats = {**STATS, "_boosted_share": share}
    up, how = conditions.boosted_intimidate_up([EFFECT, CHANCE, "Intimidate Enemies on Hit"], stats)
    own = conditions._debuff_source(CHANCE, "conditionEnemyIntimidated", [CHANCE], stats)[0]
    assert 0 < up == pytest.approx(own) and "Boosted Skills have" in how  # (the generic line isn't counted Boosted)
    assert conditions.boosted_intimidate_up([EFFECT, CHANCE], STATS)[0] == 0.0  # (no Boost source)


def test_the_boosted_note_no_longer_calls_it_unread():
    _, (note,) = r10_models10.boosted_mods([EFFECT, CHANCE], "Boneshatter", 0.2, "probe")
    assert "not read yet" not in note["basis"] and "mechr1.boosted_intimidate_mods" in note["basis"]
