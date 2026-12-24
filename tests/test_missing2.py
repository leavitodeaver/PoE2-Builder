"""MISSING2: MISSING_LIST rows U4-U15 (builder/search/missing2.py). Pure: the models, and their constants against the
game's own tables of both 1.0 builds (1.0.0c's and 1.0.1's), no PoB."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from builder.search import live_stats, missing2, models
from builder.search.assumptions import Assumptions

DATA = Path(__file__).resolve().parents[1] / "data"
BUILDS = [DATA / "game-27491293", DATA / "staging-game-27643583"]
both = pytest.mark.parametrize("folder", BUILDS, ids=lambda p: p.name)


def held(folder: Path, stat_set: str) -> dict[str, float]:
    """The stat set's constants and flags in that build's tables (skipped on a PC without the export)."""
    if not (folder / "tables" / "GrantedEffectStatSets.json").exists():
        pytest.skip(f"no export {folder.name}")
    return live_stats._constants(str(folder), stat_set)


# --- U4: Chayula's Grasp ---------------------------------------------------------------------------------------------
class FakeBuild:
    def __init__(self, group, rates):
        self.group, self.rates, self.sets = group, rates, []

    def groups(self):
        return [self.group]

    def call(self, name, **kw):
        assert name == "setRates"
        return {"sets": self.rates}

    def set_group(self, **kw):
        self.sets.append(kw)


def _group(name="Chayula's Grasp", labels=("Hands", "Crushing Vacuum"), flagged=(), now=1, main=False):
    return {"index": 2, "main": main, "enabled": True, "mainActiveSkill": 1,
            "skills": [{"name": name, "statSets": list(labels), "noDamageSets": list(flagged), "statSet": now}]}


RATES = [{"label": "Hands", "TotalDPS": 0.0}, {"label": "Crushing Vacuum", "TotalDPS": 830.0}]


def _damage_sets(group):
    a = Assumptions.__new__(Assumptions)
    a.build, a.extra_groups, a.damage_set_notes = FakeBuild(group, RATES), {}, []
    return a.damage_sets(), a.build.sets, a.damage_set_notes


def test_a_pressed_chayulas_grasp_is_scored_on_its_vacuum(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    changed, sets, notes = _damage_sets(_group())
    assert changed is True and sets == [{"index": 2, "statSet": 2}]
    assert notes[0]["value"] == "Crushing Vacuum" and "holds no damage stat of its own" in notes[0]["basis"]
    assert "base_deal_no_damage" not in notes[0]["basis"]


def test_left_alone_on_the_vacuum_as_the_main_and_for_a_skill_not_named(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    for group in (_group(now=2), _group(main=True), _group(name="Another Skill")):
        assert _damage_sets(group) == (False, [], [])


def test_a_flagged_set_keeps_its_own_reason(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    _, sets, notes = _damage_sets(_group(name="Another Skill", flagged=(1,)))
    assert sets == [{"index": 2, "statSet": 2}] and "carry base_deal_no_damage" in notes[0]["basis"]


@both
def test_the_hands_hold_no_damage_stat_and_no_flag(folder):
    hands = held(folder, "ChayulasGraspPlayer")
    assert hands["breach_hand_mine_arming_delay_ms"] == 150 and hands["breach_hand_mine_trigger_radius"] == 15
    assert "base_deal_no_damage" not in hands and not [s for s in hands if "damage" in s]
    for stat in ("spell_minimum_base_physical_damage", "spell_maximum_base_chaos_damage"):
        assert live_stats._series(str(folder), "ChayulasGraspPlayer", stat) == {}
        assert live_stats._series(str(folder), "ChayulasGraspPlacedPlayer", stat)[20] > 100


# --- U6: Bonespear Field ---------------------------------------------------------------------------------------------
@both
def test_bonespears_layout_is_the_games_numbers(folder):
    field = held(folder, "BonespearFieldPlayer")
    per_metre, fixed, cap, _, base, reach = models.HAZARD_LAYOUTS[missing2.BONESPEAR]
    assert field["spear_wall_cm_per_spear"] == pytest.approx(100 / per_metre)
    assert field["bonespear_field_maximum_active_spears"] == cap
    assert field["active_skill_base_secondary_area_of_effect_radius"] / 10 == models.HAZARD_REACH_ROWS[missing2.BONESPEAR]
    assert (fixed, base, reach) == (0.0, None, 0.0)
    blast = held(folder, "BonespearFieldHazardPlayer")
    assert blast["active_skill_impale_magnitude_+%_final"] == 300 and blast["inflict_impale_X_times_on_hit"] == 1


def test_bonespears_under_the_boss():
    main, stats = models.Skill(missing2.BONESPEAR, attack=True), {"AreaOfEffectRadius": 69}
    made = models.hazards_made(main, stats)
    assert made == 36  # 6.9 m / 0.19 m
    cone = math.pi / 4 * 6.9 ** 2
    assert models.hazards_on_boss(main, stats, 0.3)[0] == 1.0  # a small boss: PoB's one a use
    assert models.hazards_on_boss(main, stats, 1.0)[0] == pytest.approx(36 * math.pi / cone)
    assert models.hazards_on_boss(main, stats, 9.0)[0] == 36  # never more than a use makes


def test_bonespear_count_model_says_the_count_and_scales_the_damage(monkeypatch):
    main, stats = models.Skill(missing2.BONESPEAR, attack=True), {"AreaOfEffectRadius": 69}
    monkeypatch.setattr(models.bosses, "hit_radius", lambda stats, *a: (1.0, "a 1 m boss"))
    mods, notes = models.hazard_count_model(main, stats)
    count = models.hazards_on_boss(main, stats, 1.0)[0]
    assert len(mods) == 1 and missing2.BONESPEAR in str(mods[0]) and str(round(100 * (count - 1), 2))[:4] in str(mods[0])
    assert notes[0]["value"] == round(count, 2) and "Lay Bonespear Field under the boss" in notes[0]["play"]
    assert models.delayed_reaction_blast(main, stats) == missing2.BONESPEAR_REACH


def test_bonespears_stats_are_credited_to_the_layout_for_this_skill():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    for stat in ("spear_wall_cm_per_spear", "bonespear_field_maximum_active_spears"):
        assert coverage.stat_covered(covered, stat, missing2.BONESPEAR) == (
            "model", "model-read-missing2-bonespear-field-spears")
    assert coverage.stat_covered(covered, "spear_wall_cm_per_spear", "Spearfield") == (
        "model", "model-read-mechc93-spearfield-spears")
