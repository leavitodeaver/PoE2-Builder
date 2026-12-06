"""COV70 (5 Dec 2026; the coverage ranking's gem-stat "damage" slice): engine-free checks of the audit's readings and of
the new readers (models.smash_smithereens_model, ...)."""

import pytest

from builder.ledger import coverage
from builder.search import models


LINKS = (
    ("trigger_on_heavy_stun_%", "Smash to Smithereens", "model-cov70-smash-smithereens-trigger"),
    ("active_block_light_stun_threshold_+%_final", "Raise Shield", "model-cov70-raise-shield-light-stun-threshold"),
    ("support_knights_legacy_heavy_stun_threshold_+%_final_while_performing_action", "Styrn's Mountain",
     "model-cov70-styrns-mountain-heavy-stun-threshold"),
    ("support_seraphs_heart_enemy_hits_%_chance_to_treat_all_resistances_as_90%", "Seraph's Heart",
     "model-cov70-seraphs-heart-resistances"),
    ("skill_wrath_aura_shared_damage_+%_to_other_shocked_enemies_in_presence", "Fulmination",
     "model-cov70-fulmination-shared-hits"),
)
NO_EFFECT = (
    ("overcharged_spear_detonated_duration_ms", "Storm Lance", "gem-cov70-storm-lance-detonated-volley"),
)


@pytest.mark.parametrize("stat, skill, entry", NO_EFFECT)
def test_cov70_no_effect_entries_cover_their_stat_for_their_skill(stat, skill, entry):
    covered = coverage.stat_entries()
    got = coverage.stat_covered(covered, stat, skill)
    assert got is not None and got[1] == entry


@pytest.mark.parametrize("stat, skill, entry", LINKS)
def test_cov70_entries_cover_their_stat_for_their_skill_only(stat, skill, entry):
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, stat, skill) == ("model", entry)
    assert coverage.stat_covered(covered, stat, "Some Other Skill") is None


def _rate(mods):
    return next(m["value"] for m in mods if m.get("key") == "triggerRate")


def test_smash_fires_once_per_heavy_stun_of_the_boss_capped_by_its_cooldown():
    mods, notes, full = models.smash_smithereens_model(0.25, "test", [(3, 0.5)], main_group=1)
    assert _rate(mods) == pytest.approx(0.25)
    assert all(m.get("group") == 3 for m in mods)  # (group-scoped: never another copy's)
    assert full == {3: None}  # (a side group goes into Full DPS)
    assert notes[0]["value"] == pytest.approx(0.25)
    # capped at 1 / the Cooldown (PoB's, with the build's Cooldown Recovery), the base 0.5 s when PoB gives none
    assert _rate(models.smash_smithereens_model(5.0, "t", [(3, 0.8)], 1)[0]) == pytest.approx(1.25)
    assert _rate(models.smash_smithereens_model(5.0, "t", [(3, None)], 1)[0]) == pytest.approx(2.0)


def test_no_heavy_stun_no_smash_and_the_main_group_is_not_added_twice():
    mods, notes, full = models.smash_smithereens_model(0.0, "the main skill's hits build no Heavy Stun", [(3, 0.5)], 1)
    assert _rate(mods) == 0 and full == {} and notes[0]["value"] == 0
    mods, notes, full = models.smash_smithereens_model(0.4, "t", [(1, 0.5)], main_group=1)
    assert _rate(mods) == pytest.approx(0.4) and full == {}  # (the main skill's own group is already counted)


def test_smash_constants_are_the_game_values():
    assert models.SMASH_SKILL == "Smash to Smithereens"
    assert models.SMASH_COOLDOWN == 0.5  # (PoB other.lua SmashToSmithereensPlayer: cooldown = 0.5 every level)
    assert models.SMASH_CHANCE == 1.0  # (trigger_on_heavy_stun_% 100)


