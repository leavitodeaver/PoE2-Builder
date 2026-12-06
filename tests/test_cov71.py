"""COV71 (5 Dec 2026; the coverage ranking's gem-stat "damage" slice): engine-free checks of the audit's readings and of
the new readers (models.feral_invocation_model, ...)."""

import pytest

from builder.ledger import coverage
from builder.search import models


LINKS = (
    ("energy_generated_+%", "Feral Invocation", "model-cov71-feral-invocation-visages"),
    ("feral_invocation_gain_1_energy_per_X_mana_spent", "Feral Invocation", "model-cov71-feral-invocation-visages"),
    ("generic_ongoing_trigger_maximum_energy", "Feral Invocation", "model-cov71-feral-invocation-visages"),
    ("feral_invocation_energy_cost_per_X_ms_of_base_attack_time", "SupportFeralInvocationPlayer",
     "model-cov71-feral-invocation-visages"),
    ("skill_grant_X_frenzy_charges_against_normal_and_magic_monsters", "Cull the Weak",
     "model-read-cov71-cull-the-weak-frenzy-charges"),
    ("thorns_damage_modifiers_apply_to_spell_damage", "Briarpatch", "model-cov71-briarpatch-thorns-modifiers"),
    ("curse_pacify_for_final_%_of_duration", "Kalisa's Crescendo", "model-cov71-kalisas-crescendo-pacify"),
    ("apply_unaffected_by_pacifying_curses_for_x_ms_on_curse_expiry", "Kalisa's Crescendo",
     "model-cov71-kalisas-crescendo-pacify"),
)


@pytest.mark.parametrize("stat, skill, entry", LINKS)
def test_cov71_entries_cover_their_stat_for_their_skill_only(stat, skill, entry):
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, stat, skill) == ("model", entry)
    assert coverage.stat_covered(covered, stat, "Some Other Skill") is None


def _rates(mods):
    return {m["skill"]: m["value"] for m in mods if m.get("key") == "triggerRate"}


NO_EFFECT = (
    ("spearfield_maim_slows_an_additional_%", "Spearfield", "gem-cov71-spearfield-maim-movement-slow"),
)


@pytest.mark.parametrize("stat, skill, entry", NO_EFFECT)
def test_cov71_no_effect_entries_cover_their_stat_for_their_skill(stat, skill, entry):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[1] == entry


X0 = {k: 0.0 for k in models.ENERGY_INPUTS}


def _group(**kw):
    row = {"index": 4, "level": 20, "quality": 0, "supports": [], "cap": 500.0, "cap_how": "",
           "attacks": [("Rampage", 1.0, None)]}
    row.update(kw)
    return row


def test_feral_visages_are_energy_from_mana_spent_over_100_energy_a_second_of_base_time():
    # 40 Mana a second / 20 = 2 Energy, x1.57 (level 20: 57%) = 3.14 Energy a second; a 1.0 s attack costs 100
    mods, notes, full = models.feral_invocation_model([_group()], 40.0, "test", X0, False, main_group=1)
    assert _rates(mods)["Rampage"] == pytest.approx(3.14 / 100, rel=1e-4)
    assert all(m.get("group") == 4 for m in mods)  # (group-scoped)
    assert full == {4: None}
    # quality 20 and Boundless Energy II: 57 + 20 + 45 = 122% increased; a 0.8 s attack costs 80
    mods, _n, _f = models.feral_invocation_model(
        [_group(quality=20, supports=["Boundless Energy II"], attacks=[("Rampage", 0.8, None)])], 40.0, "t", X0, False, 1)
    assert _rates(mods)["Rampage"] == pytest.approx(2 * 2.22 / 80, rel=1e-4)
    # the build's Meta-skill Energy, more, doubled
    x = dict(X0, MetaEnergy=43.0, MetaEnergyMore=50.0)
    mods, _n, _f = models.feral_invocation_model([_group()], 40.0, "t", x, True, 1)
    assert _rates(mods)["Rampage"] == pytest.approx(2 * 2.0 * 1.5 * 2 / 100, rel=1e-4)


def test_feral_no_mana_spent_or_a_visage_past_the_store_or_no_base_time_gives_nothing():
    mods, notes, full = models.feral_invocation_model([_group()], 0.0, "", X0, False, 1)
    assert _rates(mods)["Rampage"] == 0 and full == {} and notes[0]["value"] == 0
    mods, notes, full = models.feral_invocation_model([_group(attacks=[("Rampage", 6.0, None)])], 50.0, "t", X0, False, 1)
    assert _rates(mods)["Rampage"] == 0 and full == {}  # (600 Energy > the 500 store: never made)
    assert "more than the 500" in notes[0]["basis"]
    mods, notes, full = models.feral_invocation_model([_group(attacks=[("Rampage", None, None)])], 50.0, "t", X0, False, 1)
    assert _rates(mods)["Rampage"] == 0 and full == {}
    mods, notes, full = models.feral_invocation_model([_group(attacks=[])], 50.0, "t", X0, False, 1)
    assert mods == [] and full == {} and notes[0]["value"] == 0


