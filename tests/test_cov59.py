"""COV59: the five delay rows settled by RESEARCH62 R62-4 / R62-5 (the manager, 25 Nov 18:37)."""
from builder.ledger import coverage


def test_cov59_r62_delays_are_decided():
    # (TRAIN 170 merge: MECH143's d69a8aa36 models Detonate Dead's delay; MECHB113's a6ac76184 marks every other
    # explosion_delay_ms carrier as moving no number: gem-stat-mechb113-action-distance-and-explosion-delay)
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "explosion_delay_ms", "Detonate Dead") == (
        "model", "model-mech143-detonate-dead-delay")
    for stat, skill in (("explosion_delay_ms", "Voltaic Fulmination"),
                        ("explosion_delay_ms", "Fiery Reclamation"), ("aftershock_delay_ms", "Furious Slam"),
                        ("aftershock_delay_ms", "Supercharged Slam")):
        entry = coverage.gem_stat_pattern_entry(stat, skill)
        assert entry is not None and entry.id in ("gem-cov58c-delays-keep-the-rate", "gem-cov59-delays-keep-the-rate"), \
            (stat, skill)
    # (the entry names only the researched skills; an unresearched carrier falls to MECHB113's pattern)
    assert coverage.gem_stat_pattern_entry("explosion_delay_ms", "Some Other Skill").id == (
        "gem-stat-mechb113-action-distance-and-explosion-delay")


GEM44_READ = {  # (COV59 turn 4: GEM44's offense_split2.txt rows, each checked against its reader)
    "model-read-cov59-trigger-and-charge-supports": [
        ("chance_%_to_gain_power_charges_per_combo_spent", "Ailith's Chimes"),
        ("supported_offerings_grant_you_a_powercharge_every_x_ms", "Guatelitzi's Ablation"),
        ("runic_boosted_attack_damage_%_gained_as_physical", "Fist Of Kalguur"),
        ("support_hide_of_helbrym_gain_rage_from_%_of_damage_taken", "Helbrym's Hide"),
        ("consume_armour_break_to_trigger_rune_forged_blades", "Runeforged Blades")],
    "model-read-cov59-ailment-swaps-and-aggravate": [
        ("base_bleed_chance_is_poison_chance_instead", "Malady"), ("base_poison_chance_is_bleed_chance_instead", "Malady"),
        ("support_rupture_aggravate_bleeding_on_hitting_heavy_stunned_enemy", "Rupture"),
        ("aggravate_bleeding_on_pin_chance_%", "Rusted Spikes")],
    "model-read-cov59-skill-models": [
        ("permafrost_shard_bonus_damage_delay_ms", "Ice Shards"),
        ("support_bone_shrapnel_physical_damage_equal_to_%_monster_life", "Bone Shrapnel Explosion"),
        ("skill_has_empowered_spark_support", "Empowered Sparks I"),
        ("ancestral_cry_triggers_shockwave_every_X_units_travelled", "Ancestral Cry"),
        ("pillar_of_flame_consume_ignite_to_create_X_pillars", "Flame Pillar")],
    "model-read-cov59-stun-and-ground": [
        ("runic_fortress_stun_threshold_+%_final", "Refutation"), ("stun_threshold_+%_final_while_performing_action", "Parry"),
        ("support_holy_descent_consecrated_ground_base_duration_ms", "Holy Descent")],
}


def test_cov59_gem44_readers_are_marked_and_the_unread_stay_open():
    from builder.search import assumptions, conditions, models, recovery
    assert (conditions.AILITH_CHANCE, conditions.GUATELITZI_EVERY) == (0.25, 4.0)
    assert (models.ICE_SHARDS_RAMP, models.SHRAPNEL_PERCENT, assumptions.VOLCANIC_STEP_METRES) == (2.0, 25.0, 1.2)
    assert (recovery.REFUTATION_THRESHOLD, recovery.PARRY_STUN_THRESHOLD, recovery.HELBRYM_RAGE_SHARE) == (0.5, 0.6, 0.03)
    assert "Frenzied Riposte" in models.PARRY_CONSUMERS
    covered = coverage.stat_entries()
    for entry, pairs in GEM44_READ.items():
        for stat, skill in pairs:
            assert coverage.stat_covered(covered, stat, skill) == ("model", entry), (stat, skill)
    # (GEM58 / GEM61: Frozen Locus's copy is read: frozen_locus_model's boss-hit break row is its input, credited to GEM20's
    # crystal-break entry; Grim Pillars' copy: MECHB89's grim_pillars_model reads it (every covering boss hit breaks a
    # spear), linked by COV68's model-read-cov68-grim-pillars-damage-taken)
    assert coverage.stat_covered(covered, "frost_wall_damage_taken_+%_final_from_enemies", "Frozen Locus") == (
        "model", "model-gem20-frozen-locus-crystal-breaks")
    assert coverage.stat_covered(covered, "frost_wall_damage_taken_+%_final_from_enemies", "Grim Pillars") == (
        "model", "model-read-cov68-grim-pillars-damage-taken")
    # (TRAIN 170 merge: BEAST9's aef9a7c22 reads Arctic Howl's ally Freeze buildup)
    assert coverage.stat_covered(covered, "wolf_warcry_buff_freeze_buildup_+%", "Arctic Howl") == (
        "model", "model-beast9-arctic-howl-ally-freeze")
    # (TRAIN 169 merge: Syzygy's Crushing Blow is model-mech136-syzygy's since MECH136, as test_cov62. TRAIN 170 merge:
    # BEAST9's 90f7c03f7 records Undermine's stats as an unobtainable gem's: gem-stat-beast9-undermine-unobtainable)
    assert coverage.stat_covered(covered, "cannot_inflict_maim", "Undermine") == (
        "ledger", "gem-stat-beast9-undermine-unobtainable")


def test_cov59_three_entries_name_the_audited_skills():
    covered = coverage.stat_entries()
    for stat, skill, entry in (("consume_parry_debuff_on_hit_to_gain_X_frenzy_charges", "Frenzied Riposte", "model-stats-parry-consume"),
                               ("triggered_by_charged_staff", "Charged Shockwave", "model-mechb53-charged-shockwave"),
                               ("triggered_by_staggering_palm_on_hit_with_other_skill", "Projectile",
                                "model-mechb51-staggering-palm")):
        assert coverage.stat_covered(covered, stat, skill) == ("model", entry), (stat, skill)
