"""MECHD18: coverage templates of MECH-D's slices (pure: no PoB engine)."""
from builder.ledger import coverage
from builder.search import models


def test_tornado_main_slows_the_boss_for_pobs_slowed_condition():
    """tornado_slow_%_at_max_range 30: an enemy MovementSpeed INC -15 (a Unique's 50% less) with the Tornado the main."""
    for name in (models.TORNADO, models.CHAYULAS_WILL):
        mods, notes = models.tornado_slow_mods(name, 30)
        assert mods == [models.raw_mod("MovementSpeed", "INC", -15, tag="TornadoSlow", enemy=True)]
        assert notes[0]["entry"] == models.TORNADO_SLOW_ENTRY and "Slowed" in notes[0]["basis"]


def test_tornado_side_skill_is_a_labelled_zero():
    mods, notes = models.tornado_slow_mods("Spark", 30, side=True)
    assert mods == [] and notes[0]["value"] == "not counted"
    assert models.tornado_slow_mods("Spark", 30) == ([], [])
    assert models.tornado_slow_mods(models.TORNADO, 0) == ([], [])


def test_mechd18_ledger_marks_its_stats():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, models.TORNADO_SLOW_STAT, "Tornado") == ("model", models.TORNADO_SLOW_ENTRY)
    assert coverage.stat_covered(covered, "skill_moving_start_slowdown", "Snipe")[0] is not None


def test_bitter_dead_rune_slows_the_boss_at_its_corpse_limited_share():
    # 0.05 casts/s x 3 corpses = 0.15 runes/s, but only 0.04 corpses/s each of 2 skills: 0.02 runes/s -> 20% up
    mods, notes = models.bitter_rune_slow_mods(-20, 3, 0.05, "x", 0.04, 2)
    assert mods == [models.raw_mod("ActionSpeed", "INC", -4.0, tag="BitterRune", enemy=True)]
    assert notes[0]["entry"] == models.BITTER_RUNE_ENTRY
    line = "40% increased Duration of Poisons you inflict against Slowed Enemies"
    mods, notes = models.bitter_rune_slow_mods(-20, 3, 0.05, "x", 0.04, 2, texts=[line])
    assert mods[1] == models.raw_mod("EnemyPoisonDuration", "INC", -32.0, tag="BitterRune")  # 40 x (1 - 20%)
    assert "+8.0%" in notes[0]["basis"]
    full = models.bitter_rune_slow_mods(-20, 3, 0.5, "x", 5.0, 1)[0]
    assert full[0]["value"] == -20  # one rune every 10 s or more: up all fight


def test_bitter_dead_without_corpses_is_a_said_zero():
    mods, notes = models.bitter_rune_slow_mods(-20, 3, 0.5, "x", 0.0, 1)
    assert mods == [] and notes[0]["value"] == "0"


def test_bitter_dead_rune_stat_is_marked():
    assert coverage.stat_covered(coverage.stat_entries(), models.BITTER_RUNE_STAT, models.BITTER_DEAD) == (
        "model", models.BITTER_RUNE_ENTRY)


def _crossbow(**over):
    return {"EffectiveBoltCount": 4.0, "FiringRate": 4.0, "EffectiveReloadTime": 0.8, "ChanceToNotConsumeAmmo": 0,
            models.ADD_KILLS_STAT: 0.4, **over}


def test_arjuns_medal_saves_reload_time_from_the_adds_it_kills():
    medal = models.Skill("Galvanic Shards", 2, support_stats={"chance_to_load_a_bolt_on_killing_an_enemy_%": 25})
    main = models.Skill("Galvanic Shards", 2)
    factor, why, _ = models.kill_reload_share(medal, _crossbow(), main)
    # 0.4 kills x 25% = 0.1 bolts/s, each saving 0.8 / 4 s: 2% more; as a factor of the 25
    assert abs(factor * 25 - 2.0) < 1e-9 and "add kills" in why
    assert models.kill_reload_share(medal, _crossbow(**{models.ADD_KILLS_STAT: 0}), main)[0] == 0
    assert models.kill_reload_share(medal, _crossbow(ChanceToNotConsumeAmmo=100), main)[0] == 0
    assert models.kill_reload_share(medal, _crossbow(), models.Skill("Other", 3))[0] == 0


def test_arjuns_medal_is_marked():
    entry = coverage.gem_stat_pattern_entry("chance_to_load_a_bolt_on_killing_an_enemy_%", "Arjun's Medal")
    assert entry is not None and entry.id == "support-mechd18-kill-reload"


def _kulemak_build(skeletons=4):
    offering = models.Skill("Pain Offering", 3)
    skel = models.Skill("Skeletal Warrior", 4, summon={"persistent": True, "duration": 0, "limit": skeletons})
    return [offering, skel] if skeletons else [offering], {3: [models.KULEMAK]}


def test_kulemaks_dominion_adds_a_half_hit_per_cast_at_the_offerings_uptime():
    skills, supports = _kulemak_build()
    main = models.Skill("Fireball", 1, spell=True)
    mods, notes = models.kulemak_dominion_model(main, {"Cascadable", "Spell"}, skills, supports)
    assert mods[0]["name"] == "DPS" and 0 < mods[0]["value"] <= 50 and notes[0]["entry"] == models.KULEMAK_ENTRY


def test_kulemaks_dominion_needs_a_cascadable_spell_and_skeletons():
    skills, supports = _kulemak_build()
    assert models.kulemak_dominion_model(models.Skill("Boneshatter", 1), set(), skills, supports)[0] == []
    skills, supports = _kulemak_build(0)
    main = models.Skill("Fireball", 1, spell=True)
    assert models.kulemak_dominion_model(main, {"Cascadable"}, skills, supports)[0] == []
    assert models.kulemak_dominion_model(main, {"Cascadable"}, skills, {})[0:2] == ([], [])


def test_kulemaks_dominion_is_marked():
    assert coverage.stat_covered(coverage.stat_entries(), models.KULEMAK_STAT, models.KULEMAK) == (
        "model", models.KULEMAK_ENTRY)


def test_blood_of_rage_is_a_rage_source_at_the_flask_uses():
    from builder.search import conditions

    line = "Gain 8 Rage when you use a Life Flask"
    assert conditions._rage_gain(line, {"_events": {"LifeFlask": (0.25, "x")}}, True)[0] == 2.0
    assert conditions._rage_gain(line, {}, True)[0] == 0.0
