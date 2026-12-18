"""GEMR29 row 3: Foul Eye's left-out parts as rows with their DPS (the headline unchanged): the Lightless Stalker's own
spells (Eye Blast / Haunting Bolt, the game's stat sets 9333 / 9334) and The Watcher's minion explosions on the eyes'
deaths. Pure tests (a fake build)."""
from __future__ import annotations

import re

import pytest

from builder.search import models
from builder.search import r10_gemr1 as g
from tests.test_gemr28_foul_eye import _Assumptions, _Build, _Main


def test_the_stalker_spells_match_the_game_table_at_level_1():
    # GrantedEffectStatSetsPerLevel 56626 (Haunting Bolt) 10-15, 56627 (Eye Blast) 16-23 at level 1
    assert g.foul_eye_hit(1, g.STALKER_BOLT[0]) == pytest.approx(12.5)
    assert g.foul_eye_hit(1, g.STALKER_BLAST[0]) == pytest.approx(19.5)


def test_rows_carry_the_stalker_and_the_explosions_and_the_headline_is_unchanged(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "table_at", lambda name, level: 1000.0 if name == "monsterAllyLifeTable" else 0.0)
    stats = {"Speed": 2.0, "HitChance": 100}
    rows = [{"name": "Lightless Stalker", "gemLevel": 16, "minionHitMore": 2.0},
            {"name": "Foul Eye", "gemLevel": 16, "minionHitMore": 2.0}]
    mods, notes = g.foul_eye_for(_Assumptions(_Build(rows)), _Main(), stats)
    text = " | ".join(notes[0]["rows"])
    assert "Eye Blast alone" in text and "Haunting Bolt alone" in text
    blast, bolt = (float(x.replace(",", "")) for x in re.findall(r"alone each [\d.]+ s \+([\d,.]+) DPS", text))
    assert bolt > 0 and blast > 0  # (two readings of its AI: close at minion level 32)
    assert "700 Life" in text  # (1000 x the eye's LifeMultiplier 70)
    births = g.FOUL_EYE_CHANCE * 1.0 * (2.0 + g.FOUL_EYE_STALKER_HITS)
    expl = float(re.search(r"Life modifiers not read\) \+([\d,.]+) DPS", text).group(1).replace(",", ""))
    from builder.search import bosses
    armour = float(bosses.defence_vars(bosses.of(stats).name)["enemyArmour"])
    assert expl == pytest.approx(births * 70.0 * (1 - armour / (armour + 700.0)), rel=0.05)  # (10% of 700 a blast)
    assert notes[0]["value"].startswith("+") and mods[0]["name"] == "Added" + g.FOUL_EYE_INPUT
