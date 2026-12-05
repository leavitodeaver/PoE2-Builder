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
    assert mods == [] and notes and "8 s" in notes[0]["basis"] and "none lapses" in notes[0]["basis"]
    assert models.PRIMAL_TIMER == 8.0
