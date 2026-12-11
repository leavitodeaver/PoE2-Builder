"""PBEXPORT2: GEMMAP1's hand batch for stub gems (pure: no PoB). The real-PoB proof is
scratch/pbexport2/probe/probe_batch.py (PBEXPORT2 report)."""
import sys
from pathlib import Path

import pytest

from builder.search import conditions, models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "pbexport"))

import classify_stubs as cs  # noqa: E402


def _toy_lost(stats):
    return min(0.9, 1000.0 / stats["StunThreshold"] * 0.05)


def test_unbreakable_light_stun_more_is_exact_and_stacks_with_the_increase():
    stats = {"StunThreshold": 1000.0}
    lost, how, rows = models.action_light_stun_lost(stats, 0.0, 0.5, _toy_lost, more_pct=200.0)
    assert lost == pytest.approx(0.5 * 0.05 / 3 + 0.5 * 0.05)
    assert "Unbreakable" in how and "x3.00" in how
    both, how2, _ = models.action_light_stun_lost(stats, 100.0, 1.0, _toy_lost, more_pct=200.0)
    assert both == pytest.approx(0.05 / 6) and "x6.00" in how2  # x(1 + 100%) x (1 + 200%)


def test_without_unbreakable_nothing_moves():
    plain = models.action_light_stun_lost({"StunThreshold": 1000.0}, 0.0, 0.5, _toy_lost)
    assert plain == (pytest.approx(0.05), "", [])


def test_devastate_fully_breaks_per_heavy_stun(monkeypatch):
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.25, "toy"))
    text = conditions.BREAK_STATS["fully_break_enemies_armour_on_heavy_stun"].format("1")
    per, share, full, how = conditions._armour_break_source(text, {"Speed": 1.0, "HitChance": 100})
    assert (per, share, full) == (0.0, 0.0, 0.25) and "Heavy Stun" in how


@pytest.mark.parametrize("stat", ["armour_break_physical_damage_%_dealt_as_armour_break_vs_parried_enemies",
                                  "skill_consume_frenzy_charge_to_armour_break_for_%_of_physical_damage"])
def test_outmaneuver_and_tumult_are_labelled_zero_not_read_as_plain_breaks(stat):
    text = conditions.BREAK_STATS[stat].format("25")
    per, share, full, how = conditions._armour_break_source(text, {"Speed": 1.0, "HitChance": 100, "AverageHit": 1000})
    assert (per, share, full) == (0.0, 0.0, 0.0) and "labelled" in how


def test_hand_file_maps_rime_and_excoriate_once_per_count():
    hand = cs.hand_map(ROOT / "tools" / "pbexport" / "stub_statmaps.txt")
    assert "support_winterblast_chill_effect_+%_final" in hand["SupportRimePlayer"]["mapped"]
    assert "chilled_ground_applies_%_freeze_multiplier_taken" in hand["SupportRimePlayer"]["left"]
    stat = "support_elemental_assault_melee_damage_+%_final_per_elemental_ailment_on_target"
    assert stat in hand["SupportExcoriatePlayer"]["mapped"]
    text = (ROOT / "tools" / "pbexport" / "stub_statmaps.txt").read_text(encoding="utf-8")
    block = text.split("#skill SupportExcoriatePlayer")[1].split("#skillEnd")[0]
    # one Damage MORE scaled by the count (1 + 0.1 n), never one MORE per ailment (1.1^n)
    assert block.count('mod("Damage", "MORE"') == 1
    for var in ("Ignited", "Chilled", "Frozen", "Shocked", "Electrocuted"):
        assert f'var = "{var}"' in block


def test_flow_stat_is_summed_for_the_combo_model():
    assert models.COMBO_FALLOFF_STAT in models.gem_stat_support_stats()


def test_left_only_blocks_name_our_readers():
    hand = cs.hand_map(ROOT / "tools" / "pbexport" / "stub_statmaps.txt")
    for skill, stat in (("UnbreakableSupportPlayer", models.UNBREAKABLE_LIGHT_STAT),
                        ("SupportDevastatePlayer", "fully_break_enemies_armour_on_heavy_stun"),
                        ("SupportFlowPlayer", models.COMBO_FALLOFF_STAT)):
        assert stat in hand[skill]["left"] and not hand[skill]["mapped"]


def test_run_all_leaves_out_the_image_scripts():
    # (PBEXPORT2 rehearsal 11 Dec: "all" ran passivetree / assets, which shell out for images and always error: exit 3)
    src = (ROOT / "tools" / "pbexport" / "run_export.py").read_text(encoding="utf-8")
    assert 'NOT_IN_ALL = {"passivetree", "assets"}' in src and "p.stem not in NOT_IN_ALL" in src
    regen = (ROOT / "tools" / "pbexport" / "regen_pob_data.py").read_text(encoding="utf-8")
    assert '"absent_from_game": absent' in regen
