"""BEAST8 (5 Dec 2026): coverage links for BEAST's ground (ledger/entries/models-beast8.yaml). Engine-free."""
from builder.ledger import model_entry
from builder.ledger.coverage import ignored_line_status, stat_covered, stat_entries
from builder.search import models

GREUST = "Companions deal 10% more Damage for each different type of dead Companion you have"


def test_the_greust_line_is_read_by_the_dead_companion_model():
    entry = model_entry(GREUST)
    assert entry is not None and entry.id == "model-read-beast8-greust" and entry.raw["model"] == "companion_dead_type"
    assert ignored_line_status(GREUST, False)[:2] == ("model", "model-read-beast8-greust")
    assert models.GREUST_LINE.match(GREUST)  # the entry and the model read the same line


def test_gem_stats_are_covered_for_their_own_skills_only():
    covered = stat_entries()
    cases = {("skill_hyena_cackle_size", "Cackling Companions"): "model-beast8-hyena-cackle-count",
             ("support_executioner_gain_one_rare_monster_mod_on_kill_ms", "Behead I"): "model-beast8-stolen-rare-mods",
             ("support_executioner_gain_two_rare_monster_mod_on_kill_ms", "Behead II"): "model-beast8-stolen-rare-mods",
             ("support_executioner_gain_two_rare_monster_mod_on_kill_ms", "Einhar's Beastrite"):
                 "model-beast8-stolen-rare-mods",
             ("owl_feather_buff_timer_ms", "Primal Bounty"): "model-beast8-owl-feather-timer"}
    for (stat, skill), entry in cases.items():
        assert stat_covered(covered, stat, skill) == ("model", entry), (stat, skill)
    assert stat_covered(covered, "skill_hyena_cackle_size", "Summon Wolf") is None


def test_the_hyena_count_is_the_minion_limit():
    skill = models.Skill(name="Cackling Companions", group=7, summon={"limit": 9, "persistent": True})
    count, how, _ = models.minion_alive_count(skill)
    assert count == 9 and "minion limit 9" in how


def test_primal_bounty_says_the_empowerment_never_lapses_and_moves_nothing():
    main = models.Skill(name="Rapid Shot", group=1)
    texts = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"]
    mods, notes = models.primal_bounty_model(main, {"Projectile"}, texts, uses=3.0, projectiles=1.0)
    from builder import rules10

    # (TRAIN171) under 1.0 MECHB118 adds the Empowered uses' Extra Cold (1.0.0 line 739): that line alone; 0.5 moves nothing
    cold = [m for m in mods if m.get("line") == "Gain 1% of Damage as Extra Cold Damage"]
    assert (len(cold) == 1 and len(mods) == 1) if rules10.on() else mods == []
    assert notes and "8 s" in notes[0]["basis"] and "none lapses" in notes[0]["basis"]
    assert models.PRIMAL_TIMER == 8.0


def test_primal_strikes_stampede_widens_with_the_builds_area():
    rows = {"Spirits": (1000.0, 2.0)}
    base, how0 = models.primal_spirits(rows, 1.0, radius=0.3)
    wide, how = models.primal_spirits(rows, 1.0, radius=0.3, width=2.2)
    assert base == models.primal_spirits(rows, 1.0, radius=0.3, width=1.8)[0]
    # (2 x 0.3 + 1.8) / 1.6 = 1.5 -> (0.6 + 2.2) / 1.6 = 1.75 of the stampede, at +50%
    assert round(base / 500, 6) == 2 + 1.5 * 1.5 and round(wide / 500, 6) == 2 + 1.75 * 1.5
    assert "2.20 m wide" in how and "wide" not in how0


