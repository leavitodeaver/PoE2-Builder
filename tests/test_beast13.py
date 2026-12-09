"""BEAST13 (R10) pure checks of bridge.installBeastDamage10's reading (no PoB run).
1.0.0 line 875: Spectres / Tamed Beasts deal "approximately 25% less at gem level 10, 55% less at gem level 20, and 70%
less at gem level 30" with spells and flat added damage. PoB's hidden scaling is ally / monster damage table x 1.25 at
the minion level (2 x gem level); the note's figures are the ratio alone (the 1.25 stays on all damage)."""
from __future__ import annotations

import re

import pytest

from builder import POB_DIR
from builder.search import conditions, models

BRIDGE = POB_DIR.parents[1] / "engine" / "bridge.lua"


def tables() -> tuple[list[float], list[float], list[int]]:
    text = (POB_DIR / "src" / "Data" / "Misc.lua").read_text(encoding="utf-8")

    def row(name: str) -> list[float]:
        body = re.search(rf"data\.{name} = \{{(.*?)\}}", text, re.S).group(1)
        return [float(x) for x in body.split(",") if x.strip()]
    return row("monsterDamageTable"), row("monsterAllyDamageTable"), [int(x) for x in row("minionLevelTable")]


def test_the_notes_figures_are_the_ally_over_monster_ratio_at_the_minion_level():
    hostile, ally, minion_level = tables()
    for gem, less in ((10, 0.25), (20, 0.55), (30, 0.70)):
        level = minion_level[gem - 1] if gem <= len(minion_level) else 2 * gem
        ratio = ally[level - 1] / hostile[level - 1]
        assert abs((1 - 1 / ratio) - less) < 0.03, (gem, level, ratio)
        # with PoB's 1.25 on top the loss reads further from the note at every gem level (41 / 65 / 77%)
        assert abs((1 - 1 / (ratio * 1.25)) - less) > abs((1 - 1 / ratio) - less)


def test_the_bridge_holds_the_1_0_beast_lines():
    text = BRIDGE.read_text(encoding="utf-8")
    assert "function bridge.installBeastDamage10()" in text
    assert "bridge.installBeastDamage10()  -- (BEAST13" in text
    for mid in ("QuadrillaBossMinion1", "QuadrillaBossMinion2", "SoulCoreQuadrillaMinion",
                "ShakariMinion1_", "ShakariDuoMinion", "ShakariMinion2", "MutantBird2Minion1", "MutantBird2Minion2"):
        assert mid in text[text.index("function bridge.installBeastDamage10()"):]


# --- Soulflame Geysers (the manager's 8 Dec 20:14 ruling: every 8 s, 6 s each, aimed at the boss; rows 10 s, 0) ---

def test_soulflame_geysers_lay_a_periodic_fire_ground_at_the_boss():
    comp = [{"beast": "Flamewaller", "group": 4, "mid": "x", "mods": [models.GEYSER_MOD], "level": 80,
             "reach": (30.0, False)}]
    grounds = [g for g in models.beast_grounds(comp) if g["mod"] == models.GEYSER_MOD]
    assert len(grounds) == 1
    g = grounds[0]
    assert g["type"] == "Ignited" and g["every"] == 8.0 and g["seconds"] == 6.0 and g["reach"] is None
    base = models.beast_catalog()["mods"][models.GEYSER_MOD]["daemon"][1]["dot"]["Fire"]
    assert g["dot"]["Fire"] == pytest.approx(base * models.beast_level_scale([0.1, 0.0175, 1], 80)[0])


def test_soulflame_geysers_reach_the_boss_damage():
    comp = [{"beast": "Flamewaller", "group": 4, "mid": "x", "mods": [models.GEYSER_MOD], "level": 80}]
    grounds = models.beast_grounds(comp)
    dps, parts = conditions.beast_ground_damage({}, grounds)
    fire = [g for g in grounds if g["mod"] == models.GEYSER_MOD][0]["dot"]["Fire"]
    assert 0 < dps <= fire * 6 / 8 + 1e-6
    assert any("Soulflame" in p or "Flamewaller" in p for p in parts)
