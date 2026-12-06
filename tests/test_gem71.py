"""GEM71's pure tests (no PoB engine)."""
from __future__ import annotations

import re
from pathlib import Path

from builder.search import models
from builder.search.models import Skill

ROOT = Path(__file__).resolve().parents[1]
MINION_LUA = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Skills" / "minion.lua"


def test_sandblast_more_vs_unique_matches_vendored_pob_data():
    text = MINION_LUA.read_text(encoding="utf8")
    block = text[text.index('skills["CorpseBeetleExplode"]'):]
    block = block[:block.index("\nskills[")]
    m = re.search(r'\{ "active_skill_damage_\+%_final_vs_unique_enemies", (\d+) \}', block)
    assert m and float(m.group(1)) == models.KELARI_SANDBLAST_VS_UNIQUE


def test_kelari_beetles_count_sandblasts_more_vs_the_unique_boss():
    kelari = Skill("Kelari's Malediction", 1, corpses=True,
                   level_stats={"skill_specific_stat_description_mode": 2, "base_secondary_skill_effect_duration": 900})
    stats = {models.ADD_KILLS_STAT: 0.5, "Minion.Speed": 1.0}
    factor, how, _ = models.kelari_beetles_share(kelari, stats, main=kelari)
    # 2 beetles x 0.5 corpses/s = 1 explosion/s, each x1.4 vs the Unique boss, against PoB's 1/s
    assert factor * 2 == 40.0 or abs(factor * 2 - 40.0) < 1e-6
    assert "Unique" in how
    # no corpse source: still 0 beetles (100% less), the x1.4 doesn't change that
    factor0, _, _ = models.kelari_beetles_share(kelari, {models.ADD_KILLS_STAT: 0.0, "Minion.Speed": 1.0}, main=kelari)
    assert abs(factor0 * 2 + 100.0) < 1e-6


def test_frostflame_takes_the_strongest_ignite_as_played_with_a_weak_latch_row():
    mods, notes = models.frostflame_freeze_more([("Fireball", 20_000.0), ("Flame Wall", 5_000.0)], 1_000_000.0)
    (note,) = notes
    assert note["confidence"] == "MEDIUM"
    assert "R94-1" in note["basis"] and "5.0% for its refreshed duration" in note["basis"]
    assert "right after your strongest Ignite" in note["play"]


def test_ember_fusillade_counts_the_launch_gaps_with_the_old_reading_as_a_row():
    ember = Skill("Ember Fusillade", 1, spell=True, level_stats={models.EMBER_CAP_STAT: 10, models.EMBER_MORE_STAT: 5})
    mods, notes = models.ember_fusillade_model(ember, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1})
    new = 12.25 / 6.2 / 2.5   # 10 Embers x1.225, cycle 4 + 1.3 + 0.9 s (R95-1's x0.855 against the old 5.3 s)
    old = 12.25 / 5.3 / 2.5
    assert f"x{new:.3f}" == notes[0]["value"]
    assert f"x{old:.3f}" in notes[0]["basis"] and "R95-1" in notes[0]["basis"]
    assert "0.9 s more while all 10 launch" in notes[0]["play"]
    per, _ = models.ember_fusillades_a_second(ember, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1})
    assert abs(per - 1 / 6.2) < 1e-9


def test_scattering_calamity_has_no_launch_gap():
    hsc = Skill("His Scattering Calamity", 1, spell=True, level_stats={models.EMBER_CAP_STAT: 8, models.EMBER_MORE_STAT: 10})
    _, notes = models.ember_fusillade_model(hsc, {"Speed": 2.5, "Duration": 0.7, "ProjectileCount": 1})
    assert "no launch gap in its data" in notes[0]["basis"]
