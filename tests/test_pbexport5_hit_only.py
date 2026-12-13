"""(PBEXPORT5, REWORK1's note via the manager 12 Dec 02:08) models.raw_mod's hit_only reaches PoB on PLAYER mods too
(ModFlag.Hit through the bridge's modFlags branch), so a hits-only MORE (GEM77's Chain take-back, Rolling Magma's bounce)
no longer scales the skill's own damage over time. Enemy mods keep their hitOnly key, as before."""
from __future__ import annotations

from builder.search import models


def test_a_player_hit_only_mod_carries_pobs_hit_flag():
    mod = models.raw_mod("Damage", "MORE", 30, skill="Rolling Magma", tag="t", hit_only=True)
    assert mod["modFlags"] == ["Hit"] and "hitOnly" not in mod
    # with other mod flags it is added once
    both = models.raw_mod("Damage", "MORE", 30, hit_only=True, mod_flags=["Hit", "Spell"])
    assert both["modFlags"] == ["Hit", "Spell"]
    assert models.raw_mod("Damage", "MORE", 30, hit_only=True, mod_flags=["Spell"])["modFlags"] == ["Spell", "Hit"]


def test_without_hit_only_and_on_the_enemy_nothing_changes():
    assert "modFlags" not in models.raw_mod("Damage", "MORE", 30, skill="Spark")
    enemy = models.raw_mod("PhysicalDamageTaken", "INC", 25, enemy=True, hit_only=True)
    assert enemy["hitOnly"] is True and "modFlags" not in enemy
