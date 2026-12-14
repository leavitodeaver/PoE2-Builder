"""R10 GEM10 (13 Dec 2026; 1.0.0 line 916): 1.0's Shockburst Shards pulses only on a boss with a Lightning Ailment, which
it never inflicts itself (models.SHOCK_SETS, GEM19's shock_set_model). Pure: no PoB."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder import renames10
from builder.search import models
from builder.search.models import Skill

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27353744"
ENTRY = "model-gem10-shockburst-shards-pulse"


def test_shockburst_shards_pulse_counts_at_the_lightning_ailment_share():
    assert models.SHOCK_SETS["Shockburst Shards"] == ("Projectile", "Pulse", False, ENTRY)
    sets = [{"label": "Projectile", "TotalDPS": 40.0}, {"label": "Pulse", "TotalDPS": 35.0}]
    shards = Skill("Shockburst Shards", 1, attack=True)
    mods, notes = models.shock_set_model(shards, "Projectile", sets, 0.4, "a side skill Shocks")
    total = 40.0 + 35.0 * 0.4
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * (total / 40.0 - 1), abs=0.01)
    assert notes[0]["entry"] == ENTRY and "Lightning Ailment" in notes[0]["basis"]
    # scored on the Pulse set with nothing feeding it: steered to the Projectile set
    mods, _ = models.shock_set_model(shards, "Pulse", sets, 0.0, "no Shock")
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(100 * (40.0 * 0.9 / 35.0 - 1), abs=0.01)
    assert models.shock_set_model(shards, "Projectile", sets, 0.0, "no Shock")[0] == []  # (PoB's own Projectile)
    assert models.shock_set_model(shards, "Projectile", sets, 0.4, "", {ENTRY}) == ([], [])  # (a banned entry)


def test_the_1_0_row_is_not_galvanic_rounds():
    # (the crossbow pair swapped behaviour with the names: 1.0's Galvanic Rounds has no Pulse, Shockburst Shards has)
    assert not renames10.same("Shockburst Shards", "Galvanic Rounds")
    if not (OVERLAY / "Data" / "Skills" / "act_str.lua").is_file():
        pytest.skip("no 1.0 overlay here")
    text = (OVERLAY / "Data" / "Skills" / "act_str.lua").read_text(encoding="utf-8", errors="replace")
    block = text.split('skills["ShockburstShardsPlayer"]', 1)[1].split('\nskills["', 1)[0]
    assert 'label = "Projectile"' in block and 'label = "Pulse"' in block
    assert block.count('"never_shock"') == 2 and block.count('"active_skill_electrocutes_as_though_dealt_damage_+%_final", -100') == 2
    galvanic = text.split('skills["GalvanicRoundsPlayer"]', 1)[1].split('\nskills["', 1)[0] if 'skills["GalvanicRoundsPlayer"]' in text else ""
    assert 'label = "Pulse"' not in galvanic


def test_the_ledger_has_the_entry():
    from builder.ledger import entries

    assert any(e.raw.get("id") == ENTRY for e in entries())
