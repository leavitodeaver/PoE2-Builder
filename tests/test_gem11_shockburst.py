"""R10 GEM11 (16 Dec 2026; AUDIT95 A67-308): 1.0 Shockburst Shards' Pulse counted once a use at its own set's damage (the
LOW reading: the data's only per-fragment Pulse stat is area), the Pulse x the fragments that hit as the printed upper row,
and the Projectile part's fragments put back when the Pulse set is the calculated one (real PoB POE2T29400 / 29401). Pure."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import models
from builder.search.models import Skill

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27404403"
SHARDS = Skill("Shockburst Shards", 1, attack=True)


def _factor(mods):
    return 1 + mods[0]["value"] / 100


def test_projectile_kept_pulse_counted_once_upper_row_printed():
    # (scored on the Projectile set, its setRates row already holds the shotgun line: 4.62 fragments x 2.6 = 12.0)
    sets = [{"label": "Projectile", "TotalDPS": 12.0}, {"label": "Pulse", "TotalDPS": 2.8}]
    mods, notes = models.shock_set_model(SHARDS, "Projectile", sets, 1.0, "Shocked by a side skill", fragments=4.62)
    assert 12.0 * _factor(mods) == pytest.approx(12.0 + 2.8, abs=0.02)  # (not 12.0 + 2.8 x 4.62)
    basis = notes[0]["basis"]
    assert "once a use at its own set's damage (LOW" in basis and f"{12.0 + 2.8 * 4.62:,.1f} DPS" in basis
    assert "put back here" not in basis


def test_pulse_calculated_gets_the_projectile_fragments_back():
    # (the shotgun line isn't made while the Pulse set is calculated: the Projectile row is PoB's one fragment)
    sets = [{"label": "Projectile", "TotalDPS": 2.6}, {"label": "Pulse", "TotalDPS": 2.8}]
    mods, notes = models.shock_set_model(SHARDS, "Pulse", sets, 1.0, "Shocked by a side skill", fragments=4.62)
    assert 2.8 * _factor(mods) == pytest.approx(2.6 * 4.62 + 2.8, abs=0.02)
    assert "put back here" in notes[0]["basis"]
    # both ways round, the same total (the search's set choice no longer leans on the unread line)
    proj, _ = models.shock_set_model(SHARDS, "Projectile", [{"label": "Projectile", "TotalDPS": 2.6 * 4.62},
                                                            {"label": "Pulse", "TotalDPS": 2.8}], 1.0, "x", fragments=4.62)
    assert 2.6 * 4.62 * _factor(proj) == pytest.approx(2.8 * _factor(mods), abs=0.03)


def test_no_fragments_is_as_before():
    sets = [{"label": "Projectile", "TotalDPS": 40.0}, {"label": "Pulse", "TotalDPS": 35.0}]
    for frags in (0.0, 1.0):
        mods, notes = models.shock_set_model(SHARDS, "Pulse", sets, 0.4, "x", fragments=frags)
        assert 35.0 * _factor(mods) == pytest.approx(40.0 + 35.0 * 0.4, abs=0.02)
        assert "Upper row" not in notes[0]["basis"]


def test_the_pulse_sets_only_per_fragment_stat_is_area():
    path = OVERLAY / "Data" / "Skills" / "act_str.lua"
    if not path.is_file():
        pytest.skip("no live 1.0 overlay here")
    block = path.read_text(encoding="utf-8", errors="replace").split('skills["ShockburstShardsPlayer"]', 1)[1]
    pulse = block.split('\nskills["', 1)[0].split('label = "Pulse"', 1)[1]
    assert '"shockburst_shards_pulse_area_of_effect_+%_final_per_source_hit_count", 10' in pulse
    assert '"projectiles_can_shotgun"' not in pulse and "damage_+%_final_per" not in pulse
