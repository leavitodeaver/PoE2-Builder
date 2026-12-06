"""RAMP14 (coverage, the gem-stat "behaviour" slice shared): each stat the RAMP14 entries close is covered for its
skills, and each model moves its number. Engine-free (the bridge half: test_engine_ramp14.py)."""
import pytest

_TREE = __import__("pathlib").Path(__file__).resolve().parents[1]  # (the test's own tree: a probe server runs from its own folder)

from builder.ledger import coverage
from builder.search import models

PUSTULE_STATS = ["pustules_grow_as_though_dealing_X_poison_damage_per_minute_when_wet",
                 "toxic_pustule_duration_expires_1%_faster_per_x_stored_poison_damage_multiplied_by_sixty",
                 "toxic_pustule_burst_base_radius_+1_per_x_stored_poison",
                 "toxic_pustule_max_additional_burst_base_radius_+"]
BATCH1 = [(s, k, "model") for s in PUSTULE_STATS for k in ("Toxic Growth", "Poison Spores", "Toxic Domain")]


@pytest.mark.parametrize("stat, skill, status", BATCH1)
def test_ramp14_batch1_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == status and "ramp14" in got[1], got


L20 = {"speed": 1.2, "detonationTime": 15.0, "storedPoisonPerPercent": 969, "storedPoisonMaxMore": 300,
       "pustuleGrowPerMinute": 11650, "pustuleExpirePer": 466, "pustuleRadiusPer": 9691, "pustuleRadiusMax": 15,
       "pustuleLimit": 5}


def head(name, poison, share, rates=(L20,)):
    mods, notes = models.pustule_growth_model(list(rates), name, poison, share, 1.0)
    return (1 + mods[0]["value"] / 100) if mods else 1.0, notes


def test_the_fuse_runs_faster_as_poison_is_stored():
    assert models.pustule_fuse_with_store(0.0, 15.0, 27960) == 15.0
    t = models.pustule_fuse_with_store(20000.0, 15.0, 27960)
    assert t == pytest.approx(14.3, abs=0.05)
    assert t + 20000.0 * t * t / (200 * 27960) == pytest.approx(15.0)


def test_overgrown_growth_moves_toxic_growth():
    none, _ = head("Toxic Growth", 50000.0, 0.0)  # (ground Pustules: the boss's Poison doesn't reach them, R26-79)
    half, notes = head("Toxic Growth", 0.0, 0.5)
    full, _ = head("Toxic Growth", 0.0, 1.0)
    assert none == pytest.approx(1.0)
    assert half == pytest.approx(1.015, abs=0.002) and full == pytest.approx(1.031, abs=0.002)
    assert "UNVERIFIED" in notes[0]["basis"] and "x1.49" in notes[0]["basis"]  # (the other expiry unit's row)


def test_the_sooner_burst_moves_poison_spores_at_the_cap():
    spores, notes = head("Poison Spores", 20000.0, 0.0)
    assert spores == pytest.approx(1.037, abs=0.002)
    slow, _ = head("Poison Spores", 20000.0, 0.0, ({**L20, "speed": 0.05},))  # (under the one-a-fuse cap: no more bursts)
    assert slow < 1.0  # (each burst holds less stored, none added)
    assert "no effect on a lone boss" in notes[0]["basis"]


def test_the_wider_burst_reaches_the_boss_in_whole_steps():
    rows = {**L20, "pustuleRadiusPer": 100}  # (a cheap step: the growth alone reaches the 1.5 m maximum)
    wide, _ = head("Toxic Growth", 0.0, 1.0, (rows,))
    narrow, _ = head("Toxic Growth", 0.0, 1.0)
    assert wide > narrow * 1.5


def test_no_rates_no_model():
    assert models.pustule_growth_model([], "Toxic Growth", 0.0, 1.0, 1.0) == ([], [])


def test_ramp14_batch2_covered():
    got = coverage.stat_covered(coverage.stat_entries(), "lightning_rod_number_of_chains_allowed", "Lightning Rod")
    assert got is not None and got[0] == "model" and "ramp14" in got[1], got


