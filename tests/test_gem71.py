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


class _FakeBuild:
    """Just what assumptions.full_life_always_hit calls."""

    def __init__(self, row_chance=None, stats_chance=None, main=True):
        self.enemy_full_life_up = (0.10, "test")
        self._group = {"index": 1, "enabled": True,
                       "gems": [{"name": "Boneshatter"}, {"name": models.FULL_LIFE_HIT_SUPPORT, "support": True}]}
        self._row, self._stats, self._main = row_chance, stats_chance, main

    def groups(self):
        return [self._group]

    def main_group(self):
        return self._group if self._main else {"index": 9}

    def call(self, name, **_):
        if name == "useRates":
            return {"rates": [{"index": 1, **({"HitChance": self._row} if self._row is not None else {})}]}
        assert name == "stats"
        return {"HitChance": self._stats} if self._stats is not None else {}


def test_heightened_accuracy_two_reads_the_main_hit_chance_when_the_row_lacks_it():
    from builder.search import assumptions
    expected = models.full_life_always_hit_more(0.10, 80.0)
    assert expected > 0
    for build in (_FakeBuild(row_chance=80.0), _FakeBuild(stats_chance=80.0)):
        mods, notes = assumptions.full_life_always_hit(build)
        assert mods and abs(mods[0]["value"] - expected) < 1e-9
    mods, notes = assumptions.full_life_always_hit(_FakeBuild(stats_chance=80.0, main=False))
    assert mods == [] and "not read" in notes[0]["value"]


CATHARSIS_RULE = {"stats": {"skill_conditional_requires_X_volatility": 20,
                            "skill_detonate_random_volatility_amount_on_use": 1}}


class _GroupsBuild:
    def __init__(self, groups, main_index):
        self._groups, self._main = groups, main_index

    def call(self, method, **_):
        return {"gems": {"Catharsis": CATHARSIS_RULE}} if method == "usageRules" else {}

    def groups(self):
        return self._groups

    def main_group(self):
        return next((g for g in self._groups if g["index"] == self._main), None)


def _group(index, full=True):
    return {"index": index, "enabled": True, "fullDPS": full, "label": f"g{index}",
            "gems": [{"name": "Spark", "support": False}, {"name": "Catharsis", "support": True}]}


def test_catharsis_is_a_volatility_requirement_allowed_on_the_main_group_only(monkeypatch):
    from builder.search import usage as usage_mod
    from builder.search.usage import Usage, requirements

    assert [r.kind for r in requirements("Catharsis", CATHARSIS_RULE)] == ["volatility"]
    monkeypatch.setattr(usage_mod, "_RULES", None)
    monkeypatch.setattr(Usage, "talisman_blockers", lambda self, name: [])
    monkeypatch.setattr(models, "catharsis_model", lambda *a, **k: ([], []), raising=False)
    assert Usage(_GroupsBuild([_group(1)], 1), None).blockers("Catharsis") == []
    side = Usage(_GroupsBuild([_group(1, full=True), _group(2)], 2), None).blockers("Catharsis")
    assert side and "outside the main skill" in side[0]
    assert Usage(_GroupsBuild([_group(1), _group(2, full=False)], 1), None).blockers("Catharsis") == []
    monkeypatch.delattr(models, "catharsis_model")
    monkeypatch.setattr(usage_mod, "_RULES", None)
    barred = Usage(_GroupsBuild([_group(1)], 1), None).blockers("Catharsis")
    assert barred and "nothing holds its uses" in barred[0]


def test_socketless_skills_match_vendored_pob_data():
    skills_dir = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Skills"
    found = set()
    for path in skills_dir.glob("*.lua"):
        text = path.read_text(encoding="utf8")
        for block in text.split("\nskills[")[1:]:
            if f'"{models.NO_SOCKETS_STAT}"' in block:
                found.add(re.search(r'name = "([^"]+)"', block).group(1))
    assert found == set(models.SOCKETLESS_SKILLS)


def test_socketless_group_names_smash_to_smithereens_groups_only():
    smash = {"gems": [{"name": "Smash to Smithereens", "support": False}, {"name": "Brutality I", "support": True}]}
    assert models.socketless_group(smash)
    assert not models.socketless_group({"gems": [{"name": "Boneshatter", "support": False}]})
    assert not models.socketless_group(None)


def test_freezing_mark_makes_every_hit_a_primed_freeze_use_while_marked():
    rate, how = models.freezing_mark_primed(5.0, 0.2)
    assert rate == 5.0 and "re-marked" in how
    rate, _ = models.freezing_mark_primed(5.0, 1 / 28)  # a Mark every 28 s: half the 14 s windows
    assert abs(rate - 2.5) < 1e-9
    assert models.freezing_mark_primed(5.0, 0.0)[0] == 0.0
    # into primed_refill: a 10 s refill with a hit every 0.2 s Freezes 0.1 s (on average) after the bar reaches 70%
    assert abs(models.primed_refill(10.0, 5.0) - 7.1) < 1e-9


def test_freezing_mark_primed_line_is_on_its_vendored_set():
    text = (ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Skills" / "act_int.lua").read_text(encoding="utf8")
    block = text[text.index('skills["FreezingMarkPlayer"]'):]
    block = block[:block.index("\nskills[")]
    assert f'"{models.FREEZING_MARK_PRIMED_STAT}"' in block and 'name = "Freezing Mark"' in block
