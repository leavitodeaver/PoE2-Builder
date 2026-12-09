"""MECHC72: Duality's Finality (models.FINALITY's note). Pure: no PoB."""
import pytest

from builder.search import models

LINE = "Gain Finality for 0.5 seconds per Combo expended when using Skills"
RUNE = "Gain Finality for 0.2 seconds per Combo expended when using Skills"


def test_finality_lines_add_from_items_only():
    lines = [{"source": "item:Weapon 1", "text": LINE}, {"source": "item:Weapon 1", "text": RUNE},
             {"source": "passive:Finality", "text": LINE}, {"source": "item:Helmet", "text": "Gain 250 Guard"}]
    seconds, where = models.finality_seconds(lines)
    assert seconds == pytest.approx(0.7) and len(where) == 2
    assert models.finality_seconds([]) == (0.0, [])


def test_finality_share_is_the_cycle_with_no_combo_gain_while_it_lasts():
    # 1 Combo skill use a second expending 3 Combo, 0.5 s each: x = 1.5, F = 1.5 / 2.5
    share, how = models.finality_share(0.5, [(1.0, 3.0, "Tempest Bell")])
    assert share == pytest.approx(0.6) and "Tempest Bell" in how and "60%" in how
    # no spender: 0, said; no line: 0, nothing said
    assert models.finality_share(0.5, [])[0] == 0.0 and "no Combo skill" in models.finality_share(0.5, [])[1]
    assert models.finality_share(0.0, [(1.0, 3.0, "Bell")]) == (0.0, "")


def _sets(final_crit=None):
    rows = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0},
            {"label": "Third Strike", "TotalDPS": 150.0, "Speed": 1.0}]
    if final_crit:
        rows[1]["critIncDPS"] = final_crit
    return rows


def test_finality_turns_the_combo_into_final_strikes_for_its_share():
    # Ice Strike: Normal, Normal, Third: hits 50 + 50 + 150 = 250 in 0.5 + 0.5 + 1 = 2 s: 125 DPS; the Third Strike 150
    mods, notes = models.finality_model("Ice Strike", "Normal Strikes", _sets(), 0.5, "how")
    (mod,), (note,) = mods, notes
    factor = 0.5 + 0.5 * 150 / 125
    assert mod["value"] == pytest.approx(100 * (factor - 1), abs=0.01) and note["value"] == f"x{factor:.3f}"
    assert "NOT read" in note["basis"]
    # its uses a second: 1.5/s combo (3 uses in 2 s) and 1/s Final: the hit cut against the combo's
    assert mod["hit_cut"] == pytest.approx((0.5 * 1.5 + 0.5 * 1.0) / 1.5)
    assert mod[models.HIT_CUT_PER_USE] == pytest.approx(1.0)  # (one Strike a use on every step: POE2T5321 read 1.15)
    # the crit what-if's answer counts when given
    (mod2,), (note2,) = models.finality_model("Ice Strike", "Normal Strikes", _sets(200.0), 0.5, "how")
    assert mod2["value"] == pytest.approx(100 * (0.5 + 0.5 * 200 / 125 - 1), abs=0.01) and "PoB what-if" in note2["basis"]
    # no share, a skill without a Final Strike, the entry forbidden: nothing
    assert models.finality_model("Ice Strike", "Normal Strikes", _sets(), 0.0, "") == ([], [])
    assert models.finality_model("Fireball", "Fireball", _sets(), 0.5, "") == ([], [])
    assert models.finality_model("Ice Strike", "Normal Strikes", _sets(), 0.5, "", {models.FINALITY_ENTRY}) == ([], [])
    # the combo model off: PoB's scored set is the base
    (mod3,), _ = models.finality_model("Ice Strike", "Normal Strikes", _sets(), 0.5, "", {models.COMBO_ENTRY})
    assert mod3["value"] == pytest.approx(100 * (0.5 + 0.5 * 150 / 100 - 1), abs=0.01)


PACT = ["Maximum Mana is replaced by twice as much Maximum Infernal Flame",
        "Gain Infernal Flame instead of spending Mana for Skill costs",
        "Take maximum Life and Energy Shield as Fire Damage when Infernal Flame reaches maximum",
        "Lose all Infernal Flame on reaching maximum Infernal Flame",
        "25% of Infernal Flame lost per second if none was gained in the past 2 seconds"]


