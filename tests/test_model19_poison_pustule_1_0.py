"""R10 MODEL19 (GAP5's FOR-the-manager 1; the manager 06:09 (4)): 1.0 reworks Poison Spores into a support whose Plant
attacks trigger "Poison Pustule" (its own skill and set, 1 s cooldown). PoB scores it at its trigger rate (0.98/s on the
real bridge over the 1.0 data, POE2T21265 / 21266), the game allows one Pustule per enemy (game 27335028
poison_spore_support.csd): models.pustule_cap now reads the 1.0 name, x0.068 at the 15 s fuse without Poison (was x1:
an OVERCOUNT x15). Pure: the probe's row."""
from __future__ import annotations

import pytest

from builder.search import models

ROW = {"name": "Poison Pustule", "index": 1, "active": 2, "speed": 0.97751710654936, "detonationTime": 15,
       "detonationTimeMod": 1, "cooldown": 1.023, "repeats": 1}
GROUPS = {1: {"index": 1, "gems": [{"name": "Toxic Growth", "level": 20}, {"name": "Poison Spores", "level": 1,
                                                                           "support": True}]}}


def test_the_1_0_pustule_is_found_by_its_own_set():
    skills = [models.Skill.of({"name": "Toxic Growth", "group": 1, "statSet": "Pustules"}),
              models.Skill.of({"name": "Poison Pustule", "group": 1, "statSet": "Poison Pustule"})]
    assert models.pustule_groups(skills, models.PUSTULE_SKILL_1_0) == [1]
    assert models.PUSTULE_SKILL_1_0 in models.PUSTULE_SKILLS
    assert models.pustule_groups(skills, models.PUSTULE_SKILL) == []  # (0.5's name: none over the 1.0 data)


def test_the_1_0_pustule_reads_the_spores_level_table(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = models.pustule_rates_1_0([ROW], models.PUSTULE_SKILL_1_0, [1], GROUPS)
    assert rows[0]["pustuleExpirePer"] == pytest.approx(11.65)  # (the supported gem's level 20)
    assert "gem level 20" in rows[0]["_level10"]


def test_one_pustule_a_fuse_on_the_boss(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = models.pustule_rates_1_0([ROW], models.PUSTULE_SKILL_1_0, [1], GROUPS)
    mods, notes = models.pustule_cap(rows, models.PUSTULE_SKILL_1_0, 0.0, 0.3, None)
    dps = next(m for m in mods if m.get("name") == "DPS")
    assert dps["skill"] == "Poison Pustule"
    assert 1 + dps["value"] / 100 == pytest.approx(1 / 15 / ROW["speed"], abs=1e-3)