def test_the_combo_model_reads_the_spirits_set_area():
    sets = [{"label": "Normal Strikes", "TotalDPS": 1000, "Speed": 2},
            {"label": "Spirits", "TotalDPS": 1000, "Speed": 2, "AreaOfEffectRadiusSecondary": 22},
            {"label": "Final Strike", "TotalDPS": 1000, "Speed": 2}]
    plain = [dict(s) for s in sets]
    plain[1].pop("AreaOfEffectRadiusSecondary")
    wide = models.combo_sequence_model("Primal Strikes", "Normal Strikes", sets, shocked=1.0, radius=0.3)[1][0]
    base = models.combo_sequence_model("Primal Strikes", "Normal Strikes", plain, shocked=1.0, radius=0.3)[1][0]
    assert float(wide["value"][1:]) > float(base["value"][1:]) and "2.20 m wide" in wide["basis"]


def test_rite_of_passage_random_spirit_is_its_charm_entry():
    for line in ("Possessed by a random Spirit for 20 seconds on use", "Possessed by Spirit Of The Owl for 20 seconds on use"):
        status, entry, _ = ignored_line_status(line, False)
        assert (status, entry) == ("ledger", "uniques-rite-of-passage"), line


def test_azmerian_swarms_from_killed_ailing_adds():
    base = models.faerie_fire_model(1.0, 0.5, 0.0, "Ignited 50%")
    more = models.faerie_fire_model(1.0, 0.5, 0.0, "Ignited 50%", kills=0.2, kills_how="adds")
    assert more[1][0]["value"] > base[1][0]["value"]
    # 1 hit/s x 10% x 50% + 0.2 kills/s x 100% x 50% = 0.15 swarms/s
    assert "0.050 swarms/s at 10% of hits + 0.100/s from kills" in more[1][0]["basis"]
    assert "+ 0 from kills" in base[1][0]["basis"]
    assert models.faerie_fire_model(0.0, 0.0, 0.0, kills=1.0)[0] == []  # no ailing enemies: no swarms
    covered = stat_entries()
    assert stat_covered(covered, "skill_grants_%_chance_to_summon_azmerian_swarm_on_kill_affected_by_elemental_ailment",
                        "Azmerian Swarms") == ("model", "model-beast8-azmerian-swarm-on-kill")


def test_enemy_count_caps_and_the_zero_grenade_stat_are_covered():
    covered = stat_entries()
    for stat, skill, entry in (
            ("elemental_sundering_number_of_explosion_allowed", "Elemental Sundering", "gem-stat-beast8-enemy-count-caps"),
            ("explosive_concoction_number_of_secondary_projectiles", "Explosive Concoction",
             "gem-stat-beast8-enemy-count-caps"),
            ("grenade_indirect_explosion_damage_+%_final", "Explosive Shot", "gem-stat-beast8-grenade-indirect-zero")):
        assert stat_covered(covered, stat, skill) == ("ledger", entry), stat
    assert len(models.SUNDERING_SETS) == 3  # one boss carries at most these three ailments: under the cap of 20


def test_other_target_stats_are_covered():
    covered = stat_entries()
    # (BEAST11, AUDIT62 A62-40: Herald of Plague's Hinder moved to its own model entry)
    assert stat_covered(covered, "hinder_chance_%_on_spreading_poioson", "Herald of Plague") == (
        "model", "model-beast11-herald-plague-hinder")
    for stat, skill in (("lightning_spear_additional_number_to_split_when_charged", "Lightning Spear"),
                        ("projectiles_can_split_from_terrain", "Lightning Spear"),
                        ("modifiers_to_number_of_projectiles_instead_apply_to_number_of_targets_projectile_pierces",
                         "Soaring Midnight")):
        assert stat_covered(covered, stat, skill) == ("ledger", "gem-stat-beast8-other-targets-only"), stat
    assert "Soaring Midnight" not in models.SHOTGUN_SKILLS and "Soaring Midnight" not in models.SEQUENCE_SKILLS


def test_font_radii_are_covered():
    covered = stat_entries()
    assert stat_covered(covered, "font_of_blood_radius", "Font of Blood") == ("ledger", "gem-stat-beast8-font-radius")
    assert stat_covered(covered, "font_of_mana_radius", "Font of Mana") == ("ledger", "gem-stat-beast8-font-radius")
