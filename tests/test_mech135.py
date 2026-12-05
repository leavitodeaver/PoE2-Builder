"""MECH135: the consume resolver's results and the grounds' refills published for readers that fetch the main skill's
stats afresh (conditions.consume_stats -> build.consume_stats; MECHB105's Snap reading). Engine-free."""
import inspect

from builder.search import conditions


def _stats(**extra):
    base = {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 50.0, "ShockDuration": 4.0}
    return {**base, **extra}


def test_consume_stats_keeps_only_the_resolver_and_ground_keys():
    full = _stats(_consumes={"Shock": "Snap"}, _shocked_ground=(0.4, "your Shocked Ground"), _ailment_others={},
                  _side_consumes=None)
    got = conditions.consume_stats(full)
    assert got == {"_consumes": {"Shock": "Snap"}, "_shocked_ground": (0.4, "your Shocked Ground")}
    assert conditions.consume_stats({}) == {}


def test_a_fresh_reader_merging_it_reads_the_same_consumed_shock_with_the_ground_refill():
    full = _stats(_side_consumes={"Shock": (1.5, "Snap (1.50 uses/s, chosen)", "MEDIUM")},
                  _shocked_ground=(0.4, "your Shocked Ground"))
    fresh = _stats()  # (what snap_stats fetches: the main's stats without the evidence keys)
    merged = {**fresh, **conditions.consume_stats(full)}
    assert conditions.shock_share(merged) == conditions.shock_share(full)
    # without the published keys the ground's refill and the consumption are both missed
    assert conditions.shock_share(fresh) != conditions.shock_share(full)


def test_evidence_publishes_it_on_the_build():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert "self.build.consume_stats = consume_stats(stats)" in src


def test_inverted_chance_reads_the_support_stat_and_the_lines():
    assert conditions.inverted_chance(0.0, ["+10% to Fire Resistance"]) == (0.0, "")
    chance, how = conditions.inverted_chance(100.0, [])
    assert chance == 1.0 and "100%" in how
    item = "Hits have 23% chance to treat Enemy Monster Elemental Resistance values as inverted"
    chance, how = conditions.inverted_chance(0.0, [item])
    assert abs(chance - 0.23) < 1e-9 and "23%" in how
    weapon = "Treats Enemy Monster Elemental Resistance values as inverted"
    assert conditions.inverted_chance(0.0, [weapon])[0] == 1.0
    assert conditions.inverted_chance(100.0, [item])[0] == 1.0  # (at most 1)


def test_invert_row_only_for_an_inverting_main():
    assert conditions.invert_row(None) == ""
    assert conditions.invert_row((0.0, "")) == ""
    row = conditions.invert_row((1.0, "its support's 100%"))
    assert "R90-5" in row and "UNVERIFIED" in row and "inverts the base resistance" in row and "100%" in row


def test_the_row_reaches_the_exposure_boxes_and_the_curse_notes():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert "self.build.inverted_main = main_inverted(" in src and "Exposure" in src
    from builder.search import assumptions
    assert "conditions_mod.invert_row(getattr(build, \"inverted_main\", None))" in inspect.getsource(
        assumptions.Assumptions.models)


# ---- coverage batch 1 (ledger/entries/gems-mech135.yaml)
def _entry(entry_id):
    from builder.ledger import entries
    return next(e for e in entries() if e.id == entry_id)


def test_jagged_ground_support_stats_credit_the_model_and_the_duration_is_the_stat():
    from builder.ledger.coverage import stat_covered, stat_entries
    covered = stat_entries()
    for stat in ("support_jagged_ground_base_duration_ms", "aftershocks_create_jagged_ground",
                 "support_create_jagged_ground_if_consumed_endurance_charge"):
        for gem in ("Jagged Ground I", "Jagged Ground II"):
            assert stat_covered(covered, stat, gem) == ("model", "model-mech135-jagged-ground-supports")
    assert conditions.JAGGED_GROUND_SECONDS == 4000 / 1000  # (the supports' support_jagged_ground_base_duration_ms)