def test_feral_visages_wait_out_a_cooldown_attack_and_the_main_group_is_not_added_twice():
    # 2000 Mana a second: 157 Energy a second / 100 = 1.57 visages, capped at one a 2 s Cooldown (patch 0.5.0)
    mods, notes, full = models.feral_invocation_model([_group(attacks=[("Rampage", 1.0, 2.0)])], 2000.0, "t", X0, False, 1)
    assert _rates(mods)["Rampage"] == pytest.approx(0.5, rel=1e-4)
    assert "Cooldown" in notes[0]["basis"]
    mods, notes, full = models.feral_invocation_model([_group(index=1)], 40.0, "t", X0, False, main_group=1)
    assert _rates(mods)["Rampage"] > 0 and full == {}


def test_feral_refund_support_halves_the_cost_at_its_chance():
    mods, _n, _f = models.feral_invocation_model([_group(supports=["Energy Retention"])], 40.0, "t", X0, False, 1)
    assert _rates(mods)["Rampage"] == pytest.approx(3.14 / (100 * (1 - 0.35 / 2)), rel=1e-4)


CULL_THE_WEAK = ("Dash to an enemy and run them through, Culling enemies if their life is low enough. If this Attack kills "
                 "at least one enemy, it grants you a Frenzy Charge, with higher Rarity monsters granting additional "
                 "Charges. Enemies around you that can be Culled will be highlighted.")


def test_cull_the_weak_frenzy_charge_a_kill_is_read_at_the_adds_kills():
    from builder.search.conditions import _charge_rate

    assert _charge_rate(CULL_THE_WEAK, "Frenzy", {"_kills": (0.5, 0.6, "adds"), "Speed": 2.0})[0] == pytest.approx(0.5)
    assert _charge_rate(CULL_THE_WEAK, "Frenzy", {"_kills": (0.0, 0.0, "a lone boss"), "Speed": 2.0})[0] == 0


def test_briarpatch_hit_takes_the_builds_unconditional_thorns_modifiers():
    lines = ["40% increased Thorns damage", "Body Armour grants 60% increased Thorns damage", "10% reduced Thorns damage",
             "20% more Thorns damage", "100% increased Thorns damage if you've Blocked Recently", "+10 to Strength"]
    added, notes = models.briarpatch_thorns_model(32.0, lines)
    assert added == pytest.approx(32.0 * (1.9 * 1.2 - 1))
    assert "Blocked Recently" in notes[0]["basis"]  # (a conditional line: named, not counted)
    assert models.briarpatch_thorns_model(0.0, lines) == (0.0, [])  # (no Briarpatch hit: nothing)
    assert models.briarpatch_thorns_model(32.0, ["+10 to Strength"]) == (0.0, [])


def test_pacify_share_counts_the_8_second_lockout():
    assert models.pacify_share(12.0) == (pytest.approx(0.3), 1)  # (0.7 x 12 = 8.4 s >= 8: every cast)
    assert models.pacify_share(6.0) == (pytest.approx(0.15), 2)  # (4.2 s < 8; 6 + 4.2 >= 8: every second cast)
    assert models.pacify_share(2.0)[1] == 5  # (4 x 2 + 1.4 = 9.4 >= 8)
    assert models.pacify_share(0.0) == (0.0, 0)
    # (COV73; RESEARCH94 R93-32 (b)) a lockout ending inside a window: the window keeps its remainder (8 -> 10 s of 10)
    assert models.pacify_share(10.0) == (pytest.approx(0.2), 1)
    assert models.pacify_share(10.0, partial=False) == (pytest.approx(0.15), 2)  # (COV71's reading, now a row)


def test_kalisas_pacify_cuts_the_boss_hits_by_the_strongest_cast_curse_share():
    mods, notes = models.kalisas_pacify_model([
        {"name": "Vulnerability", "duration": 6.0, "final": 30, "lock": 8, "how": "cast"},
        {"name": "Enfeeble", "duration": 12.0, "final": 30, "lock": 8, "how": "cast"},
        {"name": "Despair", "duration": 12.0, "final": 30, "lock": 8, "how": "aura"}])
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("DamageTakenWhenHit", "MORE", pytest.approx(-30.0))]
    assert notes[0]["value"] == pytest.approx(0.3) and "aura" in notes[0]["basis"]
    mods, notes = models.kalisas_pacify_model([{"name": "Despair", "duration": 8.0, "how": "triggered"}])
    assert mods == [] and notes[0]["value"] == 0
    assert models.kalisas_pacify_model([]) == ([], [])