def test_the_eight_chains_cap_the_rod_bursts():
    bursts, up = models.rod_chain_bursts(3.0, 3, 2, 0.5)
    assert up == 10 and bursts == pytest.approx(4.0)  # (0.5 Rods a second x 8 chains each)
    assert models.rod_chain_bursts(3.0, 3, 2, 0.5, rod_chains=16)[0] == pytest.approx(8.0)
    assert models.rod_chain_bursts(0.3, 3, 2, 0.5)[0] == pytest.approx(2.7)  # (few hits: the beams bind)
    assert models.rod_chain_bursts(3.0, 3, 2, 0.02)[0] == pytest.approx(0.16)  # (0.4 Rods up)
    assert models.rod_chain_bursts(3.0, 3, 2, 0.0) == (0.0, 0.0)


def test_the_rod_bursts_are_added_for_a_beam_maker_only():
    la, rod = models.Skill(name="Lightning Arrow"), models.Skill(name="Spark")
    mods, notes = models.rod_burst_model(la, 3.0, 3, 2, 0.5, 5000.0, "test")
    assert models.added_total(mods) == pytest.approx(20000.0) and "8 times" in notes[0]["basis"]
    assert models.rod_burst_model(rod, 3.0, 3, 2, 0.5, 5000.0, "test") == ([], [])
    assert models.rod_burst_model(la, 3.0, 3, 2, 0.0, 5000.0, "test") == ([], [])


BATCH3 = [("cannot_chain_to_previous_targets", "Coursing Current"),
          ("projectile_only_collide_with_wet_targets", "Coursing Current"),
          ("spread_contagion_base_radius_when_using_corpse", "Detonate Dead"),
          ("spread_contagion_base_radius_when_using_corpse", "Decompose"),
          ("skill_is_not_considered_a_skill", "Abyssal Apparition")]


@pytest.mark.parametrize("stat, skill", BATCH3)
def test_ramp14_batch3_marked(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and "ramp14" in got[1], got


def _pob_const(skill: str, stat: str) -> float:
    """A constant stat of a skill in PoB's skill data (Data/Skills/*.lua)."""
    import pathlib
    import re
    for f in (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Skills").glob("*.lua"):
        text = f.read_text(encoding="utf-8")
        start = text.find(f'skills["{skill}"] = {{')
        if start < 0:
            continue
        end = text.find('\nskills["', start + 10)
        m = re.search(r'\{ "' + re.escape(stat) + r'", (-?\d+) \}', text[start:end if end > 0 else len(text)])
        assert m, (skill, stat)
        return float(m.group(1))
    raise AssertionError(skill)


def test_the_djinn_constants_match_pobs_skill_data():
    assert models.KNIVES == _pob_const("KnifeThrowSandDjinn", "djinn_knife_throw_number_of_knives_created")
    assert models.JUDGMENT_STAGES == _pob_const("HandSlamSandDjinn", "sand_djinn_hand_slam_maximum_number_of_stages")
    assert models.BRAND_LIMIT == _pob_const("LivingBombFireDjinn", "living_bomb_base_number_of_bombs_allowed")
    cw = "apply_X_stacks_of_critical_weakness_on_hit"
    assert models.CW_KELARI == _pob_const("SummonSandDjinnPlayer", cw)
    assert models.CW_CLONE == _pob_const("ExplosiveTeleportSandDjinn", cw)
    assert models.CW_JUDGMENT == _pob_const("HandSlamSandDjinn", cw)
    assert models.CW_BEETLE == _pob_const("CorpseBeetleExplode", cw)


@pytest.mark.parametrize("stat, skill", [
    ("djinn_knife_throw_number_of_knives_created", "Kelari's Brutality"),
    ("sand_djinn_hand_slam_maximum_number_of_stages", "Kelari's Judgment"),
    ("living_bomb_base_number_of_bombs_allowed", "Ruzhan's Brand"),
    ("apply_X_stacks_of_critical_weakness_on_hit", "Kelari's Deception"),
    ("apply_X_stacks_of_critical_weakness_on_hit", "Sandblast")])
def test_ramp14_minion_batch_covered(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and "ramp14" in got[1], got