def test_spar_stun_multiplier_reads_the_stun_bar_share():
    from builder.search import models
    entry = _entry("support-mech135-stun-bar-stun-multiplier")
    assert entry.kind == "gem_stat" and entry.raw["share"] == "stun_bar" and entry.replace == ("1% more Stun Buildup",)
    assert entry.pattern.search("support_hit_damage_stun_multiplier_+%_final_from_current_poise")
    skill = models.Skill(name="Shield Charge")
    assert models.stun_bar_share(skill, {})[0] == 0.0  # (no player Stun Bar model yet: 0, labelled)
    assert models.stun_bar_share(skill, {models.STUN_BAR_STAT: 0.5})[0] == 0.5


def test_enduring_impact_gives_nothing_on_the_unique_boss():
    entry = _entry("support-mech135-enduring-impact-non-unique")
    assert entry.kind == "gem_stat" and entry.replace == ()
    assert entry.pattern.search("chance_to_gain_endurance_charge_on_heavy_stunning_non_unique_enemy_%")


def test_own_aggravate_line_reads_the_skills_own_stat():
    from builder.search import models
    raw = {"skills": [{"name": "Bleeding Concoction", "levelStats": {models.OWN_AGGRAVATE_STAT: 100}},
                      {"name": "Rake", "levelStats": {}}]}
    line_ = models.own_aggravate_line(raw, "Bleeding Concoction")
    assert line_ == "100% chance to Aggravate Bleeding on targets you Hit with Attacks"
    assert models.AGGRAVATE_HIT.match(line_)
    assert models.own_aggravate_line(raw, "Rake") is None
    assert models.own_aggravate_line({"skills": [{"name": "Bleeding Concoction", "disabled": True,
                                                  "levelStats": {models.OWN_AGGRAVATE_STAT: 100}}]},
                                     "Bleeding Concoction") is None
    from builder.search import assumptions
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "agg_texts, {**stats" in src and "models.own_aggravate_line(" in src


def test_batch2_entries_cover_their_stats():
    from builder.ledger.coverage import stat_covered, stat_entries
    covered = stat_entries()
    assert stat_covered(covered, "base_aggravate_bleeding_on_attack_hit_chance_%", "Bleeding Concoction") == (
        "model", "model-mech135-bleeding-concoction-own-aggravate")
    assert stat_covered(covered, "unbound_ailment_elemental_ailment_chance_+%_final", "Unbound Avatar")[0] == "model"
    assert stat_covered(covered, "skill_chill_magnitude_is_aura_magnitude", "Heart of Ice")[0] == "model"
    for entry_id, stat in (("support-mech135-phantasmal-arrow-ignite-spread", "active_skill_ignite_proliferation_radius"),
                           ("support-mech135-minion-skills-cannot-be-electrocuted", "skill_cannot_be_electrocuted")):
        entry = _entry(entry_id)
        assert entry.replace == () and entry.pattern.search(stat)
    from builder.search import models
    assert models.UNBOUND_CHANCE_MORE == 80.0  # (UnboundAvatarPlayer's unbound_ailment_elemental_ailment_chance_+%_final)


def test_time_freeze_window_is_the_stat_and_credited():
    from builder.ledger.coverage import stat_covered, stat_entries
    from builder.search import bosses
    assert bosses.TIME_FREEZE_REPEAT == 30000 / 1000  # (TimeFreezePlayer's time_freeze_resistance_duration_ms)
    assert stat_covered(stat_entries(), "time_freeze_resistance_duration_ms", "Time Freeze") == (
        "model", "model-mech135-time-freeze-repeat-window")
    share, presses, _, how = bosses.time_freeze_stop({"duration": 3.0, "cooldown": 20.0, "castTime": 0.5})
    assert abs(share - 1.5 / 20.0) < 1e-9 and "halved 1x" in how  # (one earlier Freeze inside the 30 s)
