"""MECHR32: Might of the Ossuary ("Hits ignore Physical Damage Reduction of Pinned Enemy Monsters", mechr1.ossuary_mods)
as PoB's ignore-Physical-Damage-Reduction on Hits under the boss's Pinned condition. Pure tests."""
from __future__ import annotations

from builder.search import mechr1

LINE = "Hits ignore Physical Damage Reduction of Pinned Enemy Monsters"


def test_the_line_is_a_100_chance_on_hits_while_the_boss_is_pinned():
    (mod,), (note,) = mechr1.ossuary_mods(["+5 to Strength", LINE])
    assert (mod["name"], mod["type"], mod["value"]) == ("ChanceToIgnoreEnemyPhysicalDamageReduction", "BASE", 100)
    assert mod["enemyCondition"] == "Pinned" and "Hit" in mod["modFlags"]
    assert "Pin uptime" in note["basis"] and "without a Pin x1.00" in note["play"]


def test_no_line_nothing():
    assert mechr1.ossuary_mods(["Hits ignore enemy Physical Damage Reduction"]) == ([], [])
    assert mechr1.OSSUARY_LINE.match("Hits ignore Physical Damage Reduction of Pinned Targets")  # (1.0 Target wording)