def test_raise_shield_raises_the_light_stun_threshold_for_its_raised_share(monkeypatch):
    from builder.search import recovery

    calls = []

    def fake(read, cadence="use"):  # (Light Stuns a second falling with the threshold, as stuns_taken's do)
        calls.append(read["StunThreshold"])
        return 300.0 / read["StunThreshold"], "fake"

    monkeypatch.setattr(recovery, "_light_stuns", fake)
    plain, _ = recovery._light_stuns_raised({"StunThreshold": 1000.0})
    assert plain == pytest.approx(0.3) and calls == [1000.0]  # (no taps: unchanged, one read)
    rate, how = recovery._light_stuns_raised({"StunThreshold": 1000.0, "_raised_share": 0.25})
    assert calls[-1] == pytest.approx(1500.0)  # (x1.5: the stat's 50% more)
    assert rate == pytest.approx(0.75 * 0.3 + 0.25 * 0.2)
    assert "raised" in how
    assert recovery.RAISED_LIGHT_STUN_MORE == 0.5  # (active_block_light_stun_threshold_+%_final 50, ShieldBlockPlayer)


def test_styrns_mountain_raises_the_supported_shield_skills_heavy_stun_threshold():
    from builder.search import recovery

    assert recovery.KNIGHTS_LEGACY_HEAVY in recovery.HEAVY_STUN_SUPPORT_STATS  # (read from the action's support stats)
    plain, _ = recovery.heavy_stun_scale([], {}, raised=True)
    scale, what = recovery.heavy_stun_scale([], {recovery.KNIGHTS_LEGACY_HEAVY: 50}, raised=True)
    assert plain == 1.0 and scale == pytest.approx(1.5) and any("Styrn" in w for w in what)
    both, _ = recovery.heavy_stun_scale([], {recovery.KNIGHTS_LEGACY_HEAVY: 50, recovery.UNBREAKABLE_HEAVY: 30})
    assert both == pytest.approx(1.5 * 1.3)  # (two "more" multipliers)


def test_seraphs_heart_lowers_each_hit_type_by_the_expected_90_percent_roll():
    mods, notes = models.seraphs_heart_model([20.0], {"Fire": 75, "Cold": 75, "Lightning": 90, "Chaos": 0})
    by = {m["name"]: m["value"] for m in mods}
    assert by["FireDamageTakenWhenHit"] == pytest.approx((0.8 + 0.2 * 0.1 / 0.25 - 1) * 100, abs=0.01)  # x0.88
    assert by["ChaosDamageTakenWhenHit"] == pytest.approx((0.8 + 0.2 * 0.1 - 1) * 100, abs=0.01)  # x0.82
    assert "LightningDamageTakenWhenHit" not in by  # (already at 90%: no change)
    assert all(m["type"] == "MORE" for m in mods) and notes
    assert models.seraphs_heart_model([], {"Fire": 75}) == ([], [])
    two, _ = models.seraphs_heart_model([20.0, 20.0], {"Fire": 0, "Cold": 0, "Lightning": 0, "Chaos": 0})
    assert two[0]["value"] == pytest.approx((1 - 0.4 + 0.4 * 0.1 - 1) * 100, abs=0.01)  # (one roll at 40%: R92-12)


def test_his_grave_command_line_is_read_by_the_bound_undead_model():
    for line in ("Grants Skill: Level 20 His Grave Command", "Grants Skill: Level 7 His Grave Command",
                 "Grants Skill: His Grave Command"):
        assert coverage.ignored_line_status(line, on_passive=False)[:2] == ("model", "model-read-cov70-his-grave-command")
    lines = [{"source": "item:Weapon 1", "text": "Grants Skill: Level 20 His Grave Command"}]
    assert models.has_grave_command(lines)


def test_fulmination_hits_the_shocked_boss_only_from_adds_hit_again_after_a_shock():
    lone, notes = models.fulmination_model(0.0, 0.0, 1000.0, 50.0, 1.0, -71.0)
    assert lone == 0 and "lone boss" in notes[0]["basis"]
    one_shot, _ = models.fulmination_model(1.0, 900.0, 1000.0, 50.0, 1.0, -71.0)
    assert one_shot == 0  # (one hit kills the add: no later hit on it while Shocked)
    gain, notes = models.fulmination_model(0.5, 2500.0, 1000.0, 50.0, 0.4, -71.0)  # (3 hits an add: 0.5 + 0.75 later)
    assert gain == pytest.approx(0.5 * 1.25 * 0.4 * 1000.0 * 0.29)  # (per use, R92-13 (COV72))
    assert "once per add, +43.5 DPS" in notes[0]["basis"]  # (COV70's reading, now a row: 0.5 x 0.75 x 0.4 x 290)
    assert models.fulmination_model(0.5, 2500.0, 1000.0, 50.0, 0.4, -71.0, forbidden={models.FULMINATION_ENTRY}) == (0.0, [])
