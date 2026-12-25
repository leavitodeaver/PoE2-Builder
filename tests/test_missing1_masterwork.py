"""MISSING1 U43: Cadigan's Masterwork's random Runic Modifiers as an average, in rows of their own; never a part of a score."""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.preview import infiltrator

TABLES = Path(__file__).resolve().parents[1] / "data" / "game-27491293" / "tables"


class _Build:
    def __init__(self, rows):
        self.rows = rows

    def call(self, what, **_):
        assert what == "activeSkills"
        return {"skills": self.rows}


def _table(name):
    got = json.loads((TABLES / name).read_text(encoding="utf-8"))
    return got if isinstance(got, list) else got.get("rows") or got.get("data")


@pytest.mark.skipif(not (TABLES / "Mods.json").exists(), reason="the game tables aren't on this machine")
def test_the_pool_is_the_games_player_versions_of_the_runic_modifiers():
    stats, found = _table("Stats.json"), {}
    for mod in _table("Mods.json"):
        if (name := re.match(r"PlayerExpedition(?:Monster)?ModRune(\w+)$", mod["Id"])):
            ids = [(stats[mod[f"Stat{i}"]]["Id"], mod.get(f"Stat{i}Value")) for i in range(1, 9)
                   if isinstance(mod.get(f"Stat{i}"), int)]
            found[name.group(1)] = {k: v[0] for k, v in ids}
    assert set(found) == set(infiltrator.RUNIC_POOL) and len(found) == 25
    for name, stat in found.items():
        gain = sum(v for k, v in stat.items() if re.match(r"non_skill_base_all_damage_%_to_gain_as", k))
        assert gain == infiltrator.RUNIC_POOL[name].get("gain", 0), name
        assert stat.get("skill_speed_+%", 0) == infiltrator.RUNIC_POOL[name].get("speed", 0), name
        assert stat.get("maximum_life_%_to_gain_as_total_ward", 0) == infiltrator.RUNIC_POOL[name].get("life_as_ward", 0), name
        assert stat.get("base_cooldown_speed_+%", 0) == infiltrator.RUNIC_POOL[name].get("cooldown", 0), name


def test_the_average_at_level_18():
    damage, defence = infiltrator.masterwork_rows(SimpleNamespace(), {"TotalDPS": 100_000.0})
    # 0.52 + 2 x 0.35 + 3 x 0.13 = 1.61 modifiers of 25: 6.44% each; 90% gained in all: 5.8%, and 1.3% Skill Speed
    more = (1 + 0.0644 * 0.90) * (1 + 0.0644 * 0.20) - 1
    assert damage["value"] == f"about +{more:.1%} of your main skill's hits (+{100_000 * more:,.0f} DPS)"
    assert "outside the headline" in damage["label"] and damage["confidence"] == "LOW" == defence["confidence"]
    assert "UNVERIFIED" in damage["basis"] and "1 area of 16" in damage["basis"]
    assert defence["value"].startswith("about 3.5% of your Life as Ward")


def test_the_skills_own_level_is_read():
    level_1 = dict(zip(infiltrator.MASTERWORK_ODDS, (60, 30, 10)))
    build = _Build([{"name": "Other"}, {"name": infiltrator.CADIGANS_MASTERWORK, "gemLevel": 1, "levelStats": level_1}])
    damage, _ = infiltrator.masterwork_rows(build, {})
    assert "60 / 30 / 10% at your level 1" in damage["basis"] and "1.50 on average" in damage["basis"]
    assert "DPS)" not in damage["value"]


def test_no_score_moves(monkeypatch):
    from builder.preview import shadow

    monkeypatch.setattr(infiltrator, "allocated", lambda build: frozenset({infiltrator.GRAND_HEIST}))
    monkeypatch.setattr(shadow, "is_shadow", lambda build: False)
    monkeypatch.setattr(infiltrator, "heist_option", lambda build: infiltrator.CADIGANS_MASTERWORK)
    mods, notes = infiltrator.infiltrator_model(_Build([]), SimpleNamespace(name="Spark"), {"TotalDPS": 1000.0})
    assert mods == []
    assert sum(n["label"].startswith("Cadigan's Masterwork") for n in notes) == 2
    assert not any("GAP" in n["label"] for n in notes)