def test_pyromantic_pacts_flame_rules_are_read_from_its_lines(monkeypatch):
    """MECHC72 (COV63 via the manager 27 Nov 16:31): the reset and the decay come from the build's lines."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (the 0.5 Pact; 1.0's: tests/test_mechc103_r10.py)
    rules = models.flame_rules(PACT)
    assert rules.reset and rules.idle == 2.0 and rules.decay == pytest.approx(0.25)
    assert models.flame_rules(PACT[2:]) is None  # (no Pact cost line: the defaults stand)
    # the defaults match the line, so the pause is the same as before
    assert models.flame_pause_share(1000.0, 100.0, rules) == pytest.approx(models.flame_pause_share(1000.0, 100.0))
    assert models.flame_pause_seconds(rules) == pytest.approx(2.0 + 0.35 / 0.25)
    # a different decay line moves it; none: no pause pays
    faster = models.flame_rules(PACT[:4] + ["50% of Infernal Flame lost per second if none was gained in the past 1 seconds"])
    assert faster.decay == pytest.approx(0.5) and faster.idle == 1.0
    assert models.flame_pause_share(1000.0, 100.0, faster) > models.flame_pause_share(1000.0, 100.0, rules)
    assert models.flame_pause_share(1000.0, 100.0, models.flame_rules(PACT[:4])) == 0.0


def test_without_the_reset_line_seething_body_holds_no_archon_and_the_fire_hit_has_no_rate(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (the 0.5 Pact; 1.0's: tests/test_mechc103_r10.py)
    from builder.search import recovery

    stats = {"Mana": 1000.0, "ManaPerSecondCost": 100.0, "Life": 2000.0, "EnergyShield": 0.0}
    seething = lambda found: next(s for s in found if s.name == "Seething Body")
    with_reset = seething(models.archon_sources({**stats, models.FLAME_RULES: models.flame_rules(PACT)}, set()))
    assert with_reset.flame == pytest.approx(20.0)
    no_reset = [t for t in PACT if not t.startswith("Lose all")]
    without = models.archon_sources({**stats, models.FLAME_RULES: models.flame_rules(no_reset)}, set())
    assert seething(without).flame == 0.0 and "isn't held again" in seething(without).basis
    assert len(without) == len(models.archon_sources(stats, set()))  # (the other sources as before)
    burn, hits, _ = recovery.pact_self_hit(PACT, stats)
    assert hits == pytest.approx(1 / 20.0) and burn > 0
    assert recovery.pact_self_hit(no_reset, stats)[:2] == (0.0, 0.0)


def test_the_kings_maze_lapse_reads_low():
    """MECHC72 (A42-2, R70-6): cultists in the maze since 0.5.3 may keep charges up: LOW, said; the number as before."""
    from builder.search import conditions

    king, how = conditions.charge_lapse({"_boss": "The King in the Mists", "_fight_on": 30.0}, 3.0, 1.5, 15.0)
    assert king == pytest.approx(3.0 - 3.0 * 3.0 / (2 * 1.5) / 30.0) and "R70-13" in how and "LOW-MEDIUM" in how
    assert "bosses.GATES, MECH-B" in how  # (MECHC73: MECH-B's maze reading, read from its gate's label)
    arb, how = conditions.charge_lapse({"_boss": "Arbiter of Ash", "_fight_on": 30.0}, 3.0, 1.5, 8.0)
    assert "MEDIUM-LOW" in how and "R70-13" not in how


def test_a_combos_hits_a_use_count_every_step():
    """MECHC72 (the manager 28 Nov, an UNDERCOUNT): the combo's Strikes a use average over its steps, not its distinct
    labels (Ice Strike 2/3 -> 1, Tempest Flurry 1.25 -> 1.5, Shred 0.667 -> 7/6, Primal Strikes 2/3 -> 1)."""
    for name, want in (("Ice Strike", 1.0), ("Tempest Flurry", 1.5), ("Shred", 7 / 6), ("Primal Strikes", 1.0)):
        assert models.hits_a_use(name, models.COMBO_SEQUENCES[name]) == pytest.approx(want), name
    sets = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0}, {"label": "Third Strike", "TotalDPS": 40.0, "Speed": 1.0},
            {"label": "Fourth Strike", "TotalDPS": 200.0, "Speed": 1.0}]
    (mod,), _ = models.combo_sequence_model("Tempest Flurry", "Fourth Strike", sets)
    assert mod[models.HIT_CUT_PER_USE] == pytest.approx(1.5)
    sets = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0}, {"label": "Third Strike", "TotalDPS": 150.0, "Speed": 1.0}]
    (mod,), _ = models.combo_sequence_model("Ice Strike", "Normal Strikes", sets)
    assert mod[models.HIT_CUT_PER_USE] == pytest.approx(1.0)
