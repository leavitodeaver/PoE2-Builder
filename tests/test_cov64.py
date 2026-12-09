"""COV64: item / passive lines a model already reads, marked (ledger/entries/items-cov64.yaml; NINJA1's gap list on the
fresh audit). Each reader is called with and without its line: the line moves the model's output."""
from builder.ledger import coverage, model_entry
from builder.search import models
from builder.search.models import Skill

MARKED = {
    "model-read-cov64-archon-of-undeath-offering": ["49% to gain Archon of Undeath when you create an Offering",
                                                    "(35-50)% to gain Archon of Undeath when you create an Offering"],
    "model-read-cov64-primal-bounty-dodge": ["Expend an Owl Feather when you Dodge to trigger Primal Bounty"],
}


def test_cov64_read_lines_are_marked():
    for entry, lines in MARKED.items():
        for line in lines:
            assert model_entry(line).id == entry, line
            assert coverage.ignored_line_status(line, True)[0] == "model", line


def test_cov64_archon_of_undeath_reads_the_offering_line():
    line = "49% to gain Archon of Undeath when you create an Offering"
    assert models.UNDEATH_ON_OFFERING.match(line)
    # without the line (and no Command line) the model gives nothing at all
    assert models.archon_of_undeath_model([], []) == ([], [])
    # with it the model runs: a note naming the Offering share (0 here: no Offering skill, never a flat guess)
    mods, notes = models.archon_of_undeath_model([], [line])
    assert mods == [] and notes and "Offering" in notes[0]["basis"]


def test_cov64_gem_studded_header_is_no_effect():
    line = "For each colour of Socketed Support Gem that is most numerous, gain:"
    assert coverage.ignored_line_status(line, True) == ("ledger", "no-effect-cov64-gem-studded-header",
                                                       "no effect on what's calculated")
    # (the colour lines under it are PoB's own: ModCache parses each on its MostNumerous condition)
    from pathlib import Path
    cache = (Path(__file__).resolve().parents[1] / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "ModCache.lua"
             ).read_text(encoding="utf-8")
    for colour, text in (("Red", "Hits against you have no Critical Damage Bonus"), ("Blue", "Skills have 30% less cost"),
                         ("Green", "40% less Movement Speed Penalty from using Skills while Moving")):
        row = next(l for l in cache.splitlines() if l.startswith(f'c["{colour}: {text}"]'))
        assert f"MostNumerous{colour}SocketedSupports" in row


def test_cov64_the_unread_stay_open():
    for line in ("+20% to Maximum Quality", "+25% to Maximum Quality"):  # (COVP2's ad5cfcb3: read by rares.catalyst_quality)
        assert coverage.ignored_line_status(line, True)[:2] == ("model", "model-read-covp2-breach-ring-max-quality"), line
    # (COV66: Surging Beast's second half is read since MECHC73's conditions SHIFT_AT_LEAST, TRAIN 160)
    assert coverage.ignored_line_status("being Shapeshifted for at least 8 seconds", True)[:2] == (
        "model", "model-read-cov66-surging-beast")


GEM52_READ = {  # (the manager 27 Nov 19:50, GEM52's list: stats a model already reads)
    "model-read-cov64-spark-rehit-gate": [("spark_min_time_between_target_clearing_ms", "Spark"),
                                          ("spark_min_time_between_target_clearing_ms", "Empowered Sparks")],
    "model-read-cov64-trinity-affinity-loss": [("trinity_loss_per_hit", "Trinity"),
                                               ("trinity_resonance_decay_delay_ms", "Trinity")],
    "model-read-cov64-chayula-wither": [("archon_of_chayula_withered_on_hit_for_4_seconds_%_chance",
                                         "Archon of Chayula")],
    "model-read-cov64-incinerate-fire-infusion": [("active_skill_consumes_a_fire_infusion", "Incinerate")],
}


def test_cov64_gem52_readers_are_marked():
    covered = coverage.stat_entries()
    for entry, pairs in GEM52_READ.items():
        for stat, skill in pairs:
            assert coverage.stat_covered(covered, stat, skill) == ("model", entry), (stat, skill)
    # (the stats left open: Skyfall's fall time, no fall model reads it; Trinity's 10 a second, not used)
    # (TRAIN 170 merge: MECHD17's 518cbc1bd reads Skyfall's fall time)
    assert coverage.stat_covered(covered, "comet_fall_time_ms", "Skyfall") == (
        "model", "model-mechd17-skyfall-delayed-landing")
    # (COVP3: Trinity's 10 a second is read now, conditions.affinity_sparse)
    assert coverage.stat_covered(covered, "trinity_resonance_loss_per_second", "Trinity") == (
        "model", "model-covp3-trinity-affinity-decay")


def test_cov64_gem52_readers_hold_the_game_values():
    from builder.search import conditions
    # (GrantedEffectStatSets ConstantStats, game 26650308: Spark 660 ms; Trinity 3 a hit, 8000 ms)
    assert models.SPARK_REHIT == 0.66
    assert conditions.TRINITY_LOSS == 3 and conditions.AFFINITY_DECAY_WAIT == 8.0
    assert conditions.CHAYULA_WITHER_STAT == "archon_of_chayula_withered_on_hit_for_4_seconds_%_chance"
    assert "Incinerate" in conditions.INFUSED_MAKERS and "Incinerate" in conditions.IGNITED_GROUND_MAKERS
    # the loss a hit moves the Affinity walk: a bigger loss holds less Affinity
    assert conditions.affinity_steady(0.5, 6, 3) > conditions.affinity_steady(0.5, 6, 6)


def test_cov64_blessing_of_the_moon_is_marked_and_read():
    line = "8% increased Skill Effect Duration per Enemy you've Frozen in the last 8 seconds, up to 40%"
    assert model_entry(line).id == "model-read-cov64-blessing-of-the-moon"
    assert coverage.ignored_line_status(line, True)[0] == "model"
    # the reader: nothing without the line; with it, 0 and a note without a Freeze, a Duration INC with one
    assert models.frozen_count_duration_mods([], (0.2, "x")) == ([], [])
    assert models.frozen_count_duration_mods([line], (0.0, "x"))[0] == []
    mods, _ = models.frozen_count_duration_mods([line], (0.2, "x"))
    assert mods and mods[0]["name"] == "Duration" and abs(mods[0]["value"] - 8.0) < 1e-6


def test_cov64_cadigans_epiphany_is_marked_and_read():
    from builder.search import jewels
    line = "Destroys all Augment Sockets on the item to create a Jewel Socket"
    assert model_entry(line).id == "model-read-cov64-cadigan-jewel-socket"
    assert coverage.ignored_line_status(line, True)[0] == "model"
    # the reader: on by default (no switch), the gloves' jewel socket in PoB's "Sockets: J" form
    assert jewels.CADIGAN == "Cadigan's Epiphany" and jewels.CADIGAN_SLOT == "Gloves Jewel Socket 1"
    assert callable(jewels.Jewels.cadigan_trial)
