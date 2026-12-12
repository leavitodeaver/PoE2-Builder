"""GAP5 (R10): code that looks things up by a 0.5 name finds the same thing under its 1.0 name (PoB's 1.0 data, checked
on real PoB over the overlay: POE2T21210, scratch/gap5/names_probe.py). Pure tests; the bridge's name fix over the 1.0
data is tests/test_gap5_engine.py."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]


def _mirage(meta: str) -> tuple[list[dict], list[dict], set[int]]:
    skills = [models.Skill(meta, group=2), models.Skill("Lightning Arrow", group=2, attack=True),
              models.Skill("Spark", group=1, spell=True)]
    return models.mirage_model(skills, skills[2], {meta: (20, 0)})


def test_projected_mirage_is_priced_as_mirage_archer():
    old, new = _mirage("Mirage Archer"), _mirage("Projected Mirage")
    assert old[0] and old[2] == {2}
    assert [{k: v for k, v in m.items() if k != models.PLAYER_TIME_KEY} for m in new[0]] == \
           [{k: v for k, v in m.items() if k != models.PLAYER_TIME_KEY} for m in old[0]]
    assert new[2] == old[2]
    assert [n["value"] for n in new[1]] == [n["value"] for n in old[1]]
    assert any("Projected Mirage" in n["label"] for n in new[1])


def test_the_mirage_tables_know_both_names():
    assert set(models.MIRAGE_ARCHER_NAMES) == {"Mirage Archer", "Projected Mirage"}
    for name in models.MIRAGE_ARCHER_NAMES:
        assert name in models.MIRAGE_METAS
        assert models.mirage_duration(name, 20, 0) == pytest.approx(6.0)  # (1.0 file: 6000 ms at 20, as 0.5)


def test_compound_fracture_aggravates_as_rupture(monkeypatch):
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.05, "20 s cycle"))
    stats = {"Speed": 2.0, "HitChance": 100.0}
    old = models.aggravate_cycles({"Rupture"}, stats)
    new = models.aggravate_cycles({"Compound Fracture"}, stats)
    assert old and new == old
    assert models.aggravate_cycles({"Rusted Spikes"}, {**stats, "PinBuildupAvg": 0.0})[0][0] == models.RUSTED_SPIKES


def test_kelaris_judgement_releases_its_channel_under_both_spellings():
    assert {"Kelari's Judgment", "Kelari's Judgement"} <= models.BURGEON_RELEASE


def test_elemental_armament_iii_entry_names_its_1_0_gem_not_the_skill_gem():
    rows = yaml.safe_load((ROOT / "ledger/entries/supports-translated.yaml").read_text(encoding="utf-8"))
    rows = rows.get("entries", rows) if isinstance(rows, dict) else rows
    (entry,) = [r for r in rows if r.get("id") == "support-elemental-armament-per-ailment"]
    assert "Elemental Confluence" in entry["skill"] and "Elemental Conflux" not in entry["skill"]


def test_the_bridge_strips_only_an_empty_template_suffix():
    text = (ROOT / "engine/bridge.lua").read_text(encoding="utf-8")
    assert 'effect.name:gsub("%s*%(%s*%)%s*$", "")' in text
    assert "if BRIDGE_DATA10 and data and data.skills then" in text
