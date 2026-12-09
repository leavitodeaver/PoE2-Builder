"""MECHD14: the coverage slice "defence / recovery / speed" gem stats (pure: no PoB engine)."""
import pytest

from builder.ledger import coverage
from builder.search import models


def test_action_stun_threshold_lowers_light_stun_time_for_the_main_skills_share():
    # a toy Light Stun reading: time lost falls as the threshold rises
    def lost_of(stats):
        return min(0.9, 1000.0 / stats["StunThreshold"] * 0.05)

    stats = {"StunThreshold": 1000.0}
    lost, how, rows = models.action_light_stun_lost(stats, 100.0, 0.8, lost_of)
    assert lost == pytest.approx(0.8 * 0.025 + 0.2 * 0.05)
    assert "100% increased Stun Threshold" in how
    assert rows[0][1] == pytest.approx(0.05) and rows[1][1] == pytest.approx(0.025)


@pytest.mark.parametrize("raise_pct, share", [(0.0, 1.0), (100.0, 0.0)])
def test_action_stun_threshold_no_stat_or_no_use_changes_nothing(raise_pct, share):
    lost, how, rows = models.action_light_stun_lost({"StunThreshold": 500.0}, raise_pct, share, lambda s: 0.04)
    assert lost == 0.04 and how == "" and rows == []


@pytest.mark.parametrize("stat, skill", [
    ("active_skill_does_not_decay_heavy_stun_during_action", "Parry"),
    ("active_skill_does_not_decay_heavy_stun_during_action", "Runic Reprieve"),
    ("active_skill_heavy_stun_decay_after_action_delay_ms", "Resonating Shield"),
    ("active_skill_stun_threshold_+%_while_performing_action", "Rolling Slam"),
    ("cannot_cause_stun_but_allow_stun_buildup", "Brink II"),
    ("skill_effect_duration_is_sundered_armour_duration", "Sunder"),
    ("chance_%_to_create_additional_remnant", "Lingering Illusion"),
    ("recovery_from_flasks_applies_to_allies_in_presence_%", "Alchemist's Boon"),
    ("remnants_affect_allies_in_presence_instead", "Selfless Remnants"),
    ("skill_cannot_be_stunned", "Tempest Bell"),
])
def test_mechd14_ledger_entries_cover_their_stats(stat, skill):
    found = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert found is not None and found[0] == "model"


def test_runic_reprieve_stun_threshold_read_by_its_heavy_stun_reader():
    """(COV77: was 'left open for its heavy stun reader'; recovery.reprieve_own_threshold now reads it)"""
    found = coverage.stat_covered(coverage.stat_entries(), models.ACTION_STUN_STAT, "Runic Reprieve")
    assert found is not None and found[0] == "model"


def test_unstunnable_main_skill_loses_no_light_stun_time_in_its_share():
    lost, how, rows = models.action_light_stun_lost({"StunThreshold": 500.0}, 0.0, 0.75, lambda s: 0.04, immune=True)
    assert lost == pytest.approx(0.25 * 0.04)
    assert "can't be Stunned" in how and rows[1][1] == 0.0
