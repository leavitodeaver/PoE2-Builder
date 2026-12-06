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
